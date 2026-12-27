"""Plan markups: lines, arrows, polylines, polygons, clouds, symbols with
their labels, a legend, and placement by survey coordinates (BACKLOG PL-50).

:func:`planlens.document.markup_writer.write_markups` hands the kinds in
:data:`DRAW_KINDS` here; the review kinds (note, highlight, box, circle,
callout, reply) stay in that module. Everything is written as ordinary
annotations a viewer lists and edits: a symbol is a Circle, Square or Polygon
annotation, with the parts a single annotation cannot draw (the cross of a
``circle-cross``, the filled half of a ``half-filled-circle``) and its label
tied to it by ``/IRT`` with ``/RT /Group``, the way the writer ties a box's
label to the box, so a viewer moves and deletes them together.

**One rule holds here as in the writer: no mark at a place that did not
come from a tool result.** A mark is anchored by page points (a bbox or
points read from ``read_document(with_locations=true)`` or a markup), by a
zoomed view and the thing's place on it, or by a *frame*: survey
coordinates turned into page points by a transform fitted to control
points, each control point being a page place found by a tool (a grid
intersection, a monument, an existing boring) with its real coordinates.
The fit reports each control point's residual and is refused when the
points cannot fix it (too few, collinear) or disagree by more than the
tolerance, so a misread control point stops the marks instead of moving
them.

All places are in the displayed frame (PDF points, top-left origin, the
page as shown), as every planlens box is.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from planlens.document.frame import (from_display_bbox, from_display_point,
                                     to_display_bbox)
from planlens.document.model import BBox, Point
from planlens.pymupdf_settings import annot_rect

#: The kinds this module writes.
DRAW_KINDS = ("line", "arrow", "polyline", "polygon", "cloud", "symbol",
              "label", "legend", "dimension", "polylength", "area")

#: The measurement kinds: the PDF's own measurement markups (``/IT
#: /LineDimension``, ``/PolyLineDimension``, ``/PolygonDimension`` with a
#: ``/Measure``), each stating its value through a scale it names.
MEASURE_KINDS = ("dimension", "polylength", "area")
#: Length units a measurement can be stated in.
MEASURE_UNITS = ("m", "cm", "mm", "ft", "in", "yd")
#: How far a dimension line may stand off its two points.
OFFSET_MAX_PT = 300.0
#: Two scales for one mark that differ by more than this are said.
SCALE_DISAGREEMENT = 0.02

#: Other names a caller reaches for, and the kind each is written as.
DRAW_KIND_ALIASES = {
    "revision_cloud": "cloud", "revision cloud": "cloud",
    "poly_line": "polyline", "leader": "arrow", "marker": "symbol",
    "legend_box": "legend", "measure": "dimension",
    "measurement": "dimension", "distance": "dimension",
    "length": "dimension", "poly_length": "polylength",
    "path_length": "polylength", "area_measure": "area",
}

#: ``/Subj`` per kind: what a viewer's markups list shows, and what
#: planlens' reader gives back as a markup's ``subject``.
KIND_SUBJECT = {
    "line": "Line", "arrow": "Arrow", "polyline": "Polyline",
    "polygon": "Polygon", "cloud": "Cloud", "symbol": "Symbol",
    "label": "Label", "legend": "Legend",
    # a viewer's own names for its measurements
    "dimension": "Length Measurement",
    "polylength": "Polylength Measurement", "area": "Area Measurement",
}

#: The glyphs a symbol draws.
GLYPHS = ("circle", "circle-cross", "half-filled-circle", "triangle",
          "square", "diamond", "star")

GLYPH_ALIASES = {
    "circle_cross": "circle-cross", "crossed-circle": "circle-cross",
    "cross-circle": "circle-cross", "circle cross": "circle-cross",
    "half-filled circle": "half-filled-circle",
    "half_filled_circle": "half-filled-circle",
    "half-circle": "half-filled-circle", "half": "half-filled-circle",
    "dot": "circle", "box": "square", "rhombus": "diamond",
}

#: Colours by name; any other colour is given as "#RRGGBB" or [r, g, b].
COLOR_NAMES = {
    "red": (0.85, 0.15, 0.15), "blue": (0.15, 0.35, 0.80),
    "green": (0.10, 0.55, 0.20), "black": (0.0, 0.0, 0.0),
    "orange": (0.95, 0.50, 0.10), "magenta": (0.80, 0.10, 0.60),
    "purple": (0.45, 0.20, 0.65), "brown": (0.55, 0.35, 0.15),
    "grey": (0.45, 0.45, 0.45), "gray": (0.45, 0.45, 0.45),
    "cyan": (0.0, 0.60, 0.75), "yellow": (0.90, 0.75, 0.0),
}

DEFAULT_COLOR = COLOR_NAMES["red"]
DEFAULT_WIDTH = 1.5
DEFAULT_SYMBOL_SIZE = 9.0
SYMBOL_SIZE_RANGE = (3.0, 72.0)
#: A filled polygon or cloud is drawn see-through, so the drawing under it
#: still reads; a symbol's fill is solid.
AREA_FILL_OPACITY = 0.3
LEADER_WIDTH = 0.6

LABEL_FONTSIZE = 9.0
#: How far a label may move from its symbol, ring by ring (points beyond the
#: symbol's edge). From the third ring on a leader joins the two.
LABEL_RINGS = (2.0, 7.0, 14.0, 24.0, 36.0, 52.0, 72.0, 96.0, 126.0)
LEADER_FROM_RING = 2
#: Directions tried on each ring, in order of preference.
LABEL_DIRECTIONS = ("E", "NE", "SE", "W", "NW", "SW", "N", "S")

TRANSFORMS = ("similarity", "affine")
UNITS = ("m", "ft", "usft", "deg")
DEFAULT_TOLERANCE_PT = 5.0
#: Control points whose spread across their line is under this share of
#: their spread along it are collinear for an affine fit.
COLLINEAR_RATIO = 0.02
#: One PDF point in metres.
PT_M = 0.0254 / 72.0
UNIT_M = {"m": 1.0, "ft": 0.3048, "usft": 1200.0 / 3937.0, "deg": 1.0}
EARTH_RADIUS_M = 6371008.8

#: A box read off a view wider than this is too coarse for a small mark or a
#: control point (as :data:`markup_writer.VIEW_ANCHOR_MAX_PT`).
VIEW_ANCHOR_MAX_PT = 300.0

#: The pixels the ink map of a page may take (labels and the legend avoid
#: the drawing's own ink).
INK_MAP_MAX_PX = 12_000_000
INK_LEVEL = 128

POSITIONS = ("free-area", "top-left", "top-right", "bottom-left",
             "bottom-right")
CORNER_INSET = 18.0

#: Fields a plan markup's JSON may carry (``anchor`` may hold the anchor's).
FIELDS = ("kind", "page", "comment", "author", "color", "colour", "width",
          "line_width", "fill", "glyph", "size", "label", "text", "legend",
          "leader", "frame", "x", "y", "e", "n", "easting", "northing",
          "lon", "lat", "points", "polygon", "point", "bbox", "box", "view",
          "image_box", "image_points", "entries", "position", "target",
          "anchor", "scale", "units", "offset")
ANCHOR_KEYS = ("frame", "x", "y", "e", "n", "easting", "northing", "lon",
               "lat", "points", "polygon", "point", "bbox", "box", "view",
               "image_box", "image_points")
_X_NAMES = ("x", "e", "easting", "lon")
_Y_NAMES = ("y", "n", "northing", "lat")


def kind_of(raw: Any) -> Optional[str]:
    """The plan kind ``raw`` asks for, or None when it is not one."""
    if not isinstance(raw, dict):
        return None
    k = str(raw.get("kind") or "").strip().lower()
    k = DRAW_KIND_ALIASES.get(k, k)
    return k if k in DRAW_KINDS else None


def is_plan_mark(raw: Any) -> bool:
    return isinstance(raw, PlanMark) or kind_of(raw) is not None


def parse_color(value: Any) -> Tuple[float, float, float]:
    """``value`` as an RGB triple 0-1: a name, "#RRGGBB" / "#RGB", or a list
    of three numbers (0-1, or 0-255)."""
    if value is None:
        return DEFAULT_COLOR
    if isinstance(value, str):
        s = value.strip().lower()
        if s in COLOR_NAMES:
            return COLOR_NAMES[s]
        h = s.lstrip("#")
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        if len(h) == 6:
            try:
                return tuple(int(h[i:i + 2], 16) / 255.0
                             for i in (0, 2, 4))  # type: ignore[return-value]
            except ValueError:
                pass
        raise ValueError(f"colour {value!r} is not a colour: give a name "
                         f"({', '.join(sorted(COLOR_NAMES))}), '#RRGGBB' or "
                         f"[r, g, b]")
    if isinstance(value, (list, tuple)) and len(value) == 3:
        try:
            rgb = [float(v) for v in value]
        except (TypeError, ValueError):
            raise ValueError(f"colour {value!r} is not three numbers")
        if max(rgb) > 1.0:
            rgb = [v / 255.0 for v in rgb]
        return tuple(min(1.0, max(0.0, v)) for v in rgb)  # type: ignore
    raise ValueError(f"colour {value!r} is not a colour: give a name, "
                     f"'#RRGGBB' or [r, g, b]")


def _hex(rgb: Sequence[float]) -> str:
    return "#" + "".join(f"{int(round(v * 255)):02X}" for v in rgb)


def _num(value: Any, what: str) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{what} must be a number, not {value!r}")
    if not math.isfinite(out):
        raise ValueError(f"{what} must be a finite number")
    return out


def _pair(value: Any, what: str) -> Point:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError(f"{what} must be [x, y], not {value!r}")
    return (_num(value[0], what), _num(value[1], what))


def _box(value: Any, what: str) -> BBox:
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise ValueError(f"{what} must be [x0, y0, x1, y1], not {value!r}")
    x0, y0, x1, y1 = (_num(v, what) for v in value)
    return (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


def _xy(raw: Dict[str, Any], what: str) -> Optional[Point]:
    """The coordinate pair a raw object gives by any of its names."""
    xs = [n for n in _X_NAMES if raw.get(n) is not None]
    ys = [n for n in _Y_NAMES if raw.get(n) is not None]
    if not xs and not ys:
        return None
    if len(xs) != 1 or len(ys) != 1:
        raise ValueError(f"{what} needs one x and one y (x/y, e/n, "
                         f"easting/northing or lon/lat), given "
                         f"{xs + ys}")
    return (_num(raw[xs[0]], f"{what} {xs[0]}"),
            _num(raw[ys[0]], f"{what} {ys[0]}"))


def _image_point(pt: Point, view: BBox) -> Point:
    """A point on the 0-999 grid over a rendered view, in page points."""
    vx0, vy0, vx1, vy1 = view
    return (vx0 + pt[0] / 1000.0 * (vx1 - vx0),
            vy0 + pt[1] / 1000.0 * (vy1 - vy0))


def _view_problem(view: BBox, extent: float, what: str) -> Optional[str]:
    """Why a place read off ``view`` is too coarse for something
    ``extent`` points across, or None."""
    side = max(view[2] - view[0], view[3] - view[1])
    if side > VIEW_ANCHOR_MAX_PT and extent < 0.25 * side:
        return (f"{what} was read off a {view[2] - view[0]:.0f} x "
                f"{view[3] - view[1]:.0f} pt view, and a place read off a "
                f"view that wide can be off by about a tenth of it "
                f"(~{0.1 * side:.0f} pt). Zoom on the place (render_region) "
                f"and read it off a view of {VIEW_ANCHOR_MAX_PT:.0f} pt or "
                f"less")
    return None


# ---------------------------------------------------------------------------
# Frames: survey coordinates to page points
# ---------------------------------------------------------------------------

@dataclass
class ControlPoint:
    page: int
    world: Point
    page_point: Optional[Point] = None
    problem: Optional[str] = None


@dataclass
class Frame:
    """A fitted (or refused) transform from survey coordinates to one
    page's displayed points."""
    id: str
    page: int
    units: str = "m"
    transform: str = "similarity"
    tolerance_pt: float = DEFAULT_TOLERANCE_PT
    crs: Optional[str] = None
    control: List[ControlPoint] = field(default_factory=list)
    matrix: Optional[Tuple[Tuple[float, float, float],
                           Tuple[float, float, float]]] = None
    mean: Point = (0.0, 0.0)
    lat0: Optional[float] = None
    residuals: List[float] = field(default_factory=list)
    reason: Optional[str] = None
    notes: List[str] = field(default_factory=list)

    @property
    def fitted(self) -> bool:
        return self.matrix is not None and self.reason is None

    def _en(self, x: float, y: float) -> Point:
        """Survey coordinates as east and north in the frame's length unit
        (degrees become metres on a plane through the control points'
        mean latitude: a site's extent is far too small for that to
        matter)."""
        if self.units == "deg":
            lat0 = math.radians(self.lat0 or 0.0)
            return (EARTH_RADIUS_M * math.radians(x) * math.cos(lat0),
                    EARTH_RADIUS_M * math.radians(y))
        return (x, y)

    def _local(self, x: float, y: float) -> Point:
        """East and SOUTH (the page's y runs down), centred on the control
        points."""
        e, n = self._en(x, y)
        return (e - self.mean[0], -(n - self.mean[1]))

    def to_page(self, x: float, y: float) -> Point:
        if self.matrix is None:
            raise ValueError(f"frame '{self.id}' is not fitted")
        u, v = self._local(x, y)
        (a, b, c), (d, e, f) = self.matrix
        return (a * u + b * v + c, d * u + e * v + f)

    def _linear_scale(self) -> float:
        (a, b, _), (d, e, _) = self.matrix  # type: ignore[misc]
        return math.sqrt(abs(a * e - b * d))

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "id": self.id, "page": self.page,
            "status": "fitted" if self.fitted else "refused",
            "transform": self.transform, "units": self.units,
            "n_control": len(self.control)}
        if self.crs:
            out["crs"] = self.crs
        if self.residuals:
            out["residuals_pt"] = [round(r, 2) for r in self.residuals]
            out["max_residual_pt"] = round(max(self.residuals), 2)
            out["tolerance_pt"] = self.tolerance_pt
        if self.matrix is not None:
            s = self._linear_scale()
            unit_m = UNIT_M[self.units]
            out["pt_per_unit"] = round(s, 4)
            if s > 0:
                ratio = unit_m / (s * PT_M)
                out["scale"] = f"1:{_round_sig(ratio, 3):g}"
            (a, b, _), (d, e, _) = self.matrix
            # north (y up) is (0, -1) in the local frame
            nx, ny = -b, -e
            out["north_on_page_deg"] = round(
                math.degrees(math.atan2(nx, -ny)) % 360.0, 1)
        if self.reason:
            out["reason"] = self.reason
        if self.notes:
            out["notes"] = list(self.notes)
        return out


