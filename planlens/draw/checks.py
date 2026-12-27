"""
The checks a finished sheet passes before it is handed over (PL-53).

Each reads the DXF back from its own bytes, as a CAD program will, and
compares it with what was asked for (``SheetInfo.drawn``: what each part of
the description became, and which entity it is). The texts are read a
second time by planlens' own drawing reader (:func:`planlens.ir.from_dxf`),
code that shares nothing with the drawing but the file.

Each check is ``{"name", "passed", "detail", "refuses"}``. A failed check
that ``refuses`` stops the sheet: nothing is written. The others are said
and the sheet is handed over, since only a person can tell whether two
labels that touch still read.

===============  =======  =====================================================
name             refuses  what it holds
===============  =======  =====================================================
``audit``        yes      ezdxf's audit of the file finds nothing to repair
``layers``       yes      every entity is on one of the sheet's named layers
``text_height``  yes      no lettering under 2.5 mm on the sheet
``read_back``    yes      every part of the description is in the file, where
                          and as long as it was given, and every text reads
                          back as written
``scale_bar``    yes      the scale bar is as long as its label says
``inside``       yes      the object lies in the sheet's drawing area, and
                          everything inside its border
``labels``       no       no two texts overlap, no text is on a symbol, and no
                          line of the drawing runs through a symbol's label, a
                          callout's text or a dimension's number
``legend``       yes      (a plan) the legend has a line for every kind of
                          symbol on the plan, and no other
``picture``      yes      the picture shows the sheet: its border is where it
                          should be on all four sides, and the drawing area is
                          not empty
``title_block``  no       no title-block field is empty, and a plan names its
                          coordinate system
===============  =======  =====================================================
"""

from __future__ import annotations

import io
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from planlens.draw.description import Drawing
from planlens.draw.lettering import text_width
from planlens.draw.sheet import (
    BOLD_STYLE, MARGIN, TEXT_H, SheetInfo, content_box,
)

#: What a check may be off by, in mm on the sheet.
TOLERANCE_MM = 0.01

#: How far two texts' boxes may run into each other, mm on the sheet.
TOUCH_MM = 0.3

#: The title-block fields a sheet is expected to carry.
TITLE_FIELDS = ("project", "drawn_by", "date")

Box = Tuple[float, float, float, float]


def _plain(text: str) -> str:
    """``text`` with the DXF's own codes (``%%d`` ...) read."""
    from ezdxf.tools.text import plain_text
    return plain_text(text or "")


def _near(a: Sequence[float], b: Sequence[float], tol: float) -> bool:
    return abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol


def _xy(entity) -> List[Tuple[float, float]]:
    """The points of a line, a polyline, a leader or a hatch's outline."""
    kind = entity.dxftype()
    if kind == "LINE":
        return [(p.x, p.y) for p in (entity.dxf.start, entity.dxf.end)]
    if kind == "LWPOLYLINE":
        return [tuple(p) for p in entity.get_points("xy")]
    if kind == "LEADER":
        return [(p[0], p[1]) for p in entity.vertices]
    if kind == "HATCH":
        return [(v[0], v[1]) for v in entity.paths[0].vertices]
    return []


def _same_points(entity, points, tol: float) -> bool:
    got = _xy(entity)
    return len(got) == len(points) and all(
        _near(a, b, tol) for a, b in zip(got, points))


def _dimension_text(dim) -> str:
    """What a DIMENSION prints: the text in its own geometry block."""
    block = dim.get_geometry_block()
    if block is None:
        return ""
    for e in block:
        if e.dxftype() == "MTEXT":
            return e.plain_text()
        if e.dxftype() == "TEXT":
            return _plain(e.dxf.text)
    return ""


