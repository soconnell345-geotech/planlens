"""
The typed description of a drawing sheet (BACKLOG PL-53).

A :class:`Drawing` is DATA: outlines, lines, bars, dimensions, callouts,
notes, one small table, the title block's fields and the sheet. Fixed code
(:mod:`planlens.draw.sheet`) turns it into one DXF document, and
:mod:`planlens.draw.render` draws that same document as a PDF page and a
PNG. Nothing here runs code from a description, and a description cannot
name a layer, a colour, a line weight, a text height or a file path: those
are the code's, as are the border, the title block's layout and the scale
bar. The stamp's words are the host's (:class:`~planlens.draw.style.
SheetStyle`); no description removes it.

Units: in a section (``view="section"``, the default) every coordinate and
bar diameter is in MILLIMETRES at true size (model space); in a plan
(``view="plan"``) every coordinate is in the site's own METRES, easting then
northing, north up. Distances that are about the sheet and not the object (a
dimension line's offset, a callout's wrap width) are millimetres ON THE
SHEET, and say so.

Every type has ``from_dict`` (strict: an unknown key is refused by name)
and ``to_dict`` (JSON types only).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

#: The JSON form's schema name.
SCHEMA = "drawing_sheet/1"

#: The schema of a description that uses what plans added (``view`` and the
#: keys only a plan has); one that does not is still ``drawing_sheet/1``.
PLAN_SCHEMA = "drawing_sheet/2"

VIEWS: Tuple[str, ...] = ("section", "plan")

#: Sheet sizes, landscape, width x height in mm.
SHEETS: Dict[str, Tuple[float, float]] = {
    "letter": (279.4, 215.9),
    "tabloid": (431.8, 279.4),
    "a4": (297.0, 210.0),
    "a3": (420.0, 297.0),
}

#: The standard scales 1:N the code chooses from (the largest drawing that
#: fits), and the ones a description may ask for.
SCALES: Tuple[int, ...] = (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000)

#: The same for a plan.
PLAN_SCALES: Tuple[int, ...] = (50, 100, 200, 250, 500, 1000, 1250, 2000,
                                2500, 5000, 10000)

#: Hatch patterns an outline may carry.
HATCHES: Tuple[str, ...] = ("none", "concrete", "earth", "gravel")

#: What an outline may be (the code maps each to its own layer).
OUTLINE_LAYERS: Tuple[str, ...] = ("concrete", "soil", "structure", "general")

#: What a line may be.
LINE_LAYERS: Tuple[str, ...] = ("general", "ground", "hidden", "centre")

#: What an outline may be on a plan.
PLAN_OUTLINE_LAYERS: Tuple[str, ...] = (
    "building", "structure", "footing", "pile_cap", "pile", "drilled_shaft",
    "grade_beam", "excavation", "parking", "water", "general")

#: What a line may be on a plan. ``section_line`` is the line a profile or a
#: section is taken along.
PLAN_LINE_LAYERS: Tuple[str, ...] = (
    "property", "setback", "fence", "curb", "road_centre", "walk",
    "contour_major", "contour_minor", "water", "excavation", "section_line",
    "general", "hidden", "centre")

#: What a symbol set may be on a plan.
SYMBOL_LAYERS: Tuple[str, ...] = (
    "boring", "cone", "test_pit", "auger", "core", "percolation",
    "inclinometer", "settlement_point", "pressure_gage", "benchmark",
    "pile", "drilled_shaft", "general")

#: The symbols: the plan markups' own (:data:`planlens.document.plan_marks.
#: GLYPHS`), so a sheet and a marked-up plan show the same ones.
SYMBOLS: Tuple[str, ...] = ("circle", "circle-cross", "half-filled-circle",
                            "triangle", "square", "diamond", "star")

#: Whether a thing on a plan is there already or is to be built.
STATUSES: Tuple[str, ...] = ("existing", "new")

BAR_KINDS: Tuple[str, ...] = ("path", "dots")
DIMENSION_DIRECTIONS: Tuple[str, ...] = ("horizontal", "vertical", "aligned")

#: A dimension's optional second unit, printed in brackets after the
#: measurement; the code works it out from the same measurement.
SECOND_UNITS: Tuple[str, ...] = ("in", "ft", "ft-in", "m")

#: Limits that keep a description a drawing and a DXF a file a CAD program
#: opens quickly.
MAX_ITEMS = 2000            # outlines + lines + bars + dimensions + callouts
MAX_POINTS = 5000           # points in one outline, line or bar
#: Points of every outline, line and bar together (each bar seen end-on
#: is one point and one filled circle): 2,000 items of 5,000 points each
#: would be ten million (a review's finding).
MAX_TOTAL_POINTS = 20000
MAX_COORD = 1.0e7           # mm: 10 km either side of the origin
MAX_PLAN_COORD = 2.0e7      # m: any grid's eastings and northings
MAX_SETS = 12
MAX_SYMBOLS = 500
MAX_LABEL = 24
MAX_DATA = 6                # a symbol's data fields
MAX_TEXT = 300              # characters in one callout or note
MAX_NOTES = 40
MAX_TABLE_ROWS = 40
MAX_TABLE_COLS = 8
MAX_CELL = 60
MAX_FIELD = 80              # a title-block field
MAX_SUFFIX = 8


class DrawingError(ValueError):
    """A description the layer refuses, with the reason in plain words."""


# ---------------------------------------------------------------------------
# validation helpers
# ---------------------------------------------------------------------------

def _keys(data: Any, what: str, allowed: Tuple[str, ...],
          required: Tuple[str, ...] = ()) -> dict:
    """``data`` as a dict holding only ``allowed`` keys and every
    ``required`` one; else a :class:`DrawingError` naming the key."""
    if not isinstance(data, dict):
        raise DrawingError(f"{what}: expected an object with the keys "
                           f"{list(allowed)}, got {type(data).__name__}.")
    unknown = [k for k in data if k not in allowed]
    if unknown:
        raise DrawingError(
            f"{what}: unknown key(s) {sorted(map(str, unknown))}. "
            f"The keys are {list(allowed)}.")
    missing = [k for k in required if k not in data or data[k] is None]
    if missing:
        raise DrawingError(f"{what}: missing required key(s) {missing}.")
    return data


def _number(value: Any, what: str, *, low: Optional[float] = None,
            high: Optional[float] = None, strict_low: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DrawingError(f"{what}: expected a number, got {value!r}.")
    v = float(value)
    if not math.isfinite(v):
        raise DrawingError(f"{what}: must be a finite number, got {value!r}.")
    if low is not None and (v <= low if strict_low else v < low):
        op = ">" if strict_low else ">="
        raise DrawingError(f"{what}: must be {op} {low:g}, got {v:g}.")
    if high is not None and v > high:
        raise DrawingError(f"{what}: must be <= {high:g}, got {v:g}.")
    return v


def _point(value: Any, what: str, limit: float = MAX_COORD
           ) -> Tuple[float, float]:
    if isinstance(value, dict):
        _keys(value, what, ("x", "y"), ("x", "y"))
        value = [value["x"], value["y"]]
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise DrawingError(f"{what}: expected a point [x, y] in "
                           f"{'mm' if limit == MAX_COORD else 'metres'}, "
                           f"got {value!r}.")
    return (_number(value[0], f"{what} x", low=-limit, high=limit),
            _number(value[1], f"{what} y", low=-limit, high=limit))


def _points(value: Any, what: str, least: int, limit: float = MAX_COORD
            ) -> List[Tuple[float, float]]:
    if not isinstance(value, (list, tuple)):
        raise DrawingError(f"{what}: expected a list of points "
                           f"[[x, y], ...] in mm, got {type(value).__name__}.")
    if len(value) < least:
        raise DrawingError(f"{what}: needs at least {least} points, "
                           f"got {len(value)}.")
    if len(value) > MAX_POINTS:
        raise DrawingError(f"{what}: at most {MAX_POINTS} points, "
                           f"got {len(value)}.")
    return [_point(p, f"{what}[{i}]", limit) for i, p in enumerate(value)]


def _text(value: Any, what: str, limit: int, *, empty_ok: bool = True) -> str:
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise DrawingError(f"{what}: expected text, got {value!r}.")
    # one line: a description lays out no text, the code does; control
    # characters are dropped (a CAD program may refuse them)
    value = " ".join("".join(c if c.isprintable() else " "
                              for c in value).split())
    if len(value) > limit:
        raise DrawingError(f"{what}: at most {limit} characters, "
                           f"got {len(value)}.")
    if not empty_ok and not value:
        raise DrawingError(f"{what}: must not be empty.")
    return value


def _choice(value: Any, what: str, allowed: Tuple[str, ...]) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise DrawingError(f"{what}: must be one of {list(allowed)}, "
                           f"got {value!r}.")
    return value


def _list(value: Any, what: str, limit: int) -> list:
    if value is None:
        return []
    if not isinstance(value, (list, tuple)):
        raise DrawingError(f"{what}: expected a list, "
                           f"got {type(value).__name__}.")
    if len(value) > limit:
        raise DrawingError(f"{what}: at most {limit} entries, "
                           f"got {len(value)}.")
    return list(value)


def _pt(p: Tuple[float, float]) -> List[float]:
    return [float(p[0]), float(p[1])]


# ---------------------------------------------------------------------------
# the types
# ---------------------------------------------------------------------------

def _limit(view: str) -> float:
    return MAX_PLAN_COORD if view == "plan" else MAX_COORD


def _status(d: Dict[str, Any], what: str, view: str) -> Optional[str]:
    """``status`` of a thing on a plan; refused in a section."""
    value = d.get("status")
    if value is None:
        return None
    if view != "plan":
        raise DrawingError(f"{what}.status: only a plan (view \"plan\") shows "
                           "existing and new.")
    return _choice(value, f"{what}.status", STATUSES)


@dataclass
class Outline:
    """A closed polygon (mm; metres on a plan), with an optional hatch.

    ``layer``: what it is (:data:`OUTLINE_LAYERS`); ``hatch``: one of
    :data:`HATCHES`."""
    points: List[Tuple[float, float]]
    layer: str = "general"
    hatch: str = "none"
    status: Optional[str] = None

    KEYS = ("points", "layer", "hatch", "status")

    @classmethod
    def from_dict(cls, data: Any, what: str = "outline",
                  view: str = "section") -> "Outline":
        d = _keys(data, what, cls.KEYS, ("points",))
        return cls(points=_points(d["points"], f"{what}.points", 3,
                                  _limit(view)),
                   layer=_choice(d.get("layer", "general"), f"{what}.layer",
                                 PLAN_OUTLINE_LAYERS if view == "plan"
                                 else OUTLINE_LAYERS),
                   hatch=_choice(d.get("hatch", "none"), f"{what}.hatch",
                                 HATCHES),
                   status=_status(d, what, view))

    def to_dict(self) -> dict:
        out = {"points": [_pt(p) for p in self.points], "layer": self.layer,
               "hatch": self.hatch}
        if self.status:
            out["status"] = self.status
        return out


@dataclass
class Line:
    """A line or an open polyline (mm). ``layer``: :data:`LINE_LAYERS`
    ("hidden" is dashed, "centre" is chain-dotted)."""
    points: List[Tuple[float, float]]
    layer: str = "general"
    status: Optional[str] = None

    KEYS = ("points", "layer", "status")

    @classmethod
    def from_dict(cls, data: Any, what: str = "line",
                  view: str = "section") -> "Line":
        d = _keys(data, what, cls.KEYS, ("points",))
        return cls(points=_points(d["points"], f"{what}.points", 2,
                                  _limit(view)),
                   layer=_choice(d.get("layer", "general"), f"{what}.layer",
                                 PLAN_LINE_LAYERS if view == "plan"
                                 else LINE_LAYERS),
                   status=_status(d, what, view))

    def to_dict(self) -> dict:
        out = {"points": [_pt(p) for p in self.points], "layer": self.layer}
        if self.status:
            out["status"] = self.status
        return out


@dataclass
class Bar:
    """A reinforcing bar set as it is seen in the drawing.

    ``kind="path"``: the bar lies in the plane of the drawing; ``points``
    is its centreline, drawn as a heavy line ``diameter_mm`` wide with its
    corners rounded to ``bend_radius_mm`` (centreline radius; 0 = sharp).
    ``kind="dots"``: bars seen end-on; each point is one bar, drawn as a
    filled circle of ``diameter_mm``. A bar thinner than prints legibly at
    the sheet's scale is drawn at the least legible width; the result's
    warnings say so."""
    points: List[Tuple[float, float]]
    diameter_mm: float
    kind: str = "path"
    bend_radius_mm: float = 0.0

    KEYS = ("points", "diameter_mm", "kind", "bend_radius_mm")

    @classmethod
    def from_dict(cls, data: Any, what: str = "bar") -> "Bar":
        d = _keys(data, what, cls.KEYS, ("points", "diameter_mm"))
        kind = _choice(d.get("kind", "path"), f"{what}.kind", BAR_KINDS)
        return cls(
            points=_points(d["points"], f"{what}.points",
                           2 if kind == "path" else 1),
            diameter_mm=_number(d["diameter_mm"], f"{what}.diameter_mm",
                                low=0.0, high=500.0, strict_low=True),
            kind=kind,
            bend_radius_mm=_number(d.get("bend_radius_mm", 0.0),
                                   f"{what}.bend_radius_mm", low=0.0,
                                   high=MAX_COORD))

    def to_dict(self) -> dict:
        return {"points": [_pt(p) for p in self.points],
                "diameter_mm": self.diameter_mm, "kind": self.kind,
                "bend_radius_mm": self.bend_radius_mm}


@dataclass
class Dimension:
    """A linear dimension between two points (mm).

    The number printed is the DIMENSION entity's own measurement of the two
    points: a description cannot type a number over it. ``direction``:
    "horizontal" measures the x distance, "vertical" the y distance,
    "aligned" the distance between the points. ``offset_mm`` is where the
    dimension line sits, in mm ON THE SHEET: for "horizontal", above the
    higher point when positive and below the lower when negative; for
    "vertical", right of the right-hand point when positive and left of
    the left-hand one when negative; for "aligned", to the left of the
    direction p1 -> p2 when positive. ``suffix`` is printed after the
    number (for example " mm"); ``second_unit`` adds the same measurement
    in a second unit in brackets (:data:`SECOND_UNITS`). A number too wide
    for its dimension is printed beyond ``p2`` instead of between the
    extension lines."""
    p1: Tuple[float, float]
    p2: Tuple[float, float]
    offset_mm: float = 8.0
    direction: str = "horizontal"
    suffix: str = ""
    second_unit: Optional[str] = None

    KEYS = ("p1", "p2", "offset_mm", "direction", "suffix", "second_unit")

    @classmethod
    def from_dict(cls, data: Any, what: str = "dimension",
                  view: str = "section") -> "Dimension":
        d = _keys(data, what, cls.KEYS, ("p1", "p2"))
        direction = _choice(d.get("direction", "horizontal"),
                            f"{what}.direction", DIMENSION_DIRECTIONS)
        p1 = _point(d["p1"], f"{what}.p1", _limit(view))
        p2 = _point(d["p2"], f"{what}.p2", _limit(view))
        measured = {"horizontal": abs(p2[0] - p1[0]),
                    "vertical": abs(p2[1] - p1[1]),
                    "aligned": math.hypot(p2[0] - p1[0], p2[1] - p1[1])}
        if measured[direction] < 1e-6:
            raise DrawingError(
                f"{what}: the two points are no {direction} distance apart "
                f"({p1} and {p2}); there is nothing to dimension.")
        offset = _number(d.get("offset_mm", 8.0), f"{what}.offset_mm",
                         low=-400.0, high=400.0)
        if abs(offset) < 1e-9:
            raise DrawingError(f"{what}.offset_mm: must not be 0 (the "
                               "dimension line would lie on the points).")
        second = d.get("second_unit")
        if second is not None:
            second = _choice(second, f"{what}.second_unit", SECOND_UNITS)
        suffix = d.get("suffix") or ""
        if not isinstance(suffix, str) or len(suffix) > MAX_SUFFIX:
            raise DrawingError(f"{what}.suffix: text of at most "
                               f"{MAX_SUFFIX} characters, got {suffix!r}.")
        if any(c in suffix for c in "<>\\{}\n\r"):
            raise DrawingError(f"{what}.suffix: must not hold any of "
                               "< > \\ { } or a line break.")
        return cls(p1=p1, p2=p2, offset_mm=offset, direction=direction,
                   suffix=suffix, second_unit=second)

    def to_dict(self) -> dict:
        return {"p1": _pt(self.p1), "p2": _pt(self.p2),
                "offset_mm": self.offset_mm, "direction": self.direction,
                "suffix": self.suffix, "second_unit": self.second_unit}


@dataclass
class Callout:
    """A leader from a point on the drawing to a text.

    ``at``: the point the arrow touches (mm). ``text_at``: where the leader
    lands (mm); the text is set to the right of it when it is right of
    ``at``, else to its left. ``mark``: an optional short mark (a bar
    mark) drawn in a circle before the text. ``width_mm``: the width the
    text is wrapped to, in mm ON THE SHEET."""
    at: Tuple[float, float]
    text_at: Tuple[float, float]
    text: str
    mark: str = ""
    width_mm: float = 45.0

    KEYS = ("at", "text_at", "text", "mark", "width_mm")

    @classmethod
    def from_dict(cls, data: Any, what: str = "callout",
                  view: str = "section") -> "Callout":
        d = _keys(data, what, cls.KEYS, ("at", "text_at", "text"))
        at = _point(d["at"], f"{what}.at", _limit(view))
        text_at = _point(d["text_at"], f"{what}.text_at", _limit(view))
        if math.hypot(at[0] - text_at[0], at[1] - text_at[1]) < 1e-6:
            raise DrawingError(f"{what}: 'at' and 'text_at' are the same "
                               "point; the leader would have no length.")
        return cls(at=at, text_at=text_at,
                   text=_text(d["text"], f"{what}.text", MAX_TEXT,
                              empty_ok=False),
                   mark=_text(d.get("mark", ""), f"{what}.mark", 3),
                   width_mm=_number(d.get("width_mm", 45.0),
                                    f"{what}.width_mm", low=15.0, high=200.0))

    def to_dict(self) -> dict:
        return {"at": _pt(self.at), "text_at": _pt(self.text_at),
                "text": self.text, "mark": self.mark,
                "width_mm": self.width_mm}


@dataclass
class SymbolSet:
    """One kind of symbol on a plan, and its line in the legend.

    ``name``: what the legend calls it ("Boring, 2026"). ``symbol``: one of
    :data:`SYMBOLS`, ``filled`` or not, ``size_mm`` across ON THE SHEET.
    ``layer``: what it marks (:data:`SYMBOL_LAYERS`)."""
    name: str
    symbol: str = "circle-cross"
    layer: str = "general"
    filled: bool = False
    size_mm: float = 3.5
    status: Optional[str] = None

    KEYS = ("name", "symbol", "layer", "filled", "size_mm", "status")

    @classmethod
    def from_dict(cls, data: Any, what: str = "symbol_set") -> "SymbolSet":
        d = _keys(data, what, cls.KEYS, ("name",))
        filled = d.get("filled", False)
        if not isinstance(filled, bool):
            raise DrawingError(f"{what}.filled: true or false, got "
                               f"{filled!r}.")
        return cls(name=_text(d["name"], f"{what}.name", MAX_FIELD,
                              empty_ok=False),
                   symbol=_choice(d.get("symbol", "circle-cross"),
                                  f"{what}.symbol", SYMBOLS),
                   layer=_choice(d.get("layer", "general"), f"{what}.layer",
                                 SYMBOL_LAYERS),
                   filled=filled,
                   size_mm=_number(d.get("size_mm", 3.5), f"{what}.size_mm",
                                   low=1.5, high=12.0),
                   status=_status(d, what, "plan"))

    def to_dict(self) -> dict:
        out = {"name": self.name, "symbol": self.symbol, "layer": self.layer,
               "filled": self.filled, "size_mm": self.size_mm}
        if self.status:
            out["status"] = self.status
        return out


@dataclass
class Symbol:
    """One symbol on a plan. ``set``: its :class:`SymbolSet`'s name; ``at``:
    [easting, northing]; ``label``: its ID, printed beside it where there is
    room (the code finds the place); ``note``: a second line under the ID;
    ``data``: named values kept on the symbol in the DXF and not printed."""
    set: str
    at: Tuple[float, float]
    label: str = ""
    note: str = ""
    data: Dict[str, str] = field(default_factory=dict)

    KEYS = ("set", "at", "label", "note", "data")

    @classmethod
    def from_dict(cls, data: Any, what: str = "symbol") -> "Symbol":
        d = _keys(data, what, cls.KEYS, ("set", "at"))
        extra = d.get("data") or {}
        if not isinstance(extra, dict) or len(extra) > MAX_DATA:
            raise DrawingError(f"{what}.data: at most {MAX_DATA} named "
                               f"values, got {extra!r}.")
        kept = {}
        for key, value in extra.items():
            tag = "".join(c if c.isalnum() else "_"
                          for c in str(key).strip().upper())
            if not tag.strip("_") or len(tag) > 24 or tag in ("ID", "SET"):
                raise DrawingError(f"{what}.data: {key!r} cannot name a "
                                   "value (letters and digits, at most 24, "
                                   "not ID or SET).")
            if isinstance(value, (int, float)) and not isinstance(value,
                                                                  bool):
                value = f"{value:g}"
            kept[tag] = _text(value, f"{what}.data.{key}", MAX_FIELD)
        return cls(set=_text(d["set"], f"{what}.set", MAX_FIELD,
                             empty_ok=False),
                   at=_point(d["at"], f"{what}.at", MAX_PLAN_COORD),
                   label=_text(d.get("label", ""), f"{what}.label",
                               MAX_LABEL),
                   note=_text(d.get("note", ""), f"{what}.note", MAX_LABEL),
                   data=kept)

    def to_dict(self) -> dict:
        return {"set": self.set, "at": _pt(self.at), "label": self.label,
                "note": self.note, "data": dict(self.data)}


@dataclass
class Table:
    """One small table (the bar schedule): a title, headers and rows of
    text cells. It is set at the sheet's bottom left."""
    title: str = ""
    headers: List[str] = field(default_factory=list)
    rows: List[List[str]] = field(default_factory=list)

    KEYS = ("title", "headers", "rows")

    @classmethod
    def from_dict(cls, data: Any, what: str = "table") -> "Table":
        d = _keys(data, what, cls.KEYS, ("headers", "rows"))
        headers = [_text(h, f"{what}.headers[{i}]", MAX_CELL)
                   for i, h in enumerate(_list(d["headers"],
                                               f"{what}.headers",
                                               MAX_TABLE_COLS))]
        if not headers:
            raise DrawingError(f"{what}.headers: needs at least one column.")
        rows = []
        for i, row in enumerate(_list(d["rows"], f"{what}.rows",
                                      MAX_TABLE_ROWS)):
            if not isinstance(row, (list, tuple)) or len(row) != len(headers):
                raise DrawingError(
                    f"{what}.rows[{i}]: expected {len(headers)} cells (one "
                    f"per header), got {row!r}.")
            cells = []
            for j, cell in enumerate(row):
                if cell is None:
                    cell = "-"
                elif isinstance(cell, bool) or not isinstance(
                        cell, (str, int, float)):
                    raise DrawingError(f"{what}.rows[{i}][{j}]: expected "
                                       f"text or a number, got {cell!r}.")
                elif isinstance(cell, float):
                    cell = f"{cell:g}"
                cells.append(_text(str(cell), f"{what}.rows[{i}][{j}]",
                                   MAX_CELL))
            rows.append(cells)
        return cls(title=_text(d.get("title", ""), f"{what}.title", MAX_FIELD),
                   headers=headers, rows=rows)

    def to_dict(self) -> dict:
        return {"title": self.title, "headers": list(self.headers),
                "rows": [list(r) for r in self.rows]}