def _round_sig(x: float, n: int) -> float:
    if x == 0:
        return 0.0
    return round(x, -int(math.floor(math.log10(abs(x)))) + (n - 1))


def parse_frames(raw: Any) -> List[Dict[str, Any]]:
    """The frames a call gives, checked for shape (a ValueError says what
    is wrong); fitting is :func:`fit_frame`'s."""
    if raw is None:
        return []
    if isinstance(raw, dict):
        raw = [raw]
    if not isinstance(raw, list):
        raise ValueError("frames is a list of {id, units, control: [...]}")
    out, seen = [], set()
    for i, fr in enumerate(raw):
        if not isinstance(fr, dict):
            raise ValueError(f"frame {i} must be an object")
        fid = str(fr.get("id") or "").strip()
        if not fid:
            raise ValueError(f"frame {i} has no id: marks name it as "
                             f"anchor.frame")
        if fid in seen:
            raise ValueError(f"frame id '{fid}' is given twice")
        seen.add(fid)
        units = str(fr.get("units") or "m").strip().lower()
        units = {"metre": "m", "meter": "m", "metres": "m", "meters": "m",
                 "feet": "ft", "foot": "ft", "us_ft": "usft",
                 "us-ft": "usft", "us survey ft": "usft",
                 "degrees": "deg", "latlon": "deg", "lat/long": "deg",
                 "latlong": "deg"}.get(units, units)
        if units not in UNITS:
            raise ValueError(f"frame '{fid}': units {fr.get('units')!r}; "
                             f"units are {list(UNITS)} (deg = lon as x, "
                             f"lat as y)")
        transform = str(fr.get("transform") or "similarity").strip().lower()
        if transform not in TRANSFORMS:
            raise ValueError(f"frame '{fid}': transform must be one of "
                             f"{list(TRANSFORMS)}")
        tol = fr.get("tolerance_pt", DEFAULT_TOLERANCE_PT)
        tol = _num(tol, f"frame '{fid}' tolerance_pt")
        if tol <= 0:
            raise ValueError(f"frame '{fid}': tolerance_pt must be above 0")
        control = fr.get("control")
        if not isinstance(control, list) or not control:
            raise ValueError(f"frame '{fid}' needs control: a list of "
                             f"{{page, anchor, x, y}}")
        cps = []
        for j, cp in enumerate(control):
            if not isinstance(cp, dict):
                raise ValueError(f"frame '{fid}' control {j} must be an "
                                 f"object")
            world = _xy(cp, f"frame '{fid}' control {j}")
            if world is None:
                raise ValueError(f"frame '{fid}' control {j} has no "
                                 f"coordinates (x and y)")
            anchor = dict(cp.get("anchor") or {})
            for k in ("bbox", "box", "point", "view", "image_box"):
                if cp.get(k) is not None:
                    anchor.setdefault(k, cp[k])
            if "page" not in cp and "page" not in fr:
                raise ValueError(f"frame '{fid}' control {j} has no page")
            page = int(cp.get("page", fr.get("page", 0)))
            cps.append({"page": page, "anchor": anchor, "world": world})
        pages = {c["page"] for c in cps}
        if len(pages) > 1:
            raise ValueError(f"frame '{fid}' has control points on pages "
                             f"{sorted(pages)}: a frame is one page's")
        out.append({"id": fid, "units": units, "transform": transform,
                    "tolerance_pt": tol, "crs": fr.get("crs"),
                    "page": cps[0]["page"], "control": cps})
    return out