def _record_problem(rec: Dict[str, Any], db, tol: float) -> str:
    """What is wrong with the entities drawn for one part of the
    description, or ``""``."""
    kind = rec["kind"]
    found = [db.get(h) for h in rec["handles"]]
    if any(e is None for e in found):
        return f"a {kind} is missing from the file"
    layer = rec.get("layer")
    if layer and any(e.dxf.layer != layer for e in found):
        return f"a {kind} is on layer {found[0].dxf.layer}, not {layer}"
    if kind in ("outline", "hatch", "line", "callout"):
        if not _same_points(found[0], rec["points"], tol):
            return f"a {kind}'s points are not those given"
    elif kind == "bar":
        pts = _xy(found[0])
        if not pts or not (_near(pts[0], rec["ends"][0], tol)
                           and _near(pts[-1], rec["ends"][1], tol)):
            return "a bar's ends are not those given"
    elif kind == "bar_dots":
        if len(found) != len(rec["points"]):
            return "a bar seen end-on is missing"
        for e, p in zip(found, rec["points"]):
            (ax, ay), (bx, by) = _xy(e)[:2]
            if not _near(((ax + bx) / 2.0, (ay + by) / 2.0), p, tol):
                return "a bar seen end-on is not where it was given"
    elif kind == "dimension":
        got = float(found[0].get_measurement())
        if abs(got - rec["measured"]) > tol:
            return (f"a dimension measures {got:g} and the points are "
                    f"{rec['measured']:g} apart")
        printed = _dimension_text(found[0])
        if _plain(rec["text"]) != printed:
            return f"a dimension prints {printed!r}, not {rec['text']!r}"
    elif kind == "symbol":
        name = rec["attributes"]["ID"] or "a symbol"
        at = found[0].dxf.insert
        if not _near((at.x, at.y), rec["at"], tol):
            return f"{name} is not at its coordinates"
        if found[0].dxf.name != rec["block"]:
            return f"{name} is drawn as {found[0].dxf.name}"
        values = {a.dxf.tag: _plain(a.dxf.text) for a in found[0].attribs}
        if values != {k: _plain(v) for k, v in rec["attributes"].items()}:
            return f"{name} does not carry the values given"
    elif kind == "text":
        if _plain(found[0].dxf.text) != _plain(rec["text"]):
            return f"a text reads {found[0].dxf.text!r}, not {rec['text']!r}"
    return ""


def _text_box(entity) -> Box:
    """A TEXT's box (cap height by width), in model mm."""
    align, p1, _p2 = entity.get_placement()
    h = float(entity.dxf.height)
    w = text_width(_plain(entity.dxf.text), h,
                   bold=entity.dxf.style == BOLD_STYLE)
    name = align.name
    along = (w if name.endswith("RIGHT") else
             w / 2.0 if name.endswith("CENTER") else 0.0)
    under = h / 2.0 if name.startswith("MIDDLE") else 0.0
    if abs(float(entity.dxf.get("rotation", 0.0)) - 90.0) < 1e-6:
        x, y = p1.x - h + under, p1.y - along       # reads up the sheet
        return x, y, x + h, y + w
    x, y = p1.x - along, p1.y - under
    return x, y, x + w, y + h


def _overlaps(boxes: List[Tuple[str, Box]], touch: float
              ) -> List[Tuple[str, str]]:
    """The pairs of texts whose boxes run into each other by more than
    ``touch``."""
    out = []
    order = sorted(boxes, key=lambda b: b[1][0])
    for i, (a, (ax0, ay0, ax1, ay1)) in enumerate(order):
        for b, (bx0, by0, bx1, by1) in order[i + 1:]:
            if bx0 >= ax1 - touch:
                break
            if min(ax1, bx1) - bx0 > touch and \
                    min(ay1, by1) - max(ay0, by0) > touch:
                out.append((a, b))
    return out