@dataclass
class TitleBlock:
    """The title block's fields. Its layout, and the scale and sheet size
    it prints, are the code's."""
    title: str = "Drawing"
    project: str = ""
    project_number: str = ""
    drawn_by: str = ""
    checked_by: str = ""
    date: str = ""
    drawing_number: str = ""

    KEYS = ("title", "project", "project_number", "drawn_by", "checked_by",
            "date", "drawing_number")

    @classmethod
    def from_dict(cls, data: Any, what: str = "title_block") -> "TitleBlock":
        d = _keys(data if data is not None else {}, what, cls.KEYS)
        values = {k: _text(d.get(k, ""), f"{what}.{k}",
                           160 if k == "title" else MAX_FIELD)
                  for k in cls.KEYS}
        if not values["title"]:
            values["title"] = "Drawing"
        return cls(**values)

    def to_dict(self) -> dict:
        return {k: getattr(self, k) for k in self.KEYS}


@dataclass
class Sheet:
    """The sheet: ``size`` (:data:`SHEETS`, always landscape) and
    ``scale`` (N of 1:N from :data:`SCALES`; ``None`` = the code chooses
    the largest standard scale at which the drawing fits)."""
    size: str = "letter"
    scale: Optional[int] = None

    KEYS = ("size", "scale")

    @classmethod
    def from_dict(cls, data: Any, what: str = "sheet",
                  view: str = "section") -> "Sheet":
        scales = PLAN_SCALES if view == "plan" else SCALES
        d = _keys(data if data is not None else {}, what, cls.KEYS)
        size = d.get("size", "letter")
        if isinstance(size, str):
            size = size.strip().lower()
        size = _choice(size, f"{what}.size", tuple(SHEETS))
        scale = d.get("scale")
        if scale is not None:
            if isinstance(scale, str):
                s = scale.replace(" ", "")
                if s.startswith("1:"):
                    s = s[2:]
                try:
                    scale = int(s)
                except ValueError:
                    raise DrawingError(
                        f"{what}.scale: give N of 1:N, one of "
                        f"{list(scales)}, got {scale!r}.") from None
            if (isinstance(scale, bool) or not isinstance(scale, (int, float))
                    or int(scale) != scale or int(scale) not in scales):
                raise DrawingError(
                    f"{what}.scale: give N of 1:N, one of {list(scales)} "
                    f"(or leave it out and the code chooses), got {scale!r}.")
            scale = int(scale)
        return cls(size=size, scale=scale)

    def to_dict(self) -> dict:
        return {"size": self.size, "scale": self.scale}