def _control_point(anchor: Dict[str, Any]) -> Tuple[Optional[Point],
                                                    Optional[str]]:
    """A control point's page place from its anchor, or why not."""
    names = [k for k in ("bbox", "box", "point", "view") if
             anchor.get(k) is not None]
    if anchor.get("view") is not None or anchor.get("image_box") is not None:
        if anchor.get("view") is None or anchor.get("image_box") is None:
            return None, ("view and image_box go together: the view the "
                          "zoomed look showed and the place's box on its "
                          "0-999 grid")
        view = _box(anchor["view"], "view")
        ib = _box(anchor["image_box"], "image_box")
        p0 = _image_point((ib[0], ib[1]), view)
        p1 = _image_point((ib[2], ib[3]), view)
        if (ib[2] - ib[0]) >= 950 and (ib[3] - ib[1]) >= 950:
            return None, ("image_box is the whole view, not a place in it: "
                          "box the control point itself")
        problem = _view_problem(view, 0.0, "this control point")
        if problem:
            return None, problem
        return ((p0[0] + p1[0]) / 2.0, (p0[1] + p1[1]) / 2.0), None
    if len(names) != 1:
        return None, ("a control point needs ONE page place from a tool "
                      "result: bbox (or a point), or a zoomed view + "
                      "image_box")
    if anchor.get("point") is not None:
        return _pair(anchor["point"], "point"), None
    b = _box(anchor.get("bbox", anchor.get("box")), "bbox")
    return ((b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0), None


def fit_frame(spec: Dict[str, Any], page_box: Optional[BBox] = None
              ) -> Frame:
    """Fit one parsed frame (:func:`parse_frames`). A frame that cannot be
    fitted comes back with its ``reason``; it never raises for that."""
    import numpy as np

    fr = Frame(id=spec["id"], page=spec["page"], units=spec["units"],
               transform=spec["transform"],
               tolerance_pt=spec["tolerance_pt"],
               crs=(str(spec["crs"]) if spec.get("crs") else None))
    for j, cp in enumerate(spec["control"]):
        place, problem = _control_point(cp["anchor"])
        if place is not None and page_box is not None:
            x0, y0, x1, y1 = page_box
            if not (x0 <= place[0] <= x1 and y0 <= place[1] <= y1):
                place, problem = None, "its page place is off the page"
        fr.control.append(ControlPoint(page=cp["page"], world=cp["world"],
                                       page_point=place,
                                       problem=(f"control {j}: {problem}"
                                                if problem else None)))
    bad = [c.problem for c in fr.control if c.problem]
    if bad:
        fr.reason = "; ".join(bad)
        return fr
    need = 2 if fr.transform == "similarity" else 3
    if len(fr.control) < need:
        fr.reason = (f"a {fr.transform} fit needs at least {need} control "
                     f"points; {len(fr.control)} given")
        return fr
    if fr.units == "deg":
        fr.lat0 = sum(c.world[1] for c in fr.control) / len(fr.control)
        if not all(-180 <= c.world[0] <= 180 and -90 <= c.world[1] <= 90
                   for c in fr.control):
            fr.reason = ("units deg take lon as x and lat as y, in degrees; "
                         "these are not")
            return fr
    en = [fr._en(*c.world) for c in fr.control]
    fr.mean = (sum(p[0] for p in en) / len(en), sum(p[1] for p in en) / len(en))
    local = np.array([fr._local(*c.world) for c in fr.control], float)
    obs = np.array([c.page_point for c in fr.control], float)
    sv = np.linalg.svd(local - local.mean(axis=0), compute_uv=False)
    if sv[0] <= 1e-9:
        fr.reason = "the control points all have the same coordinates"
        return fr
    pv = np.linalg.svd(obs - obs.mean(axis=0), compute_uv=False)
    if pv[0] <= 1e-6:
        fr.reason = "the control points are all at one place on the page"
        return fr
    if fr.transform == "affine" and sv[1] / sv[0] < COLLINEAR_RATIO:
        fr.reason = ("the control points are (nearly) on one line, so an "
                     "affine fit is not fixed across that line: add a "
                     "control point well off the line through them")
        return fr
    n = len(fr.control)
    if fr.transform == "similarity":
        A = np.zeros((2 * n, 4))
        rhs = np.zeros(2 * n)
        for i, ((u, v), (px, py)) in enumerate(zip(local, obs)):
            A[2 * i] = (u, -v, 1.0, 0.0)
            A[2 * i + 1] = (v, u, 0.0, 1.0)
            rhs[2 * i], rhs[2 * i + 1] = px, py
        (a, b, tx, ty), *_ = np.linalg.lstsq(A, rhs, rcond=None)
        matrix = ((float(a), float(-b), float(tx)),
                  (float(b), float(a), float(ty)))
    else:
        A = np.zeros((2 * n, 6))
        rhs = np.zeros(2 * n)
        for i, ((u, v), (px, py)) in enumerate(zip(local, obs)):
            A[2 * i, 0:3] = (u, v, 1.0)
            A[2 * i + 1, 3:6] = (u, v, 1.0)
            rhs[2 * i], rhs[2 * i + 1] = px, py
        p, *_ = np.linalg.lstsq(A, rhs, rcond=None)
        matrix = ((float(p[0]), float(p[1]), float(p[2])),
                  (float(p[3]), float(p[4]), float(p[5])))
    fr.matrix = matrix
    if fr._linear_scale() <= 1e-12:
        fr.matrix, fr.reason = None, "the fit has no scale"
        return fr
    fr.residuals = [math.dist(fr.to_page(*c.world), c.page_point)
                    for c in fr.control]
    worst = max(range(n), key=lambda i: fr.residuals[i])
    if fr.residuals[worst] > fr.tolerance_pt:
        fr.reason = (
            f"the control points disagree: control {worst} lands "
            f"{fr.residuals[worst]:.1f} pt from its page place, more than "
            f"the tolerance of {fr.tolerance_pt:g} pt. A control point is "
            f"misread or its coordinates are wrong: zoom on each and check "
            f"it, or leave the bad one out")
        return fr
    exact = n == need
    if exact:
        fr.notes.append(
            f"{n} control points fit a {fr.transform} exactly, so the fit "
            f"cannot check them: add one more, away from the others, and "
            f"the residuals say whether they agree")
    fr.notes.append("check the scale and north against the sheet's own "
                    "scale bar and north arrow")
    return fr


# ---------------------------------------------------------------------------
# Plan markups
# ---------------------------------------------------------------------------

@dataclass
class PlanMark:
    kind: str
    page: int
    comment: str = ""
    author: Optional[str] = None
    color: Tuple[float, float, float] = DEFAULT_COLOR
    width: float = DEFAULT_WIDTH
    fill: bool = False
    glyph: Optional[str] = None
    size: float = DEFAULT_SYMBOL_SIZE
    label: Optional[str] = None
    legend: Optional[str] = None
    leader: Optional[bool] = None
    frame: Optional[str] = None
    world: Optional[Point] = None
    world_points: Optional[List[Point]] = None
    point: Optional[Point] = None
    points: Optional[List[Point]] = None
    bbox: Optional[BBox] = None
    view: Optional[BBox] = None
    image_box: Optional[BBox] = None
    image_points: Optional[List[Point]] = None
    entries: Any = None
    position: Any = None
    target: Optional[str] = None
    scale: Optional[str] = None
    units: Optional[str] = None
    offset: float = 0.0
    adjustments: List[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> "PlanMark":
        if isinstance(raw, PlanMark):
            return raw
        kind = kind_of(raw)
        if kind is None:
            raise ValueError(f"'{raw.get('kind')}' is not a plan markup kind; "
                             f"they are {list(DRAW_KINDS)}")
        raw = dict(raw)
        notes: List[str] = []
        given = str(raw.get("kind") or "").strip().lower()
        if given != kind:
            notes.append(f"kind '{given}' was written as a {kind}")
        anchor = raw.pop("anchor", None)
        if anchor is not None:
            if not isinstance(anchor, dict):
                raise ValueError(f"the {kind} markup's anchor must be an "
                                 f"object")
            for k, v in anchor.items():
                if k not in ANCHOR_KEYS:
                    raise ValueError(
                        f"the anchor object holds '{k}', which is not an "
                        f"anchor; a plan markup's anchor is frame + x, y (or "
                        f"frame + points), points, point, bbox, or view + "
                        f"image_box / image_points")
                if raw.get(k) is not None and raw.get(k) != v:
                    raise ValueError(f"'{k}' is given twice, in the anchor "
                                     f"object and beside it")
                raw[k] = v
        unknown = set(raw) - set(FIELDS)
        if unknown:
            raise ValueError(f"unknown field(s) {sorted(unknown)} on the "
                             f"{kind} markup; its fields are "
                             f"{sorted(FIELDS)}")
        if "page" not in raw:
            raise ValueError(f"the {kind} markup has no page (0-based)")
        try:
            page = int(raw["page"])
        except (TypeError, ValueError):
            raise ValueError(f"page must be a 0-based integer, not "
                             f"{raw['page']!r}")
        m = cls(kind=kind, page=page, adjustments=notes)
        m.comment = str(raw.get("comment") or "")
        m.author = str(raw["author"]) if raw.get("author") else None
        col = raw.get("color", raw.get("colour"))
        if kind == "legend" and col is None:
            m.color = COLOR_NAMES["black"]
        else:
            m.color = parse_color(col)
        if raw.get("width", raw.get("line_width")) is not None:
            m.width = _num(raw.get("width", raw.get("line_width")), "width")
            if not 0.1 <= m.width <= 12:
                raise ValueError("width is a line width in points, 0.1-12")
        m.fill = bool(raw.get("fill", kind == "area"))
        m.target = str(raw["target"]).strip() if raw.get("target") else None
        label = raw.get("label")
        if kind == "label":
            label = label if label is not None else raw.get("text")
            if not str(label or "").strip():
                label = m.comment
            if not str(label or "").strip():
                raise ValueError("a label needs its text (label)")
        elif raw.get("text") is not None:
            raise ValueError(f"text is a label's own field; a {kind} takes "
                             f"label (drawn) and comment (listed)")
        m.label = str(label).strip() if label not in (None, "") else None
        if m.label and kind not in ("symbol", "label"):
            raise ValueError(f"label is drawn beside a symbol (or is a "
                             f"label's text), not a {kind}; put the words "
                             f"in comment")
        m.legend = (str(raw["legend"]).strip() or None
                    if raw.get("legend") is not None else None)
        if raw.get("leader") is not None:
            m.leader = bool(raw["leader"])
        if kind == "symbol":
            g = str(raw.get("glyph") or "circle").strip().lower()
            g = GLYPH_ALIASES.get(g, g)
            if g not in GLYPHS:
                raise ValueError(f"glyph {raw.get('glyph')!r}; glyphs are "
                                 f"{list(GLYPHS)}")
            m.glyph = g
            if raw.get("size") is not None:
                m.size = _num(raw["size"], "size")
                lo, hi = SYMBOL_SIZE_RANGE
                if not lo <= m.size <= hi:
                    raise ValueError(f"size is the symbol's width in points, "
                                     f"{lo:g}-{hi:g}")
        elif raw.get("glyph") is not None and kind != "legend":
            raise ValueError(f"glyph is a symbol's field, not a {kind}'s")
        _read_measure_fields(m, raw)
        if kind == "legend":
            m.entries = raw.get("entries", "auto")
            pos = raw.get("position", raw.get("bbox", raw.get("box")))
            if pos is None:
                pos = "free-area"
            if isinstance(pos, str):
                p = pos.strip().lower().replace("_", "-")
                if p not in POSITIONS:
                    raise ValueError(f"legend position {pos!r}; positions "
                                     f"are {list(POSITIONS)} or a bbox")
                m.position = p
            else:
                m.position = _box(pos, "legend position")
            return m
        if raw.get("entries") is not None or raw.get("position") is not None:
            raise ValueError(f"entries and position are the legend's "
                             f"fields, not a {kind}'s")
        _read_anchor(m, raw)
        return m


def _read_anchor(m: PlanMark, raw: Dict[str, Any]) -> None:
    """The one anchor a plan markup gives, checked against its kind."""
    one_point = m.kind in ("symbol", "label")
    pts_raw = raw.get("points", raw.get("polygon"))
    if raw.get("points") is not None and raw.get("polygon") is not None:
        raise ValueError("give points or polygon, not both")
    world = _xy(raw, f"the {m.kind} markup")
    ways = []
    if raw.get("frame") is not None:
        m.frame = str(raw["frame"])
        if one_point:
            if world is None:
                raise ValueError(f"a {m.kind} placed by frame needs x and y "
                                 f"in that frame's units")
            m.world = world
        else:
            if pts_raw is None:
                raise ValueError(f"a {m.kind} placed by frame needs points: "
                                 f"[[x, y], ...] in that frame's units")
            m.world_points = [_pair(p, "point") for p in pts_raw]
        ways.append("frame")
    elif world is not None:
        raise ValueError(f"x and y are survey coordinates: name their frame "
                         f"(anchor.frame), or give a page place as point")
    if raw.get("view") is not None or raw.get("image_box") is not None or \
            raw.get("image_points") is not None:
        if raw.get("view") is None:
            raise ValueError("image_box and image_points go with view: the "
                             "rect the zoomed look showed")
        m.view = _box(raw["view"], "view")
        if raw.get("image_box") is not None:
            m.image_box = _box(raw["image_box"], "image_box")
        if raw.get("image_points") is not None:
            m.image_points = [_pair(p, "image point")
                              for p in raw["image_points"]]
        if m.image_box is None and m.image_points is None:
            raise ValueError("view needs image_box (a place) or image_points "
                             "(a line's or shape's corners) on its 0-999 "
                             "grid")
        ways.append("view")
    if pts_raw is not None and m.frame is None:
        m.points = [_pair(p, "point") for p in pts_raw]
        ways.append("points")
    if raw.get("point") is not None:
        m.point = _pair(raw["point"], "point")
        ways.append("point")
    b = raw.get("bbox", raw.get("box"))
    if b is not None:
        m.bbox = _box(b, "bbox")
        ways.append("bbox")
    if not ways:
        raise ValueError(
            f"a {m.kind} needs an anchor from a tool result: frame + x, y "
            f"(or frame + points), points / point / bbox in page points, or "
            f"a zoomed view + image_box / image_points")
    if len(ways) > 1:
        raise ValueError(f"the {m.kind} markup gives {len(ways)} anchors "
                         f"({', '.join(ways)}); give one")
    if one_point and (m.points is not None or m.image_points is not None):
        raise ValueError(f"a {m.kind} is at one place: point, bbox, "
                         f"frame + x, y or view + image_box")
    if not one_point and (m.point is not None or m.image_box is not None):
        raise ValueError(f"a {m.kind} runs through several places: points, "
                         f"frame + points or view + image_points"
                         + (" (or a bbox for a rectangle)"
                            if m.kind in ("cloud", "polygon", "area")
                            else ""))
    if m.bbox is not None and m.kind in ("line", "arrow", "polyline",
                                         "dimension", "polylength"):
        raise ValueError(f"a {m.kind} runs through points, not a bbox")


def _min_points(kind: str) -> int:
    return {"line": 2, "arrow": 2, "polyline": 2, "polygon": 3,
            "cloud": 3, "dimension": 2, "polylength": 2,
            "area": 3}.get(kind, 1)


def _resolve(m: PlanMark, frames: Dict[str, Frame], page_box: BBox
             ) -> Tuple[Optional[List[Point]], str, Optional[str]]:
    """The displayed page points a mark goes through, how they were
    anchored, or why it cannot be placed."""
    how = "points"
    if m.frame is not None:
        fr = frames.get(m.frame)
        if fr is None:
            return None, "frame", (f"no frame '{m.frame}' in this call; "
                                   f"frames are {sorted(frames) or 'none'}")
        if not fr.fitted:
            return None, "frame", (f"frame '{m.frame}' was not fitted: "
                                   f"{fr.reason}")
        if fr.page != m.page:
            return None, "frame", (f"frame '{m.frame}' is page {fr.page}'s, "
                                   f"and this mark is on page {m.page}")
        world = [m.world] if m.world is not None else m.world_points
        pts = [fr.to_page(*w) for w in world or []]
        how = f"frame:{m.frame}"
    elif m.view is not None:
        how = "view"
        if m.image_box is not None:
            ib = m.image_box
            a = _image_point((ib[0], ib[1]), m.view)
            b = _image_point((ib[2], ib[3]), m.view)
            pts = [((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)]
            extent = 0.0
        else:
            pts = [_image_point(p, m.view) for p in m.image_points or []]
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            extent = max(max(xs) - min(xs), max(ys) - min(ys)) if pts else 0
        problem = _view_problem(m.view, extent, f"this {m.kind}'s place")
        if problem:
            return None, how, problem
    elif m.bbox is not None:
        x0, y0, x1, y1 = m.bbox
        if m.kind in ("symbol", "label"):
            pts, how = [((x0 + x1) / 2.0, (y0 + y1) / 2.0)], "bbox"
        else:
            pts, how = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], "bbox"
    elif m.point is not None:
        pts, how = [m.point], "point"
    else:
        pts = list(m.points or [])
    need = _min_points(m.kind)
    if m.kind in ("line", "arrow", "dimension") and len(pts) != 2:
        more = "a polylength" if m.kind == "dimension" else "a polyline"
        return None, how, (f"a {m.kind} runs between exactly 2 points; "
                           f"{len(pts)} given ({more} takes more)")
    if len(pts) < need:
        return None, how, (f"a {m.kind} needs at least {need} points; "
                           f"{len(pts)} given")
    x0, y0, x1, y1 = page_box
    off = [i for i, (x, y) in enumerate(pts)
           if not (x0 <= x <= x1 and y0 <= y <= y1)]
    if off:
        where = ", ".join(f"({pts[i][0]:.0f}, {pts[i][1]:.0f})"
                          for i in off[:4])
        what = ("this place is" if len(pts) == 1
                else f"{len(off)} of its points are")
        return None, how, (
            f"{what} off the sheet ({where} on a "
            f"{x1 - x0:.0f} x {y1 - y0:.0f} pt page): outside what the "
            f"sheet shows, so not drawn")
    return pts, how, None


class _PageContext:
    """What placing labels and a legend on one page needs: its box, the
    marks already on it, the drawing's ink, and what this call placed."""

    def __init__(self, page):
        self.page = page
        r = page.rect
        self.box: BBox = (float(r.x0), float(r.y0), float(r.x1),
                          float(r.y1))
        import pymupdf
        self.existing: List[BBox] = [
            to_display_bbox(page, annot_rect(a)) for a in page.annots()
            if a.type[0] != pymupdf.PDF_ANNOT_POPUP]
        self.symbols: List[BBox] = []
        self.labels: List[BBox] = []
        self.areas: List[BBox] = []
        self._ink = None

    def ink(self):
        """A summed-area table of the page's own ink (annotations left out),
        and its pixels per point."""
        if self._ink is None:
            import numpy as np
            import pymupdf
            x0, y0, x1, y1 = self.box
            w, h = max(x1 - x0, 1.0), max(y1 - y0, 1.0)
            s = min(1.0, math.sqrt(INK_MAP_MAX_PX / (w * h)))
            try:
                pix = self.page.get_pixmap(
                    matrix=pymupdf.Matrix(s, s), colorspace=pymupdf.csGRAY,
                    alpha=False, annots=False)
                grey = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
                    pix.height, pix.stride)[:, :pix.width]
                ink = (grey < INK_LEVEL).astype(np.int32)
                sat = np.zeros((ink.shape[0] + 1, ink.shape[1] + 1),
                               np.int64)
                sat[1:, 1:] = ink.cumsum(0).cumsum(1)
                self._ink = (sat, pix.width / w)
            except Exception:  # pragma: no cover - placement still works
                self._ink = (None, 1.0)
        return self._ink

    def ink_fraction(self, box: BBox) -> float:
        sat, s = self.ink()
        if sat is None:
            return 0.0
        h, w = sat.shape[0] - 1, sat.shape[1] - 1
        c0 = min(w, max(0, int((box[0] - self.box[0]) * s)))
        r0 = min(h, max(0, int((box[1] - self.box[1]) * s)))
        c1 = min(w, max(0, int(round((box[2] - self.box[0]) * s))))
        r1 = min(h, max(0, int(round((box[3] - self.box[1]) * s))))
        if c1 <= c0 or r1 <= r0:
            return 0.0
        n = sat[r1, c1] - sat[r0, c1] - sat[r1, c0] + sat[r0, c0]
        return float(n) / ((r1 - r0) * (c1 - c0))

    def inside(self, box: BBox, inset: float = 1.0) -> bool:
        x0, y0, x1, y1 = self.box
        return (box[0] >= x0 + inset and box[1] >= y0 + inset
                and box[2] <= x1 - inset and box[3] <= y1 - inset)


def _overlap(box: BBox, others: Sequence[BBox]) -> float:
    """The share of ``box`` the others cover (summed, capped at 1)."""
    area = max((box[2] - box[0]) * (box[3] - box[1]), 1e-9)
    total = 0.0
    for o in others:
        iw = min(box[2], o[2]) - max(box[0], o[0])
        ih = min(box[3], o[3]) - max(box[1], o[1])
        if iw > 0 and ih > 0:
            total += iw * ih / area
    return min(total, 1.0)


def _text_size(text: str, fontsize: float = LABEL_FONTSIZE
               ) -> Tuple[float, float]:
    """A label's width and height in points (as the writer sizes its
    labels)."""
    lines = text.split("\n")
    return (max(len(t) for t in lines) * fontsize * 0.62 + 6.0,
            len(lines) * fontsize * 1.25 + 4.0)


def _label_candidates(near: BBox, size: Tuple[float, float]):
    w, h = size
    cx, cy = (near[0] + near[2]) / 2.0, (near[1] + near[3]) / 2.0
    for k, g in enumerate(LABEL_RINGS):
        d = g * 0.75
        for j, side in enumerate(LABEL_DIRECTIONS):
            if side == "E":
                x0, y0 = near[2] + g, cy - h / 2.0
            elif side == "W":
                x0, y0 = near[0] - g - w, cy - h / 2.0
            elif side == "N":
                x0, y0 = cx - w / 2.0, near[1] - g - h
            elif side == "S":
                x0, y0 = cx - w / 2.0, near[3] + g
            elif side == "NE":
                x0, y0 = near[2] + d, near[1] - d - h
            elif side == "SE":
                x0, y0 = near[2] + d, near[3] + d
            elif side == "NW":
                x0, y0 = near[0] - d - w, near[1] - d - h
            else:   # SW
                x0, y0 = near[0] - d - w, near[3] + d
            yield k, j, (x0, y0, x0 + w, y0 + h)


def _place_label(ctx: _PageContext, text: str, near: BBox
                 ) -> Tuple[BBox, int]:
    """Where a label goes beside ``near``: inside the page, clear of the
    other labels and symbols this call placed, of the marks already on the
    page and of the drawing's ink, as close as that allows. Returns the box
    and its ring (0 = touching)."""
    size = _text_size(text)
    best, best_score, best_ring = None, None, 0
    placed = ctx.symbols + ctx.labels
    for k, j, box in _label_candidates(near, size):
        if not ctx.inside(box):
            continue
        hit = _overlap(box, placed)
        # touching another label or a symbol of this call loses to any
        # clear spot, however far
        score = ((100.0 + 60.0 * hit if hit > 0 else 0.0)
                 + 8.0 * _overlap(box, ctx.existing)
                 + 2.0 * ctx.ink_fraction(box)
                 + 0.06 * k + 0.004 * j)
        if best_score is None or score < best_score - 1e-9:
            best, best_score, best_ring = box, score, k
    if best is None:   # the page is smaller than the label: clamp it
        w, h = size
        x0 = min(max(near[2] + 2.0, ctx.box[0]), ctx.box[2] - w)
        y0 = min(max(near[1], ctx.box[1]), ctx.box[3] - h)
        best = (x0, y0, x0 + w, y0 + h)
    return best, best_ring


def _clip_to_box(inside: Point, outside: Point, box: BBox) -> Point:
    """Where the segment from ``inside`` (in ``box``) towards ``outside``
    leaves ``box``."""
    (x0, y0), (x1, y1) = inside, outside
    dx, dy = x1 - x0, y1 - y0
    ts = []
    if dx:
        ts += [(box[0] - x0) / dx, (box[2] - x0) / dx]
    if dy:
        ts += [(box[1] - y0) / dy, (box[3] - y0) / dy]
    ts = [t for t in ts if 0.0 <= t <= 1.0]
    t = min(ts) if ts else 0.0
    return (x0 + dx * t, y0 + dy * t)


# --- writing annotations ----------------------------------------------------

def _rect(page, box: BBox):
    import pymupdf
    return pymupdf.Rect(*from_display_bbox(page, box))


def _pts(page, pts: Sequence[Point]):
    return [from_display_point(page, x, y) for x, y in pts]


def _info(annot, author: str, comment: str, subject: str,
          created: str) -> None:
    from planlens.document.markup_writer import _name_uniquely
    annot.set_info(title=author, content=comment, subject=subject,
                   creationDate=created, modDate=created)
    _name_uniquely(annot)


def _style(annot, color, width: float, fill=None,
           opacity: Optional[float] = None, clouds: int = 0) -> None:
    if clouds:
        annot.set_border(width=width, clouds=clouds)
    else:
        annot.set_border(width=width)
    if fill is not None:
        annot.set_colors(stroke=color, fill=fill)
    else:
        annot.set_colors(stroke=color)
    if opacity is not None:
        annot.set_opacity(opacity)
    annot.update()


def _group(page, part, primary) -> None:
    """Tie ``part`` to ``primary`` as one markup (``/IRT`` + ``/RT
    /Group``), as the writer ties a label to its mark."""
    part.set_irt_xref(primary.xref)
    page.parent.xref_set_key(part.xref, "RT", "/Group")


def _glyph_vertices(glyph: str, c: Point, r: float) -> List[Point]:
    cx, cy = c
    if glyph == "diamond":
        return [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)]
    if glyph == "triangle":
        return [(cx, cy - r), (cx + r * 0.866, cy + r * 0.5),
                (cx - r * 0.866, cy + r * 0.5)]
    if glyph == "star":
        out = []
        for i in range(10):
            a = math.radians(-90 + 36 * i)
            rr = r if i % 2 == 0 else r * 0.42
            out.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        return out
    raise ValueError(glyph)