def _on_a_symbol(boxes: List[Tuple[str, Box]], info: SheetInfo,
                 touch: float) -> List[str]:
    """The texts that lie on a plan's symbol."""
    out = []
    for rec in info.drawn:
        if rec["kind"] != "symbol":
            continue
        (x, y), r = rec["at"], rec["across"] / 2.0
        for text, (x0, y0, x1, y1) in boxes:
            dx = x - min(max(x, x0), x1)
            dy = y - min(max(y, y0), y1)
            if dx * dx + dy * dy < max(r - touch, 0.0) ** 2:
                name = rec["attributes"]["ID"] or "a symbol"
                out.append(f"{text!r} is on the symbol of {name}")
    return out


def _segments(entity) -> List[Tuple[float, float, float, float]]:
    """The straight pieces an entity draws (a dimension's: its lines)."""
    if entity.dxftype() == "DIMENSION":
        block = entity.get_geometry_block()
        return [s for e in (block or ()) if e.dxftype() == "LINE"
                for s in _segments(e)]
    pts = _xy(entity)
    if entity.dxftype() == "LWPOLYLINE" and entity.closed and pts:
        pts = pts + pts[:1]
    return [(*a, *b) for a, b in zip(pts, pts[1:])]


def _crossed(box: Box, lines: np.ndarray, touch: float) -> np.ndarray:
    """Which of ``lines`` (rows x0, y0, x1, y1) run through ``box``, drawn
    in by ``touch`` on every side."""
    x0, y0, x1, y1 = (box[0] + touch, box[1] + touch, box[2] - touch,
                      box[3] - touch)
    if x1 <= x0 or y1 <= y0 or not len(lines):
        return np.zeros(len(lines), bool)
    start, step = lines[:, :2], lines[:, 2:] - lines[:, :2]
    t0, t1 = np.zeros(len(lines)), np.ones(len(lines))
    inside = np.ones(len(lines), bool)
    for axis, (lo, hi) in enumerate(((x0, x1), (y0, y1))):
        s, d = start[:, axis], step[:, axis]
        flat = np.abs(d) < 1e-12
        inside &= ~flat | ((s >= lo) & (s <= hi))
        with np.errstate(divide="ignore", invalid="ignore"):
            a, b = (lo - s) / d, (hi - s) / d
        t0 = np.where(flat, t0, np.maximum(t0, np.minimum(a, b)))
        t1 = np.where(flat, t1, np.minimum(t1, np.maximum(a, b)))
    return inside & (t0 <= t1)


#: What the drawing's lines are, by the kind of thing drawn.
LINE_WORDS = {"outline": "an outline", "grid": "a grid cross", "line": "a line", "bar": "a bar",
              "callout": "a leader", "dimension": "a dimension line"}


def _texts_crossed(texts: List[Tuple[str, Box, Optional[int]]],
                   info: SheetInfo, db, touch: float) -> List[str]:
    """The texts a line of the drawing runs through. ``texts``: the text,
    its box and the entry of ``info.drawn`` it belongs to (a dimension's
    own lines beside its number are not counted)."""
    rows, owner, words = [], [], []
    for i, rec in enumerate(info.drawn):
        if rec["kind"] not in LINE_WORDS:
            continue
        for entity in (db.get(h) for h in rec["handles"]):
            for seg in _segments(entity) if entity is not None else ():
                rows.append(seg)
                owner.append(i)
                words.append(LINE_WORDS[rec["kind"]])
    if not rows:
        return []
    lines, owner = np.asarray(rows, float), np.asarray(owner)
    out = []
    for text, box, mine in texts:
        hit = _crossed(box, lines, touch)
        if mine is not None:
            hit &= owner != mine
        if hit.any():
            what = sorted({words[k] for k in np.nonzero(hit)[0]})
            out.append(f"{text!r} is crossed by {' and '.join(what)}")
    return out


