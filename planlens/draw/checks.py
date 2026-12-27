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
``labels``       no       no two texts overlap, and no line of the drawing runs
                          through a callout's or a dimension's text
``title_block``  no       no title-block field is empty
===============  =======  =====================================================
"""

from __future__ import annotations

import io
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from planlens.draw.description import Drawing
from planlens.draw.layers import layer_name, layer_table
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
    if layer and any(e.dxf.layer != layer_name(layer) for e in found):
        return (f"a {kind} is on layer {found[0].dxf.layer}, not "
                f"{layer_name(layer)}")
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
            return (f"a dimension measures {got:g} mm and the points are "
                    f"{rec['measured']:g} mm apart")
        printed = _dimension_text(found[0])
        if _plain(rec["text"]) != printed:
            return f"a dimension prints {printed!r}, not {rec['text']!r}"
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
    x = p1.x - (w if name.endswith("RIGHT") else
                w / 2.0 if name.endswith("CENTER") else 0.0)
    y = p1.y - (h / 2.0 if name.startswith("MIDDLE") else 0.0)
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
LINE_WORDS = {"outline": "an outline", "line": "a line", "bar": "a bar",
              "callout": "a leader", "dimension": "a dimension line"}


def _texts_crossed(texts: List[Tuple[str, Box, Optional[int]]],
                   info: SheetInfo, db, touch: float) -> List[str]:
    """The texts a line of the drawing runs through. ``texts``: the text,
    its box and the entry of ``info.drawn`` it belongs to (a dimension's
    own lines beside its number are not counted)."""
    rows, owner, words = [], [], []
    for i, rec in enumerate(info.drawn):
        entity = db.get(rec["handles"][0])
        if rec["kind"] in LINE_WORDS and entity is not None:
            for seg in _segments(entity):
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
    n = info.scale
    tol = TOLERANCE_MM * n

    auditor = doc.audit()
    add("audit", [str(e.message) for e in
                  list(auditor.errors) + list(auditor.fixes)],
        "the file audits clean")

    names = {spec[0] for spec in layer_table()}
    off = sorted({e.dxf.layer for e in msp} - names)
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
        if abs(got - rec["length_mm"]) > tol:
            problems.append(f"the scale bar is {got:g} mm long and its label "
                            f"says {rec['length_mm']:g} mm")
    add("scale_bar", problems, f"the scale bar is true at 1:{n}")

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
    callouts = layer_name("callouts")
    texts = [(_plain(e.dxf.text), _text_box(e), None)
             for e in msp.query("TEXT") if e.dxf.layer == callouts]
    # a slanted number's box is wider than the number, so it is left out
    texts += [(r["text"], r["text_box"], i) for i, r in enumerate(info.drawn)
              if r["kind"] == "dimension" and r["upright"]]
    add("labels", [f"{a!r} overlaps {b!r}" for a, b in
                   _overlaps(boxes, TOUCH_MM * n)]
        + _texts_crossed(texts, info, db, TOUCH_MM * n),
        f"{len(boxes)} texts clear of each other", refuses=False)

    block = drawing.title_block
    empty = [f for f in TITLE_FIELDS if not getattr(block, f)]
    add("title_block", [f"{f.replace('_', ' ')} is empty" for f in empty],
        "project, drawn by and date are filled", refuses=False)
    return out


def failed(checks: List[Dict[str, Any]], refusing: bool = True
           ) -> List[Dict[str, Any]]:
    """The failed checks that refuse the sheet (``refusing``), or the
    failed ones that only say so."""
    return [c for c in checks if not c["passed"]
            and bool(c["refuses"]) == refusing]


__all__ = ["check_sheet", "failed", "TOLERANCE_MM", "TOUCH_MM",
           "TITLE_FIELDS"]