def _draw_glyph(page, glyph: str, c: Point, size: float, color, fill: bool,
                author: str, comment: str, subject: str, created: str):
    """A symbol's annotations: the primary one (which carries the comment)
    and its parts. Returns ``(primary, parts, displayed box)``."""
    r = size / 2.0
    cx, cy = c
    box = (cx - r, cy - r, cx + r, cy + r)
    width = max(0.6, min(1.5, size / 8.0))
    parts = []
    if glyph in ("circle", "circle-cross", "half-filled-circle"):
        prim = page.add_circle_annot(_rect(page, box))
        solid = fill and glyph != "half-filled-circle"
        _info(prim, author, comment, subject, created)
        _style(prim, color, width, fill=(color if solid else None))
        if glyph == "circle-cross":
            ink_color = (1.0, 1.0, 1.0) if fill else color
            k = r * 0.98
            cross = page.add_ink_annot([
                _pts(page, [(cx - k, cy), (cx + k, cy)]),
                _pts(page, [(cx, cy - k), (cx, cy + k)])])
            _info(cross, author, "", subject, created)
            _style(cross, ink_color, width)
            parts.append(cross)
        elif glyph == "half-filled-circle":
            half = [(cx, cy - r)]
            for i in range(1, 12):
                a = math.radians(-90 - 15 * i)
                half.append((cx + r * math.cos(a), cy + r * math.sin(a)))
            half.append((cx, cy + r))
            hp = page.add_polygon_annot(_pts(page, half))
            _info(hp, author, "", subject, created)
            _style(hp, color, 0.0, fill=color)
            parts.append(hp)
    elif glyph == "square":
        k = r * 0.9
        prim = page.add_rect_annot(_rect(page, (cx - k, cy - k, cx + k,
                                                cy + k)))
        _info(prim, author, comment, subject, created)
        _style(prim, color, width, fill=(color if fill else None))
    else:
        prim = page.add_polygon_annot(
            _pts(page, _glyph_vertices(glyph, c, r)))
        _info(prim, author, comment, subject, created)
        _style(prim, color, width, fill=(color if fill else None))
    for p in parts:
        _group(page, p, prim)
    return prim, parts, box