@dataclass
class Drawing:
    """One drawing sheet as data. See the module's docstring."""
    outlines: List[Outline] = field(default_factory=list)
    lines: List[Line] = field(default_factory=list)
    bars: List[Bar] = field(default_factory=list)
    dimensions: List[Dimension] = field(default_factory=list)
    callouts: List[Callout] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    table: Optional[Table] = None
    title_block: TitleBlock = field(default_factory=TitleBlock)
    sheet: Sheet = field(default_factory=Sheet)
    view: str = "section"
    symbol_sets: List[SymbolSet] = field(default_factory=list)
    symbols: List[Symbol] = field(default_factory=list)
    coordinate_system: str = ""
    grid: bool = False

    KEYS = ("schema", "view", "outlines", "lines", "bars", "dimensions",
            "callouts", "symbol_sets", "symbols", "coordinate_system",
            "grid", "notes", "table", "title_block", "sheet")
    #: The keys only a plan takes.
    PLAN_KEYS = ("symbol_sets", "symbols", "coordinate_system", "grid")

    @property
    def unit(self) -> float:
        """The model's units in one millimetre: 1 in a section (drawn in
        millimetres), 0.001 on a plan (metres)."""
        return 0.001 if self.view == "plan" else 1.0

    def symbol_set(self, name: str) -> SymbolSet:
        return next(s for s in self.symbol_sets if s.name == name)

    @property
    def scales(self) -> Tuple[int, ...]:
        return PLAN_SCALES if self.view == "plan" else SCALES

    @classmethod
    def from_dict(cls, data: Any) -> "Drawing":
        d = _keys(data, "drawing", cls.KEYS)
        schema = d.get("schema", SCHEMA)
        if schema not in (SCHEMA, PLAN_SCHEMA):
            raise DrawingError(f"drawing.schema: this code reads "
                               f"{SCHEMA!r} and {PLAN_SCHEMA!r}, got "
                               f"{schema!r}.")
        view = _choice(d.get("view", "section"), "drawing.view", VIEWS)
        given = [k for k in cls.PLAN_KEYS if d.get(k)]
        if view != "plan" and given:
            raise DrawingError(f"drawing: {given} are a plan's; give "
                               "\"view\": \"plan\" (coordinates in metres).")
        if view == "plan" and d.get("bars"):
            raise DrawingError("drawing.bars: reinforcing bars are drawn in "
                               "a section, not on a plan.")
        grid = d.get("grid", False)
        if not isinstance(grid, bool):
            raise DrawingError(f"drawing.grid: true or false, got {grid!r}.")

        def many(key, kind, *more, limit=MAX_ITEMS):
            return [kind.from_dict(item, f"{key}[{i}]", *more)
                    for i, item in enumerate(
                        _list(d.get(key), f"drawing.{key}", limit))]

        drawing = cls(
            view=view,
            outlines=many("outlines", Outline, view),
            lines=many("lines", Line, view),
            bars=many("bars", Bar),
            dimensions=many("dimensions", Dimension, view),
            callouts=many("callouts", Callout, view),
            symbol_sets=many("symbol_sets", SymbolSet, limit=MAX_SETS),
            symbols=many("symbols", Symbol, limit=MAX_SYMBOLS),
            coordinate_system=_text(d.get("coordinate_system", ""),
                                    "drawing.coordinate_system", 160),
            grid=grid,
            notes=[_text(n, f"notes[{i}]", MAX_TEXT, empty_ok=False)
                   for i, n in enumerate(_list(d.get("notes"),
                                               "drawing.notes", MAX_NOTES))],
            table=(Table.from_dict(d["table"])
                   if d.get("table") is not None else None),
            title_block=TitleBlock.from_dict(d.get("title_block")),
            sheet=Sheet.from_dict(d.get("sheet"), view=view),
        )
        drawing.validate()
        return drawing

    def validate(self) -> "Drawing":
        """Check the whole drawing (each part was checked as it was
        read); returns itself. Raises :class:`DrawingError`."""
        n = (len(self.outlines) + len(self.lines) + len(self.bars)
             + len(self.dimensions) + len(self.callouts))
        if n > MAX_ITEMS:
            raise DrawingError(f"drawing: at most {MAX_ITEMS} outlines, "
                               f"lines, bars, dimensions and callouts in "
                               f"all, got {n}.")
        points = sum(len(item.points) for group in
                     (self.outlines, self.lines, self.bars)
                     for item in group)
        if points > MAX_TOTAL_POINTS:
            raise DrawingError(
                f"drawing: at most {MAX_TOTAL_POINTS} points in all "
                f"(outlines, lines and bars, a bar seen end-on counting "
                f"one), got {points}.")
        if not (self.outlines or self.lines or self.bars or self.symbols):
            raise DrawingError("drawing: nothing to draw; give at least one "
                               "outline, line, bar or (on a plan) symbol.")
        names = [s.name for s in self.symbol_sets]
        twice = sorted({n for n in names if names.count(n) > 1})
        if twice:
            raise DrawingError(f"symbol_sets: {twice} named twice; each set "
                               "is one line of the legend.")
        for i, symbol in enumerate(self.symbols):
            if symbol.set not in names:
                raise DrawingError(f"symbols[{i}].set: no symbol set is "
                                   f"named {symbol.set!r}; the sets are "
                                   f"{names}.")
        return self

    def to_dict(self) -> dict:
        plan = {} if self.view != "plan" else {
            "schema": PLAN_SCHEMA, "view": "plan",
            "symbol_sets": [s.to_dict() for s in self.symbol_sets],
            "symbols": [s.to_dict() for s in self.symbols],
            "coordinate_system": self.coordinate_system, "grid": self.grid}
        return {
            "schema": SCHEMA, **plan,
            "outlines": [o.to_dict() for o in self.outlines],
            "lines": [ln.to_dict() for ln in self.lines],
            "bars": [b.to_dict() for b in self.bars],
            "dimensions": [dm.to_dict() for dm in self.dimensions],
            "callouts": [c.to_dict() for c in self.callouts],
            "notes": list(self.notes),
            "table": self.table.to_dict() if self.table else None,
            "title_block": self.title_block.to_dict(),
            "sheet": self.sheet.to_dict(),
        }

    def geometry_points(self) -> List[Tuple[float, float]]:
        """Every point of the outlines, lines, bars and symbols."""
        pts: List[Tuple[float, float]] = []
        for group in (self.outlines, self.lines, self.bars):
            for item in group:
                pts.extend(item.points)
        pts.extend(s.at for s in self.symbols)
        return pts