def check_sheet(data: bytes, drawing: Drawing, info: SheetInfo
                ) -> List[Dict[str, Any]]:
    """Every check of the sheet whose DXF is ``data``, drawn from
    ``drawing``."""
    import ezdxf
    from ezdxf import bbox

    out: List[Dict[str, Any]] = []

    def add(name: str, problems: List[str], good: str,
            refuses: bool = True) -> None:
        shown = "; ".join(problems[:5])
        if len(problems) > 5:
            shown += f"; and {len(problems) - 5} more"
        out.append({"name": name, "passed": not problems,
                    "detail": shown or good, "refuses": refuses})

    doc = ezdxf.read(io.StringIO(data.decode("utf-8", errors="replace")))
    msp = doc.modelspace()
    n = info.k                  # model units to a millimetre of the sheet
    tol = TOLERANCE_MM * n

    auditor = doc.audit()
    add("audit", [str(e.message) for e in
                  list(auditor.errors) + list(auditor.fixes)],
        "the file audits clean")

    off = sorted({e.dxf.layer for e in msp} - set(info.layer_names))
    add("layers", [f"entities on layer {name}" for name in off],
        f"{len(info.layers)} named layers")

    low = [e.dxf.text for e in msp.query("TEXT")
           if e.dxf.height < TEXT_H * n * (1 - 1e-6)]
    styles = [s.dxf.name for s in doc.dimstyles
              if s.dxf.name in {d.dxf.dimstyle for d in
                                msp.query("DIMENSION LEADER")}
              and s.dxf.dimtxt * s.dxf.dimscale < TEXT_H * n * (1 - 1e-6)]
    add("text_height",
        [f"{t!r} is under {TEXT_H:g} mm" for t in low]
        + [f"dimension style {s} letters under {TEXT_H:g} mm" for s in styles],
        f"no lettering under {TEXT_H:g} mm on the sheet")

    db = doc.entitydb
    problems = [p for p in (_record_problem(r, db, tol) for r in info.drawn)
                if p]
    from planlens.ir import from_dxf
    read = [_plain(e.content) for e in from_dxf(content=data, units="mm")
            .entities if type(e).__name__ == "TextItem"]
    for rec in info.drawn:
        if rec["kind"] == "text":
            text = _plain(rec["text"])
            if text in read:
                read.remove(text)
            else:
                problems.append(f"planlens' reader does not find the text "
                                f"{rec['text']!r}")
    add("read_back", problems,
        f"{len(info.drawn)} parts read back as given")

    bars = [r for r in info.drawn if r["kind"] == "scale_bar"]
    problems = [] if bars else ["there is no scale bar"]
    for rec in bars:
        entity = db.get(rec["handles"][0])
        xs = [p[0] for p in _xy(entity)] if entity is not None else []
        got = max(xs) - min(xs) if xs else 0.0
        if abs(got - rec["length"]) > tol:
            unit = "m" if info.view == "plan" else "mm"
            problems.append(f"the scale bar is {got:g} {unit} long and its "
                            f"label says {rec['length']:g} {unit}")
    add("scale_bar", problems, f"the scale bar is true at 1:{info.scale}")

    x0, y0 = info.origin
    ax0, ay0, ax1, ay1 = info.area
    cx0, cy0, cx1, cy1 = content_box(drawing, n)
    problems = []
    if (cx0 < x0 + n * ax0 - tol or cy0 < y0 + n * ay0 - tol
            or cx1 > x0 + n * ax1 + tol or cy1 > y0 + n * ay1 + tol):
        problems.append("the object runs out of the sheet's drawing area")
    box = bbox.extents(msp, fast=True)
    lo = (x0 + n * MARGIN - tol, y0 + n * MARGIN - tol)
    hi = (x0 + n * (info.sheet_width_mm - MARGIN) + tol,
          y0 + n * (info.sheet_height_mm - MARGIN) + tol)
    if box.has_data and (box.extmin.x < lo[0] or box.extmin.y < lo[1]
                         or box.extmax.x > hi[0] or box.extmax.y > hi[1]):
        problems.append("something is drawn outside the border")
    add("inside", problems, "everything lies inside the border")

    boxes = [(_plain(e.dxf.text), _text_box(e)) for e in msp.query("TEXT")]
    boxes += [(r["text"], r["text_box"]) for r in info.drawn
              if r["kind"] == "dimension"]
    beside = {r["layer"] for r in info.drawn if r["kind"] == "callout"}
    beside |= set(info.label_layers)
    texts = [(_plain(e.dxf.text), _text_box(e), None)
             for e in msp.query("TEXT") if e.dxf.layer in beside]
    # a slanted number's box is wider than the number, so it is left out
    texts += [(r["text"], r["text_box"], i) for i, r in enumerate(info.drawn)
              if r["kind"] == "dimension" and r["upright"]]
    add("labels", [f"{a!r} overlaps {b!r}" for a, b in
                   _overlaps(boxes, TOUCH_MM * n)]
        + _on_a_symbol(boxes, info, TOUCH_MM * n)
        + _texts_crossed(texts, info, db, TOUCH_MM * n),
        f"{len(boxes)} texts clear of each other", refuses=False)

    if drawing.symbols:
        placed = {a.dxf.text for r in info.drawn if r["kind"] == "symbol"
                  and db.get(r["handles"][0]) is not None
                  for a in db.get(r["handles"][0]).attribs
                  if a.dxf.tag == "SET"}
        listed = [r["set"] for r in info.drawn
                  if r["kind"] == "legend" and r["set"]]
        add("legend", [f"{name!r} is on the plan and not in the legend"
                       for name in sorted(placed - set(listed))]
            + [f"{name!r} is in the legend and not on the plan"
               for name in sorted(set(listed) - placed)],
            f"{len(listed)} kinds of symbol, each in the legend once")

    block = drawing.title_block
    empty = [f.replace("_", " ") for f in TITLE_FIELDS
             if not getattr(block, f)]
    if drawing.view == "plan" and not drawing.coordinate_system:
        empty.append("the coordinate system")
    add("title_block", [f"{f} is empty" for f in empty],
        "project, drawn by and date are filled", refuses=False)
    return out