def _free_text(page, box: BBox, text: str, color, author: str,
               created: str, subject: str = "Label",
               comment: Optional[str] = None,
               fontsize: float = LABEL_FONTSIZE):
    annot = page.add_freetext_annot(
        _rect(page, box), text, fontsize=fontsize, text_color=color,
        border_width=0, rotate=int(page.rotation) % 360)
    annot.set_info(title=author, content=text if comment is None else comment,
                   subject=subject, creationDate=created, modDate=created)
    from planlens.document.markup_writer import _name_uniquely
    _name_uniquely(annot)
    annot.update()
    # PyMuPDF writes a default /CL on every FreeText; a label carries none
    # (see markup_writer._add_label).
    page.parent.xref_set_key(annot.xref, "CL", "null")
    return annot


def _leader(page, label_box: BBox, target: BBox, color, author: str,
            created: str):
    """A thin line from a label to the symbol it names."""
    lc = ((label_box[0] + label_box[2]) / 2.0,
          (label_box[1] + label_box[3]) / 2.0)
    tc = ((target[0] + target[2]) / 2.0, (target[1] + target[3]) / 2.0)
    start = _clip_to_box(lc, tc, label_box)
    end = _clip_to_box(tc, lc, target)
    line = page.add_line_annot(*_pts(page, [start, end]))
    _info(line, author, "", "Leader", created)
    _style(line, color, LEADER_WIDTH)
    return line


def _uid(page_index: int, annot) -> Optional[str]:
    nm = (annot.info or {}).get("id")
    return f"p{page_index}.n{nm}" if nm else None


def _union(boxes: Sequence[BBox]) -> BBox:
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


def _fix_cloud_seam(page, annot) -> None:
    """Stroke a cloud's appearance without closing its last scallop.

    MuPDF (1.27) draws a cloud as one subpath per scallop and ends with
    ``s`` (close and stroke), which closes the LAST scallop with a straight
    line back to where it began: a stray chord across one corner of every
    cloud, measured 2026-12-09. ``S`` strokes the same path open."""
    import re
    doc = page.parent
    kind, val = doc.xref_get_key(annot.xref, "AP/N")
    if kind != "xref":
        return
    xref = int(val.split()[0])
    stream = doc.xref_stream(xref) or b""
    fixed = re.sub(rb"(^|\s)s(\s+Q\s*)$", rb"\1S\2", stream)
    if fixed != stream:
        doc.update_stream(xref, fixed)


def _write_shape(page, m: PlanMark, pts: List[Point], author: str,
                 created: str, subject: Optional[str] = None,
                 clouds: int = 2):
    """A line, arrow, polyline, polygon or cloud; returns the annotation."""
    import pymupdf
    subject = subject or KIND_SUBJECT[m.kind]
    if m.kind in ("line", "arrow"):
        annot = page.add_line_annot(*_pts(page, pts))
        _info(annot, author, m.comment, subject, created)
        if m.kind == "arrow":
            annot.set_line_ends(pymupdf.PDF_ANNOT_LE_NONE,
                                pymupdf.PDF_ANNOT_LE_OPEN_ARROW)
        _style(annot, m.color, m.width)
        return annot
    if m.kind == "polyline":
        annot = page.add_polyline_annot(_pts(page, pts))
        _info(annot, author, m.comment, subject, created)
        _style(annot, m.color, m.width)
        return annot
    annot = page.add_polygon_annot(_pts(page, pts))
    _info(annot, author, m.comment, subject, created)
    _style(annot, m.color, m.width,
           fill=(m.color if m.fill else None),
           opacity=(AREA_FILL_OPACITY if m.fill else None),
           clouds=(clouds if m.kind == "cloud" else 0))
    if m.kind == "cloud":
        page.parent.xref_set_key(annot.xref, "IT", "/PolygonCloud")
        _fix_cloud_seam(page, annot)
    return annot


def _legend_entries(m: PlanMark, drawn: List[Dict[str, Any]]
                    ) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    if m.entries in (None, "auto"):
        out, seen = [], set()
        for d in drawn:
            if not d.get("legend"):
                continue
            key = (d["kind"], d.get("glyph"), d.get("fill"),
                   tuple(round(v, 3) for v in d["color"]), d["legend"])
            if key in seen:
                continue
            seen.add(key)
            out.append({"kind": d["kind"], "glyph": d.get("glyph"),
                        "fill": d.get("fill", False), "color": d["color"],
                        "text": d["legend"]})
        if not out:
            return [], ("entries 'auto' lists the marks of this call that "
                        "carry a legend text, and none does: give each "
                        "symbol (or line, cloud) legend: '<what it means>', "
                        "or give entries as [{glyph, fill, color, text}]")
        return out, None
    if not isinstance(m.entries, list) or not m.entries:
        return [], "entries is 'auto' or a list of {glyph, fill, color, text}"
    out = []
    for i, e in enumerate(m.entries):
        if not isinstance(e, dict) or not str(e.get("text") or "").strip():
            return [], f"legend entry {i} needs its text"
        kind = str(e.get("kind") or "symbol").strip().lower()
        kind = DRAW_KIND_ALIASES.get(kind, kind)
        if kind not in ("symbol", "line", "arrow", "polyline", "polygon",
                        "cloud"):
            return [], (f"legend entry {i}: kind {kind!r} cannot be shown "
                        f"in a legend")
        glyph = None
        if kind == "symbol":
            glyph = str(e.get("glyph") or "circle").strip().lower()
            glyph = GLYPH_ALIASES.get(glyph, glyph)
            if glyph not in GLYPHS:
                return [], (f"legend entry {i}: glyph {e.get('glyph')!r}; "
                            f"glyphs are {list(GLYPHS)}")
        out.append({"kind": kind, "glyph": glyph,
                    "fill": bool(e.get("fill", False)),
                    "color": parse_color(e.get("color", e.get("colour"))),
                    "text": str(e["text"]).strip()})
    return out, None