def check_picture(png: bytes, info: SheetInfo) -> Dict[str, Any]:
    """The one check of the picture and not of the DXF: a page drawn at the
    wrong scale or place is blank, whatever the DXF holds."""
    import pymupdf

    pix = pymupdf.Pixmap(png)
    ink = np.frombuffer(pix.samples, np.uint8).reshape(
        pix.height, pix.width, pix.n)[:, :, 0] < 128
    sx, sy = pix.width / info.sheet_width_mm, pix.height / info.sheet_height_mm

    def part(x0, y0, x1, y1):           # mm from the sheet's top-left corner
        return ink[int(y0 * sy):int(y1 * sy) + 1,
                   int(x0 * sx):int(x1 * sx) + 1]

    w, h, m = info.sheet_width_mm, info.sheet_height_mm, MARGIN
    sides = {"left": part(m - 1, m, m + 1, h - m).any(axis=1),
             "right": part(w - m - 1, m, w - m + 1, h - m).any(axis=1),
             "top": part(m, m - 1, w - m, m + 1).any(axis=0),
             "bottom": part(m, h - m - 1, w - m, h - m + 1).any(axis=0)}
    problems = [f"the border's {name} side is not where it should be"
                for name, row in sides.items() if row.mean() < 0.98]
    x0, y0, x1, y1 = info.area
    if not part(x0, h - y1, x1, h - y0).any():
        problems.append("the drawing area is empty")
    return {"name": "picture", "passed": not problems,
            "detail": "; ".join(problems) or "the picture shows the sheet",
            "refuses": True}


def failed(checks: List[Dict[str, Any]], refusing: bool = True
           ) -> List[Dict[str, Any]]:
    """The failed checks that refuse the sheet (``refusing``), or the
    failed ones that only say so."""
    return [c for c in checks if not c["passed"]
            and bool(c["refuses"]) == refusing]


__all__ = ["check_sheet", "check_picture", "failed", "TOLERANCE_MM", "TOUCH_MM",
           "TITLE_FIELDS"]