def _legend_place(ctx: _PageContext, size: Tuple[float, float],
                  position: Any) -> BBox:
    w, h = size
    x0, y0, x1, y1 = ctx.box
    if isinstance(position, tuple):
        bx0, by0 = position[0], position[1]
        return (bx0, by0, bx0 + max(w, position[2] - position[0]),
                by0 + max(h, position[3] - position[1]))
    if position != "free-area":
        left = x0 + CORNER_INSET if "left" in position else \
            x1 - CORNER_INSET - w
        top = y0 + CORNER_INSET if "top" in position else \
            y1 - CORNER_INSET - h
        return (left, top, left + w, top + h)
    step = max(10.0, min(x1 - x0, y1 - y0) / 40.0)
    taken = ctx.existing + ctx.symbols + ctx.labels + ctx.areas
    best, best_score = None, None
    ny = int(max(0, (y1 - y0 - h - 2 * CORNER_INSET) // step)) + 1
    nx = int(max(0, (x1 - x0 - w - 2 * CORNER_INSET) // step)) + 1
    for iy in range(ny):
        top = y1 - CORNER_INSET - h - iy * step
        for ix in range(nx):
            left = x1 - CORNER_INSET - w - ix * step
            box = (left, top, left + w, top + h)
            score = (ctx.ink_fraction(box) + 10.0 * _overlap(box, taken)
                     + 0.002 * (ix + iy))
            if best_score is None or score < best_score - 1e-9:
                best, best_score = box, score
    if best is None:
        left, top = x1 - CORNER_INSET - w, y1 - CORNER_INSET - h
        best = (left, top, left + w, top + h)
    return best


def _write_legend(page, ctx: _PageContext, m: PlanMark,
                  entries: List[Dict[str, Any]], author: str, created: str):
    fs = LABEL_FONTSIZE
    title = "LEGEND"
    row = max(14.0, max((DEFAULT_SYMBOL_SIZE + 5.0), fs * 1.5))
    swatch = 24.0
    text_w = max(_text_size(e["text"], fs)[0] for e in entries)
    text_w = max(text_w, _text_size(title, fs)[0])
    w = 8.0 + swatch + 6.0 + text_w + 6.0
    h = 6.0 + row * (len(entries) + 1) + 4.0
    box = _legend_place(ctx, (w, h), m.position)
    comment = m.comment or ("Legend: " + "; ".join(e["text"]
                                                   for e in entries))
    frame = page.add_rect_annot(_rect(page, box))
    _info(frame, author, comment, KIND_SUBJECT["legend"], created)
    _style(frame, m.color, 0.8, fill=(1.0, 1.0, 1.0))
    parts = []
    x0, y0 = box[0], box[1]
    tbox = (x0 + 8.0, y0 + 4.0, x0 + 8.0 + _text_size(title, fs)[0],
            y0 + 4.0 + row)
    parts.append(_free_text(page, tbox, title, m.color, author, created,
                            subject="Legend"))
    for i, e in enumerate(entries):
        ry = y0 + 6.0 + row * (i + 1)
        c = (x0 + 8.0 + swatch / 2.0, ry + row / 2.0)
        if e["kind"] == "symbol":
            prim, sub, _b = _draw_glyph(page, e["glyph"], c,
                                        DEFAULT_SYMBOL_SIZE, e["color"],
                                        e["fill"], author, "", "Legend",
                                        created)
            parts.extend([prim] + sub)
        else:
            sm = PlanMark(kind=e["kind"], page=m.page, color=e["color"],
                          fill=e["fill"])
            half = swatch / 2.0 - 2.0
            if e["kind"] in ("polygon", "cloud"):
                # a cloud's scallops stand out past its corners
                hw, hh = (half - 4.0, 2.5) if e["kind"] == "cloud" else \
                    (half, 4.0)
                pts = [(c[0] - hw, c[1] - hh), (c[0] + hw, c[1] - hh),
                       (c[0] + hw, c[1] + hh), (c[0] - hw, c[1] + hh)]
            else:
                pts = [(c[0] - half, c[1]), (c[0] + half, c[1])]
                if e["kind"] == "polyline":
                    sm.kind = "line"
            sm.width = 1.0
            parts.append(_write_shape(page, sm, pts, author, created,
                                      subject="Legend", clouds=1))
        lbox = (x0 + 8.0 + swatch + 6.0, ry + 1.0,
                x0 + 8.0 + swatch + 6.0 + _text_size(e["text"], fs)[0],
                ry + row - 1.0)
        parts.append(_free_text(page, lbox, e["text"], (0.0, 0.0, 0.0),
                                author, created, subject="Legend"))
    for p in parts:
        _group(page, p, frame)
    return frame, box, comment


def _read_measure_fields(m: PlanMark, raw: Dict[str, Any]) -> None:
    """A measurement's scale, units and offset, checked; refused on any
    other kind."""
    from planlens.document.scale import parse_ratio, ratio_magnification
    from planlens.ir.measure import normalize_unit
    given = [k for k in ("scale", "units", "offset")
             if raw.get(k) is not None]
    if m.kind not in MEASURE_KINDS:
        if given:
            raise ValueError(f"{', '.join(given)}: the measurement kinds' "
                             f"field(s) ({', '.join(MEASURE_KINDS)}), not "
                             f"a {m.kind}'s")
        return
    if raw.get("scale") is not None:
        text = " ".join(str(raw["scale"]).split())
        if ratio_magnification(parse_ratio(text)) is None:
            raise ValueError(f"scale {raw['scale']!r} is not a scale "
                             f"planlens reads; write it as the sheet prints "
                             f"it, such as '1:500' or '1 in = 20 ft'")
        m.scale = text
    if raw.get("units") is not None:
        unit = normalize_unit(str(raw["units"]).strip().lower())
        if unit not in MEASURE_UNITS:
            raise ValueError(f"units {raw['units']!r}; a measurement is "
                             f"stated in {list(MEASURE_UNITS)}")
        m.units = unit
    if raw.get("offset") is not None:
        if m.kind != "dimension":
            raise ValueError(f"offset is a dimension's field, not a "
                             f"{m.kind}'s")
        m.offset = _num(raw["offset"], "offset")
        if abs(m.offset) > OFFSET_MAX_PT:
            raise ValueError(f"offset is in points, at most "
                             f"{OFFSET_MAX_PT:g} either side")


def _path_len(pts: Sequence[Point]) -> float:
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


def _ring_area(pts: Sequence[Point]) -> float:
    ring = list(pts)
    twice = 0.0
    for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
        twice += ax * by - bx * ay
    return abs(twice) / 2.0


def _centroid(pts: Sequence[Point]) -> Point:
    return (sum(p[0] for p in pts) / len(pts),
            sum(p[1] for p in pts) / len(pts))


def _path_middle(pts: Sequence[Point]) -> Point:
    half = _path_len(pts) / 2.0
    for a, b in zip(pts, pts[1:]):
        d = math.dist(a, b)
        if d >= half and d > 0:
            t = half / d
            return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
        half -= d
    return pts[-1]


def _frame_world(fr: Frame, m: PlanMark, pts: Sequence[Point]
                 ) -> List[Point]:
    """The mark's points as east and north in the frame's length unit: the
    survey coordinates it was placed by, or its page points carried back
    through the fit."""
    if m.frame == fr.id and (m.world is not None or m.world_points):
        world = [m.world] if m.world is not None else m.world_points
        return [fr._en(*w) for w in world or []]
    (a, b, c), (d, e, f) = fr.matrix  # type: ignore[misc]
    det = a * e - b * d
    out = []
    for x, y in pts:
        dx, dy = x - c, y - f
        u = (e * dx - b * dy) / det
        v = (a * dy - d * dx) / det
        out.append((u + fr.mean[0], fr.mean[1] - v))
    return out


def _measure(m: PlanMark, pts: List[Point], frames: Dict[str, Frame],
             doc, page_box: BBox
             ) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """A measurement's value through the first scale it has, with a note
    for every other scale that disagrees: its own ``scale``, then a frame
    (the one it was placed by, or the page's one fitted frame), then the
    sheet's calibration in the PDF (a ``/VP`` viewport, which is where a
    viewer that calibrates a sheet writes it). ``(info, None)`` or
    ``(None, reason)``."""
    from planlens.document.scale import (page_viewports, parse_ratio,
                                         ratio_magnification, viewport_at)
    from planlens.ir.measure import LENGTH_IN_METRES, normalize_unit
    area = m.kind == "area"
    size = _ring_area(pts) if area else _path_len(pts)
    if size <= 0:
        return None, f"the {m.kind}'s points span nothing"
    found: List[Dict[str, Any]] = []
    if m.scale:
        parsed = parse_ratio(m.scale)
        unit = normalize_unit(parsed[3]) if parsed and parsed[3] else None
        found.append({"from": f"scale {m.scale}", "ratio": m.scale,
                      "m_per_pt": ratio_magnification(parsed) * PT_M,
                      "unit": unit})
    fr = frames.get(m.frame) if m.frame else None
    if fr is None and not m.frame:
        on_page = [f for f in frames.values()
                   if f.fitted and f.page == m.page]
        fr = on_page[0] if len(on_page) == 1 else None
    if fr is not None and fr.fitted:
        world = _frame_world(fr, m, pts)
        k = UNIT_M[fr.units]
        real = _ring_area(world) * k * k if area else _path_len(world) * k
        found.append({"from": f"frame:{fr.id}",
                      "ratio": fr.to_dict().get("scale"),
                      "m_per_pt": (math.sqrt(real / size) if area
                                   else real / size),
                      "real_m": real,
                      "unit": {"deg": "m", "usft": "ft"}.get(fr.units,
                                                             fr.units)})
    try:
        vps, _warnings = page_viewports(doc, doc[m.page], m.page)
        vp = viewport_at(vps, _centroid(pts),
                         (page_box[2] - page_box[0],
                          page_box[3] - page_box[1]))
    except Exception:                                  # pragma: no cover
        vp = None
    if vp is not None and vp.is_calibrated and vp.x_per_point and \
            vp.x_unit in LENGTH_IN_METRES:
        found.append({"from": "viewport" + (f" {vp.name}" if vp.name
                                            else ""),
                      "ratio": (vp.ratio or "").strip() or None,
                      "m_per_pt": (vp.x_per_point
                                   * LENGTH_IN_METRES[vp.x_unit]),
                      "unit": vp.x_unit})
    if not found:
        return None, ("no scale to measure by: give scale as the sheet "
                      "prints it ('1:500', '1 in = 20 ft'), place it by a "
                      "fitted frame, or measure on a sheet calibrated in "
                      "the PDF")
    use = found[0]
    unit = m.units or (use["unit"] if use["unit"] in MEASURE_UNITS
                       else "m")
    u_m = LENGTH_IN_METRES[unit]
    k = use["m_per_pt"]
    real_m = use["real_m"] if "real_m" in use else (
        size * k * k if area else size * k)
    value = real_m / (u_m * u_m) if area else real_m / u_m
    shown = f"{unit}{chr(178)}" if area else unit
    text = f"{value:.{0 if unit == 'mm' else 2}f} {shown}"
    notes = []
    for other in found[1:]:
        diff = abs(other["m_per_pt"] - k) / k
        if diff > SCALE_DISAGREEMENT:
            notes.append(
                f"{other['from']} gives "
                f"1:{_round_sig(other['m_per_pt'] / PT_M, 4):g} and "
                f"{use['from']} gives 1:{_round_sig(k / PT_M, 4):g}: they "
                f"differ by {diff:.0%}; the value uses {use['from']}")
    info: Dict[str, Any] = {
        "value": round(value, 6), "unit": shown, "text": text,
        "scale_from": use["from"],
        "scale": use["ratio"] or f"1:{_round_sig(k / PT_M, 4):g}",
        "length_unit": unit, "per_pt": k / u_m}
    if notes:
        info["notes"] = notes
    return info, None


def _pdf_str(text: str) -> str:
    """A PDF literal string of ``text`` (ASCII; anything else becomes ?)."""
    bs = chr(92)
    clean = "".join(ch if 32 <= ord(ch) < 127 else "?" for ch in text)
    return "(" + clean.replace(bs, bs + bs).replace("(", bs + "(").replace(
        ")", bs + ")") + ")"


def _measure_dict(info: Dict[str, Any]) -> str:
    """The annotation's ``/Measure``: rectilinear, its ``/X`` factor the
    length unit per point (the direction :mod:`planlens.document.scale`
    reads)."""
    u = _pdf_str(info["length_unit"])
    area_u = _pdf_str("sq " + info["length_unit"])
    per_pt = f"{info['per_pt']:.10g}"
    return ("<</Type/Measure/Subtype/RL/R" + _pdf_str(info["scale"])
            + "/X[<</Type/NumberFormat/U" + u + "/C " + per_pt + "/D 100>>]"
            + "/D[<</Type/NumberFormat/U" + u + "/C 1/D 100>>]"
            + "/A[<</Type/NumberFormat/U" + area_u + "/C 1/D 100>>]>>")


def _write_measure(page, m: PlanMark, pts: List[Point],
                   info: Dict[str, Any], author: str, created: str):
    """A dimension, polylength or area as the PDF's own measurement
    markup (``/IT`` + ``/Measure``, its value in ``/Contents``); returns
    ``(annotation, contents)``."""
    import pymupdf
    doc = page.parent
    contents = info["text"] + (f"; {m.comment}" if m.comment else "")
    if m.kind == "dimension":
        annot = page.add_line_annot(*_pts(page, pts))
        if m.offset:
            doc.xref_set_key(annot.xref, "LL", f"{m.offset:g}")
            doc.xref_set_key(annot.xref, "LLE", "3")
        # the value as the line's caption, drawn with the line
        doc.xref_set_key(annot.xref, "Cap", "true")
        doc.xref_set_key(annot.xref, "CP", "/Top")
        intent = "/LineDimension"
    elif m.kind == "polylength":
        annot = page.add_polyline_annot(_pts(page, pts))
        intent = "/PolyLineDimension"
    else:
        annot = page.add_polygon_annot(_pts(page, pts))
        intent = "/PolygonDimension"
    xref = annot.xref
    doc.xref_set_key(xref, "IT", intent)
    doc.xref_set_key(xref, "Measure", _measure_dict(info))
    annot = page.load_annot(xref)
    _info(annot, author, contents, KIND_SUBJECT[m.kind], created)
    if m.kind == "dimension":
        annot.set_line_ends(pymupdf.PDF_ANNOT_LE_OPEN_ARROW,
                            pymupdf.PDF_ANNOT_LE_OPEN_ARROW)
    filled = m.kind == "area" and m.fill
    _style(annot, m.color, m.width, fill=(m.color if filled else None),
           opacity=(AREA_FILL_OPACITY if filled else None))
    return annot, contents


def write_plan_marks(doc, plans: Sequence[Tuple[int, PlanMark]],
                     frame_specs: Sequence[Dict[str, Any]], author: str,
                     created: str):
    """Fit the frames and write the plan markups onto ``doc`` (an open
    ``pymupdf.Document``). Returns ``(written, skipped, frames, pages)``:
    :class:`~planlens.document.markup_writer.WrittenMarkup` rows, skipped
    rows with their reasons, each frame's report, and the pages drawn on.
    Symbols and shapes go on first, then the labels (so a label avoids every
    symbol of the call), then the legends."""
    from planlens.document.markup_writer import WrittenMarkup

    frames: Dict[str, Frame] = {}
    for spec in frame_specs:
        page_box = None
        if 0 <= spec["page"] < doc.page_count:
            r = doc[spec["page"]].rect
            page_box = (float(r.x0), float(r.y0), float(r.x1), float(r.y1))
            frames[spec["id"]] = fit_frame(spec, page_box)
        else:
            fr = Frame(id=spec["id"], page=spec["page"])
            fr.reason = (f"page {spec['page']} is outside this document, "
                         f"which has pages 0-{doc.page_count - 1}")
            frames[spec["id"]] = fr
    written: List[Any] = []
    skipped: List[Dict[str, Any]] = []
    pages: set = set()
    contexts: Dict[int, _PageContext] = {}
    pending: List[Dict[str, Any]] = []
    drawn: Dict[int, List[Dict[str, Any]]] = {}
    legends: List[Tuple[int, PlanMark]] = []

    def skip(index, m, reason):
        skipped.append({"index": index, "page": m.page, "kind": m.kind,
                        "reason": reason})

    def ctx_for(p):
        if p not in contexts:
            contexts[p] = _PageContext(doc[p])
        return contexts[p]

    for index, m in plans:
        if not 0 <= m.page < doc.page_count:
            skip(index, m, f"page {m.page} is outside this document, which "
                           f"has pages 0-{doc.page_count - 1}")
            continue
        if m.kind == "legend":
            legends.append((index, m))
            continue
        page = doc[m.page]
        ctx = ctx_for(m.page)
        pts, how, reason = _resolve(m, frames, ctx.box)
        if reason is not None:
            skip(index, m, reason)
            continue
        who = m.author or author
        if m.kind == "symbol":
            prim, parts, box = _draw_glyph(
                page, m.glyph, pts[0], m.size, m.color, m.fill, who,
                m.comment or (m.label or ""), KIND_SUBJECT["symbol"],
                created)
            ctx.symbols.append(box)
            row = WrittenMarkup(page=m.page, kind="symbol", anchored_by=how,
                                bbox=box, comment=m.comment or (m.label or ""),
                                author=who,
                                xref=prim.xref, label=m.label, index=index,
                                uid=_uid(m.page, prim))
            written.append(row)
            if m.label:
                pending.append({"row": row, "page": m.page, "text": m.label,
                                "near": box, "color": m.color,
                                "primary": prim, "leader": m.leader,
                                "author": who})
            drawn.setdefault(m.page, []).append(
                {"kind": "symbol", "glyph": m.glyph, "fill": m.fill,
                 "color": m.color, "legend": m.legend})
        elif m.kind == "label":
            c = pts[0]
            near = (c[0] - 1.0, c[1] - 1.0, c[0] + 1.0, c[1] + 1.0)
            row = WrittenMarkup(page=m.page, kind="label", anchored_by=how,
                                bbox=near, comment=m.comment or m.label,
                                author=who, label=m.label, index=index)
            written.append(row)
            pending.append({"row": row, "page": m.page, "text": m.label,
                            "near": near, "color": m.color, "primary": None,
                            "leader": m.leader, "author": who,
                            "comment": m.comment or m.label})
        elif m.kind in MEASURE_KINDS:
            info, reason = _measure(m, pts, frames, doc, ctx.box)
            if reason is not None:
                skip(index, m, reason)
                continue
            annot, contents = _write_measure(page, m, pts, info, who,
                                             created)
            box = to_display_bbox(page, annot_rect(annot))
            ctx.areas.append(box)
            row = WrittenMarkup(
                page=m.page, kind=m.kind, anchored_by=how, bbox=box,
                comment=contents, author=who, xref=annot.xref, index=index,
                uid=_uid(m.page, annot),
                measure={k: v for k, v in info.items()
                         if k not in ("length_unit", "per_pt")})
            written.append(row)
            if m.kind != "dimension":
                # a dimension's caption carries its value; a polylength's
                # goes beside the path's middle, an area's inside it
                c = (_centroid(pts) if m.kind == "area"
                     else _path_middle(pts))
                row.label = info["text"]
                pending.append({"row": row, "page": m.page,
                                "text": info["text"],
                                "near": (c[0] - 1.0, c[1] - 1.0,
                                         c[0] + 1.0, c[1] + 1.0),
                                "color": m.color, "primary": annot,
                                "leader": m.leader, "author": who})
        else:
            annot = _write_shape(page, m, pts, who, created)
            box = to_display_bbox(page, annot_rect(annot))
            ctx.areas.append(box)
            written.append(WrittenMarkup(
                page=m.page, kind=m.kind, anchored_by=how, bbox=box,
                comment=m.comment, author=who, xref=annot.xref,
                points_at=(pts[-1] if m.kind == "arrow" else None),
                index=index, uid=_uid(m.page, annot)))
            if m.legend:
                drawn.setdefault(m.page, []).append(
                    {"kind": m.kind, "fill": m.fill, "color": m.color,
                     "legend": m.legend})
        pages.add(m.page)

    for item in pending:
        page = doc[item["page"]]
        ctx = ctx_for(item["page"])
        box, ring = _place_label(ctx, item["text"], item["near"])
        ctx.labels.append(box)
        prim = item["primary"]
        row = item["row"]
        if prim is None:
            annot = _free_text(page, box, item["text"], item["color"],
                               item["author"], created,
                               comment=item.get("comment"))
            row.xref = annot.xref
            row.uid = _uid(item["page"], annot)
            row.bbox = box
            row.label_bbox = box
            anchor_box = item["near"]
            group_to = annot
        else:
            annot = _free_text(page, box, item["text"], item["color"],
                               item["author"], created)
            _group(page, annot, prim)
            row.label_bbox = box
            anchor_box = item["near"]
            group_to = prim
        want = item["leader"]
        if want or (want is None and ring >= LEADER_FROM_RING):
            line = _leader(page, box, anchor_box, item["color"],
                           item["author"], created)
            _group(page, line, group_to)

    for index, m in legends:
        page = doc[m.page]
        ctx = ctx_for(m.page)
        entries, reason = _legend_entries(m, drawn.get(m.page, []))
        if reason is not None:
            skip(index, m, reason)
            continue
        who = m.author or author
        frame_annot, box, comment = _write_legend(page, ctx, m, entries, who,
                                                  created)
        ctx.areas.append(box)
        written.append(WrittenMarkup(
            page=m.page, kind="legend",
            anchored_by=(m.position if isinstance(m.position, str)
                         else "bbox"),
            bbox=box, comment=comment, author=who,
            xref=frame_annot.xref, index=index,
            uid=_uid(m.page, frame_annot)))
        pages.add(m.page)
    return written, skipped, [f.to_dict() for f in frames.values()], pages


def render_checks(output: str, pages: Sequence[int], max_px: int = 1600,
                  out_dir: Optional[str] = None) -> List[Dict[str, Any]]:
    """A PNG of each marked page (``<name>_p<N>_check.png``), markups
    drawn, for a look at what landed where: in ``out_dir`` (a host's
    scratch folder, so the pictures are not taken for the user's files),
    else beside ``output``."""
    import pymupdf
    out = []
    stem = os.path.splitext(output)[0]
    if out_dir:
        stem = os.path.join(out_dir, os.path.basename(stem))
    doc = pymupdf.open(output)
    try:
        for p in sorted(set(pages)):
            if not 0 <= p < doc.page_count:
                continue
            page = doc[p]
            r = page.rect
            zoom = min(3.0, max_px / max(r.width, r.height, 1.0))
            pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom),
                                  annots=True, alpha=False)
            path = f"{stem}_p{p}_check.png"
            pix.save(path)
            out.append({"page": p, "path": os.path.abspath(path),
                        "px": [pix.width, pix.height]})
    finally:
        doc.close()
    return out


__all__ = ["DRAW_KINDS", "GLYPHS", "Frame", "PlanMark", "fit_frame",
           "is_plan_mark", "kind_of", "parse_color", "parse_frames",
           "render_checks", "write_plan_marks"]
