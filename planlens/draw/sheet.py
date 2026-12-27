"""
A :class:`~planlens.draw.description.Drawing` as ONE ezdxf document.

The object is drawn in model space at true size: in millimetres in a
section, in the site's own metres on a plan. The sheet
(border, title block, notes, table, scale bar, stamp) is drawn round it in
model space too, N times its printed size, so plotting the model at 1:N
gives the sheet; :mod:`planlens.draw.render` does exactly that for the PDF
page and the PNG, from this same document.

Fixed here and closed to a description: the layers with their colours and
line weights (:mod:`planlens.draw.layers`), the text heights (2.5 mm on the
sheet, 3.5 for the title and the stamp), the border, the title block and
the scale bar. The stamp's words are the host's
(:class:`~planlens.draw.style.SheetStyle`).

What was drawn for each part of the description, and which entity it is in
the DXF, is kept in ``SheetInfo.drawn``: :mod:`planlens.draw.checks` reads
the finished file back and compares each of them with the description.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from planlens.draw.lettering import (
    BOLD, REGULAR, WIDTH_FACTOR, ensure_fonts, fit, text_width, wrap,
)
from planlens.draw.description import (
    SCALES, SHEETS, Bar, Callout, Dimension, Drawing, DrawingError,
)
from planlens.draw import plan as _plans
from planlens.draw.layers import HATCH_KEY, LABEL_KEY, PATTERNS, Layers
from planlens.draw.style import SheetStyle

TEXT_STYLE = "SHEET"
BOLD_STYLE = "SHEET-BOLD"
DIM_STYLE = "SHEET-MM"

# Sizes on the sheet, mm.
TEXT_H = 2.5                # lettering (cap height)
TITLE_H = 3.5               # the title and the stamp
PITCH = 3.8                 # line pitch of 2.5 mm lettering (1.5 h)
MARGIN = 10.0               # sheet edge to border
PAD = 3.0
STRIP_W = 80.0              # the right-hand strip: notes over title block
ARROW = 2.0
DIM_GAP = 0.8               # dimension line to its number
MIN_BAR_W = 0.5             # least printed width of a bar drawn as a line
MIN_DOT_D = 0.9             # least printed diameter of a bar seen end-on
MARK_R = 2.9                # a callout mark's circle
LANDING = 2.0               # a leader's flat end
ROW_H = 4.5                 # table row (2.5 mm lettering, 1 mm clear)
GROUND_TICK = 1.6           # a ground line's short strokes: length
GROUND_STEP = 2.5           # and spacing along the line
CELL_PAD = 1.5


@dataclass
class SheetInfo:
    """What :func:`build_dxf` drew."""
    sheet: str = "letter"
    sheet_width_mm: float = 0.0
    sheet_height_mm: float = 0.0
    scale: int = 1
    scale_chosen_by: str = "code"       # or "given"
    #: model units to one millimetre of the sheet: N in a section (drawn in
    #: millimetres), N / 1000 on a plan (metres)
    k: float = 1.0
    view: str = "section"
    #: every layer the file defines
    layer_names: List[str] = field(default_factory=list)
    #: the layers of the symbols' labels
    label_layers: List[str] = field(default_factory=list)
    #: model-space point of the sheet's bottom-left corner (the page)
    origin: Tuple[float, float] = (0.0, 0.0)
    counts: Dict[str, int] = field(default_factory=dict)
    layers: List[str] = field(default_factory=list)
    n_entities: int = 0
    warnings: List[str] = field(default_factory=list)
    #: a plan's coordinate grid interval, metres (0: no grid)
    grid_step: float = 0.0
    #: one entry per thing drawn: ``kind`` (outline, hatch, line, bar,
    #: dimension, callout, scale_bar, or text), what it should be, and
    #: ``handles``: its entities in the DXF.
    drawn: List[Dict[str, Any]] = field(default_factory=list)
    #: the sheet's drawing area, mm on the sheet (x0, y0, x1, y1)
    area: Tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
    stamp: str = ""


# ---------------------------------------------------------------------------
# geometry shared by the fit test and the drawing
# ---------------------------------------------------------------------------

def second_unit_text(mm: float, unit: str) -> str:
    """``mm`` in a dimension's second unit, as printed in its brackets."""
    if unit == "m":
        return f"{mm / 1000.0:.3f} m"
    inches = mm / 25.4
    if unit == "in":
        return f"{inches:.1f} in."
    if unit == "ft":
        return f"{inches / 12.0:.2f} ft"
    # feet and inches to the nearest quarter inch
    quarters = int(round(inches * 4))
    feet, rem = divmod(quarters, 48)
    whole, frac = divmod(rem, 4)
    part = {0: "", 1: " 1/4", 2: " 1/2", 3: " 3/4"}[frac]
    if feet:
        return f"{feet}'-{whole}{part}\""
    return f"{whole}{part}\"".strip()


@dataclass
class _DimGeom:
    measured: float
    angle: float                    # of the dimension line, degrees
    a: Tuple[float, float]          # the dimension line's ends
    b: Tuple[float, float]
    base: Tuple[float, float]
    p1: Tuple[float, float]         # the points as the entity takes them
    p2: Tuple[float, float]
    distance: float                 # an aligned dimension's offset, model
    text: str                       # the DIMENSION's text ("<>" = measured)
    printed: str                    # as it prints, for measuring
    fits: bool
    location: Optional[Tuple[float, float]]     # the number, if moved
    box: Tuple[float, float, float, float]      # x0, y0, x1, y1 envelope
    centre: Tuple[float, float] = (0.0, 0.0)    # the number's centre
    text_box: Tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)


def _dim_geometry(dim: Dimension, n: float, unit: float = 1.0) -> _DimGeom:
    """``n``: model units to a millimetre of the sheet; ``unit``: model
    units in a real millimetre (0.001 on a plan, in metres)."""
    (x1, y1), (x2, y2) = dim.p1, dim.p2
    off = dim.offset_mm * n
    if dim.direction == "horizontal":
        y = (max(y1, y2) if off > 0 else min(y1, y2)) + off
        a, b, angle = (x1, y), (x2, y), 0.0
        measured = abs(x2 - x1)
    elif dim.direction == "vertical":
        x = (max(x1, x2) if off > 0 else min(x1, x2)) + off
        a, b, angle = (x, y1), (x, y2), 90.0
        measured = abs(y2 - y1)
    else:
        if (x2, y2) < (x1, y1):
            # measured left to right, so the number reads upright; the
            # dimension line stays on the side the description asked for
            (x1, y1), (x2, y2), off = (x2, y2), (x1, y1), -off
        length = math.hypot(x2 - x1, y2 - y1)
        nx, ny = -(y2 - y1) / length, (x2 - x1) / length
        a = (x1 + nx * off, y1 + ny * off)
        b = (x2 + nx * off, y2 + ny * off)
        angle = math.degrees(math.atan2(y2 - y1, x2 - x1))
        measured = length
    text = "<>" + dim.suffix
    decimals = 0 if unit == 1.0 else 2
    printed = f"{measured:.{decimals}f}{dim.suffix}"
    if dim.second_unit:
        extra = f" ({second_unit_text(measured / unit, dim.second_unit)})"
        text += extra
        printed += extra
    width = text_width(printed, TEXT_H) * n
    # room for the number (set above the line, half a millimetre clear
    # of each extension line) and, under it, the two arrowheads
    fits = max(width + 1.0 * n, 3.5 * ARROW * n) <= measured
    # the side the number sits on: above a horizontal line, left of a
    # vertical one (read from the right), as ezdxf sets it
    ux, uy = (b[0] - a[0]), (b[1] - a[1])
    ul = math.hypot(ux, uy) or 1.0
    ux, uy = ux / ul, uy / ul
    px, py = -uy, ux
    if (dim.direction == "horizontal" and py < 0) or (
            dim.direction == "vertical" and px > 0) or (
            dim.direction == "aligned" and (py < 0 or (py == 0 and px > 0))):
        px, py = -px, -py
    lift = (DIM_GAP + TEXT_H / 2.0) * n
    location = None
    if fits:
        cx, cy = (a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0
    else:
        reach = (ARROW + 1.5) * n + width / 2.0
        cx, cy = b[0] + ux * reach, b[1] + uy * reach
        location = (cx + px * lift, cy + py * lift)
    tx, ty = cx + px * lift, cy + py * lift
    half_w, half_h = width / 2.0, TEXT_H * n / 2.0
    ex = abs(ux) * half_w + abs(px) * half_h
    ey = abs(uy) * half_w + abs(py) * half_h
    xs = [x1, x2, a[0], b[0], tx - ex, tx + ex]
    ys = [y1, y2, a[1], b[1], ty - ey, ty + ey]
    return _DimGeom(measured=measured, angle=angle, a=a, b=b, base=a,
                    p1=(x1, y1), p2=(x2, y2), distance=off,
                    text=text, printed=printed, fits=fits, location=location,
                    centre=(tx, ty),
                    text_box=(tx - ex, ty - ey, tx + ex, ty + ey),
                    box=(min(xs), min(ys), max(xs), max(ys)))


@dataclass
class _CalloutGeom:
    side: int                               # +1 text to the right, -1 left
    vertices: List[Tuple[float, float]]     # the leader
    mark_centre: Optional[Tuple[float, float]]
    text_x: float
    lines: List[str]
    line_ys: List[float]
    box: Tuple[float, float, float, float]


def callout_lines(callout: Callout) -> List[str]:
    """A callout's text as the sheet breaks it."""
    return wrap(callout.text, callout.width_mm, TEXT_H)


def callout_size(callout: Callout) -> Tuple[float, float]:
    """A callout's width and height on the sheet (mm), from the leader's
    landing to the far end of its text."""
    lines = callout_lines(callout)
    width = LANDING + max(text_width(s, TEXT_H) for s in lines) + 1.0
    if callout.mark:
        width += 2.0 * MARK_R + 0.6
    return width, max(len(lines) * PITCH, 2.0 * MARK_R)


def _callout_geometry(c: Callout, n: float) -> _CalloutGeom:
    side = 1 if c.text_at[0] >= c.at[0] else -1
    end = (c.text_at[0] + side * LANDING * n, c.text_at[1])
    x = end[0]
    mark_centre = None
    if c.mark:
        mark_centre = (x + side * MARK_R * n, end[1])
        x += side * (2.0 * MARK_R + 0.6) * n
    x += side * 1.0 * n
    lines = callout_lines(c)
    count = len(lines)
    ys = [end[1] + ((count - 1) / 2.0 - i) * PITCH * n for i in range(count)]
    width = max(text_width(s, TEXT_H) for s in lines) * n
    half = max(count * PITCH, 2.0 * MARK_R) * n / 2.0
    xs = [c.at[0], c.text_at[0], x, x + side * width]
    return _CalloutGeom(side=side, vertices=[c.at, c.text_at, end],
                        mark_centre=mark_centre, text_x=x, lines=lines,
                        line_ys=ys,
                        box=(min(xs), min(c.at[1], end[1] - half),
                             max(xs), max(c.at[1], end[1] + half)))


def ground_strokes(points, n: float):
    """The short strokes drawn under a ground line (the plain ground
    convention), as (start, end) pairs in model mm: GROUND_TICK long at
    45 degrees, every GROUND_STEP along the line, on the side below it
    (right of a vertical stretch). They tell the ground apart from a
    dimension's extension line running level beside it."""
    out = []
    step, tick = GROUND_STEP * n, GROUND_TICK * n
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        length = math.hypot(x1 - x0, y1 - y0)
        if length < step:
            continue
        ux, uy = (x1 - x0) / length, (y1 - y0) / length
        nx, ny = uy, -ux                    # right of the direction
        if ny > 1e-9 or (abs(ny) <= 1e-9 and nx < 0):
            nx, ny = -nx, -ny               # below the line
        ax, ay = (ux, uy) if ux < 0 else (-ux, -uy)   # toward -x
        dx = (nx + ax) / math.sqrt(2.0) * tick
        dy = (ny + ay) / math.sqrt(2.0) * tick
        count = int(length // step)
        start = (length - (count - 1) * step) / 2.0
        for k in range(count):
            t = start + k * step
            px, py = x0 + ux * t, y0 + uy * t
            out.append(((px, py), (px + dx, py + dy)))
    return out


def bar_width(bar: Bar, n: float) -> float:
    """The width (or dot diameter) a bar is drawn at, model mm."""
    least = (MIN_BAR_W if bar.kind == "path" else MIN_DOT_D) * n
    return max(bar.diameter_mm, least)


def content_box(drawing: Drawing, n: float
                ) -> Tuple[float, float, float, float]:
    """The box round everything of ``drawing`` with ``n`` model units to a
    millimetre of the sheet: the object, its symbols, its dimensions and
    its callouts."""
    xs: List[float] = []
    ys: List[float] = []
    for group in (drawing.outlines, drawing.lines):
        for item in group:
            xs.extend(p[0] for p in item.points)
            ys.extend(p[1] for p in item.points)
    for line in drawing.lines:
        if line.layer == "ground":        # its strokes reach below it
            tick = GROUND_TICK * n
            xs.extend(p[0] - tick for p in line.points)
            ys.extend(p[1] - tick for p in line.points)
    for bar in drawing.bars:
        half = bar_width(bar, n) / 2.0
        xs.extend(v for p in bar.points for v in (p[0] - half, p[0] + half))
        ys.extend(v for p in bar.points for v in (p[1] - half, p[1] + half))
    for symbol in drawing.symbols:
        reach = drawing.symbol_set(symbol.set).size_mm * n / 2.0
        xs.extend((symbol.at[0] - reach, symbol.at[0] + reach))
        ys.extend((symbol.at[1] - reach, symbol.at[1] + reach))
    boxes = [_dim_geometry(d, n, drawing.unit).box
             for d in drawing.dimensions]
    boxes += [_callout_geometry(c, n).box for c in drawing.callouts]
    for x0, y0, x1, y1 in boxes:
        xs.extend((x0, x1))
        ys.extend((y0, y1))
    return min(xs), min(ys), max(xs), max(ys)


# ---------------------------------------------------------------------------
# the sheet's furniture, laid out on paper (mm, origin bottom left)
# ---------------------------------------------------------------------------

@dataclass
class _Plan:
    width: float
    height: float
    table_cols: List[float]             # column widths
    table_h: float
    note_lines: List[List[str]]         # per note, its wrapped lines
    notes_h: float
    title_lines: List[str]
    title_block_h: float
    area: Tuple[float, float, float, float]     # x0, y0, x1, y1
    strip_w: float = STRIP_W            # the right-hand strip's width
    title_cut: bool = False             # the title ran past three lines
    legend_rows: List[List[str]] = field(default_factory=list)
    legend_h: float = 0.0


_TB_ROWS = 4                # the title block's rows under the title
_TB_ROW_H = 5.5
_NOTE_INDENT = 5.0
_NOTE_GAP = 1.0             # between two notes
#: The right-hand strip's widths, tried in turn until the notes fit (real
#: descriptions carry more notes than 80 mm holds on a letter sheet). A wider strip narrows the drawing area.
STRIP_WIDTHS: Tuple[float, ...] = (STRIP_W, 100.0, 120.0)


def _plan(drawing: Drawing) -> _Plan:
    width, height = SHEETS[drawing.sheet.size]
    for strip_w in STRIP_WIDTHS:
        inner_w = strip_w - 2.0 * PAD
        title_all = wrap(drawing.title_block.title, inner_w, TITLE_H, True)
        title_lines = title_all[:3]
        title_cut = len(title_all) > 3
        if title_cut:
            title_lines[2] = fit(" ".join(title_all[2:]), inner_w, TITLE_H,
                                 True)
        title_block_h = (len(title_lines) * (TITLE_H * 1.6) + 3.0
                         + _TB_ROWS * _TB_ROW_H)

        note_lines = [wrap(note, inner_w - _NOTE_INDENT, TEXT_H)
                      for note in _plans.plan_notes(drawing) + drawing.notes]
        notes_h = 0.0
        if note_lines:
            notes_h = (PITCH + 2.0 + sum(len(ls) * PITCH + _NOTE_GAP
                                         for ls in note_lines))
        strip_room = height - 2.0 * MARGIN - title_block_h - 2.0 * PAD
        rows = _plans.legend_rows(drawing, inner_w)
        legend_h = _plans.legend_height(rows, PITCH)
        if legend_h:
            legend_h += 2.0             # clear of the notes above it
        if notes_h + legend_h <= strip_room:
            break
    else:
        raise DrawingError(
            f"The notes{' and the legend' if legend_h else ''} need "
            f"{notes_h + legend_h:.0f} mm of the sheet's notes column "
            f"and it has {strip_room:.0f} mm on a {drawing.sheet.size} "
            f"sheet, even {strip_w:.0f} mm wide. Give fewer or shorter "
            "notes, or a larger sheet (tabloid, a3).")

    table_cols: List[float] = []
    table_h = 0.0
    table = drawing.table
    if table is not None:
        for j, header in enumerate(table.headers):
            cells = [header] + [row[j] for row in table.rows]
            widest = max(text_width(c, TEXT_H, bold=(i == 0))
                         for i, c in enumerate(cells))
            table_cols.append(widest + 2.0 * CELL_PAD)
        table_h = (len(table.rows) + 1) * ROW_H + (PITCH + 1.5 if table.title
                                                    else 0.0)
        room = (width - 2.0 * MARGIN - strip_w - 2.0 * PAD
                - (85.0 if drawing.view == "plan" else 55.0))
        if sum(table_cols) > room:
            raise DrawingError(
                f"The table is {sum(table_cols):.0f} mm wide and a "
                f"{drawing.sheet.size} sheet has {room:.0f} mm for it. "
                "Shorten its cells or headers, give fewer columns, or a "
                "larger sheet (tabloid, a3).")

    plan = drawing.view == "plan"
    band_h = max(table_h, _plans.NORTH_H + 4.0 if plan else 13.0)
    edge = _plans.GRID_LABEL if plan and drawing.grid else 0.0
    area = (MARGIN + PAD + edge, MARGIN + PAD + band_h + PAD + edge,
            width - MARGIN - strip_w - PAD,
            height - MARGIN - PAD - (TITLE_H + 3.0) - PAD)
    return _Plan(width=width, height=height, table_cols=table_cols,
                 table_h=table_h, note_lines=note_lines, notes_h=notes_h,
                 title_lines=title_lines, title_block_h=title_block_h,
                 area=area, strip_w=strip_w, title_cut=title_cut,
                 legend_rows=rows, legend_h=legend_h)


def choose_scale(drawing: Drawing) -> Tuple[int, str]:
    """N of 1:N for ``drawing``: the given one if it fits, else the
    smallest standard N at which the object with its dimensions and
    callouts fits the sheet's drawing area. Raises :class:`DrawingError`
    when the given scale, or none, fits."""
    plan = _plan(drawing)
    area_w = plan.area[2] - plan.area[0]
    area_h = plan.area[3] - plan.area[1]

    def fits(n: int) -> bool:
        k = n * drawing.unit
        x0, y0, x1, y1 = content_box(drawing, k)
        slack = 1e-6 * drawing.unit
        return ((x1 - x0) <= area_w * k + slack
                and (y1 - y0) <= area_h * k + slack)

    first = next((n for n in drawing.scales if fits(n)), None)
    given = drawing.sheet.scale
    if given is not None:
        if fits(given):
            return given, "given"
        k = given * drawing.unit
        x0, y0, x1, y1 = content_box(drawing, k)
        hint = (f"The largest standard scale that fits is 1:{first}."
                if first else "No standard scale fits; use a larger sheet.")
        raise DrawingError(
            f"At 1:{given} the drawing with its dimensions and callouts is "
            f"{(x1 - x0) / k:.0f} x {(y1 - y0) / k:.0f} mm on the "
            f"sheet, and a {drawing.sheet.size} sheet's drawing area is "
            f"{area_w:.0f} x {area_h:.0f} mm. {hint}")
    if first is None:
        raise DrawingError(
            f"The drawing does not fit a {drawing.sheet.size} sheet at any "
            f"standard scale up to 1:{drawing.scales[-1]}. Use a larger "
            "sheet or check the coordinates ("
            f"{'metres' if drawing.view == 'plan' else 'millimetres'}).")
    return first, "code"


# ---------------------------------------------------------------------------
# the DXF
# ---------------------------------------------------------------------------

def _filleted(points, radius):
    """``points`` as LWPOLYLINE (x, y, bulge) vertices, the corners
    rounded to ``radius``."""
    pts = [points[0]]
    for p in points[1:]:
        if math.hypot(p[0] - pts[-1][0], p[1] - pts[-1][1]) > 1e-9:
            pts.append(p)
    if len(pts) < 3 or radius <= 0:
        return [(p[0], p[1], 0.0) for p in pts]
    out = [(pts[0][0], pts[0][1], 0.0)]
    for i in range(1, len(pts) - 1):
        p0, p, p2 = pts[i - 1], pts[i], pts[i + 1]
        l1 = math.hypot(p[0] - p0[0], p[1] - p0[1])
        l2 = math.hypot(p2[0] - p[0], p2[1] - p[1])
        u1 = ((p[0] - p0[0]) / l1, (p[1] - p0[1]) / l1)
        u2 = ((p2[0] - p[0]) / l2, (p2[1] - p[1]) / l2)
        cross = u1[0] * u2[1] - u1[1] * u2[0]
        dot = max(-1.0, min(1.0, u1[0] * u2[0] + u1[1] * u2[1]))
        turn = math.acos(dot)
        if turn < 1e-6 or abs(math.pi - turn) < 1e-6:
            out.append((p[0], p[1], 0.0))
            continue
        t = min(radius * math.tan(turn / 2.0), 0.45 * l1, 0.45 * l2)
        bulge = math.tan(turn / 4.0) * (1.0 if cross > 0 else -1.0)
        out.append((p[0] - u1[0] * t, p[1] - u1[1] * t, bulge))
        out.append((p[0] + u2[0] * t, p[1] + u2[1] * t, 0.0))
    out.append((pts[-1][0], pts[-1][1], 0.0))
    return out


class _Builder:
    """Draws one :class:`Drawing` into a new ezdxf document."""

    def __init__(self, drawing: Drawing, style: Optional[SheetStyle] = None):
        import ezdxf

        ensure_fonts()
        self.drawing = drawing
        self.style = style or SheetStyle()
        self.plan = _plan(drawing)
        self.n, chosen_by = choose_scale(drawing)
        self.info = SheetInfo(sheet=drawing.sheet.size,
                              sheet_width_mm=self.plan.width,
                              sheet_height_mm=self.plan.height,
                              scale=self.n, scale_chosen_by=chosen_by,
                              area=self.plan.area, view=drawing.view,
                              k=self.n * drawing.unit,
                              stamp=self.style.stamp)
        self.k = n = self.info.k
        self.layers = Layers(drawing.view)
        self.doc = doc = ezdxf.new("R2010", setup=["linetypes"])
        doc.units = 6 if drawing.view == "plan" else 4   # metres or mm
        doc.header["$MEASUREMENT"] = 1          # metric
        doc.header["$LTSCALE"] = float(n)
        doc.header["$DIMSCALE"] = float(n)
        self.msp = doc.modelspace()

        doc.styles.add(TEXT_STYLE, font=REGULAR).dxf.width = WIDTH_FACTOR
        doc.styles.add(BOLD_STYLE, font=BOLD).dxf.width = WIDTH_FACTOR
        # Our own dimension style: millimetres measured as drawn (the
        # stock EZDXF style multiplies the measurement by 100), whole
        # numbers, sized on the sheet and scaled by N.
        doc.dimstyles.new(DIM_STYLE, dxfattribs={
            "dimtxsty": TEXT_STYLE, "dimtxt": TEXT_H, "dimasz": ARROW,
            "dimexo": 1.0, "dimexe": 1.5, "dimgap": DIM_GAP,
            "dimscale": float(n), "dimlfac": 1.0, "dimrnd": 0,
            "dimdec": 2 if drawing.view == "plan" else 0, "dimdsep": 46,
            "dimtad": 1, "dimzin": 0 if drawing.view == "plan" else 8, "dimlunit": 2, "dimtih": 0,
            # the code's own fit test places every number; ezdxf never
            # moves one on its own judgement (a review's finding)
            "dimtix": 1,
            "dimtoh": 0, "dimclrd": 256, "dimclre": 256, "dimclrt": 256,
            "dimblk": "", "dimtsz": 0.0,
        })

        # where the sheet sits in model space: the content centred in the
        # drawing area
        x0, y0, x1, y1 = content_box(drawing, n)
        ax0, ay0, ax1, ay1 = self.plan.area
        self.ox = (x0 + x1) / 2.0 - n * (ax0 + ax1) / 2.0
        self.oy = (y0 + y1) / 2.0 - n * (ay0 + ay1) / 2.0
        self.info.origin = (self.ox, self.oy)
        self.counts = {"outlines": 0, "hatches": 0, "lines": 0, "bars": 0,
                       "bar_dots": 0, "dimensions": 0, "callouts": 0,
                       "notes": 0, "table_rows": 0}

    # -- paper helpers ----------------------------------------------------

    def P(self, x: float, y: float) -> Tuple[float, float]:
        """A point on the sheet (mm from its bottom-left corner) in model
        space."""
        return (self.ox + self.k * x, self.oy + self.k * y)

    def on_sheet(self, p) -> Tuple[float, float]:
        """A model-space point, in mm on the sheet."""
        return (p[0] - self.ox) / self.k, (p[1] - self.oy) / self.k

    def _on(self, key: str, status: Optional[str] = None) -> Dict[str, Any]:
        """The attributes that put an entity on ``key``'s layer, drawn
        as ``key`` is: a key that shares its layer with another drawn
        differently says how on the entity."""
        return self.layers.attribs(key, status)

    def _drew(self, kind: str, *entities, **what) -> None:
        """Remember what was drawn and which entities it is."""
        self.info.drawn.append(
            {"kind": kind, **what,
             "handles": [e.dxf.handle for e in entities]})

    def _text(self, text: str, at, height: float, layer: str, *,
              bold: bool = False, align: str = "LEFT",
              rotation: float = 0.0):
        """One line of text at model point ``at`` (``height`` on the
        sheet)."""
        from ezdxf.enums import TextEntityAlignment as A

        if not text:
            return None
        entity = self.msp.add_text(text, height=height * self.k, dxfattribs={
            "style": BOLD_STYLE if bold else TEXT_STYLE,
            "width": WIDTH_FACTOR, "rotation": rotation,
            **self._on(layer)})
        entity.set_placement(at, align=getattr(A, align))
        self._drew("text", entity, text=text, height_mm=height, bold=bold)
        return entity

    def _paper_text(self, text, x, y, height, layer, **kw):
        return self._text(text, self.P(x, y), height, layer, **kw)

    def _paper_line(self, x0, y0, x1, y1, layer):
        self.msp.add_line(self.P(x0, y0), self.P(x1, y1),
                          dxfattribs=self._on(layer))

    def _paper_box(self, x0, y0, x1, y1, layer):
        return self.msp.add_lwpolyline(
            [self.P(x0, y0), self.P(x1, y0), self.P(x1, y1), self.P(x0, y1)],
            close=True, dxfattribs=self._on(layer))

    def _solid(self, path, layer: str):
        """A solid-filled closed path of (x, y[, bulge]) vertices."""
        hatch = self.msp.add_hatch(dxfattribs={"color": 256,
                                               **self._on(layer)})
        hatch.paths.add_polyline_path(path, is_closed=True)
        return hatch

    # -- the object -------------------------------------------------------

    def _outlines(self):
        n = self.k
        for outline in self.drawing.outlines:
            if outline.hatch != "none":
                pattern, per_n = PATTERNS[outline.hatch]
                hatch = self.msp.add_hatch(dxfattribs={
                    "color": 256, **self._on(HATCH_KEY[outline.hatch])})
                hatch.set_pattern_fill(pattern, scale=per_n * n)
                hatch.paths.add_polyline_path(outline.points, is_closed=True)
                self.counts["hatches"] += 1
                self._drew("hatch", hatch,
                           layer=self.layers.name(HATCH_KEY[outline.hatch]),
                           points=list(outline.points))
            entity = self.msp.add_lwpolyline(outline.points, close=True,
                                             dxfattribs=self._on(
                                                 outline.layer,
                                                 outline.status))
            self._drew("outline", entity,
                       layer=self.layers.name(outline.layer, outline.status),
                       points=list(outline.points))
            self.counts["outlines"] += 1

    def _lines(self):
        for line in self.drawing.lines:
            attribs = self._on(line.layer, line.status)
            if len(line.points) == 2:
                entity = self.msp.add_line(line.points[0], line.points[1],
                                           dxfattribs=attribs)
            else:
                entity = self.msp.add_lwpolyline(line.points,
                                                 dxfattribs=attribs)
            self._drew("line", entity,
                       layer=self.layers.name(line.layer, line.status),
                       points=list(line.points))
            if line.layer == "ground":
                for a, b in ground_strokes(line.points, self.k):
                    self.msp.add_line(a, b, dxfattribs={
                        "layer": attribs["layer"], "lineweight": 25})
            self.counts["lines"] += 1

    def _bars(self):
        n = self.k
        thin_line = thin_dot = False
        for bar in self.drawing.bars:
            drawn = bar_width(bar, n)
            if bar.kind == "path":
                thin_line = thin_line or drawn > bar.diameter_mm
                entity = self.msp.add_lwpolyline(
                    _filleted(bar.points, bar.bend_radius_mm), format="xyb",
                    dxfattribs={**self._on("bars"),
                                "const_width": drawn})
                self._drew("bar", entity, layer=self.layers.name("bars"),
                           ends=[bar.points[0], bar.points[-1]])
                self.counts["bars"] += 1
            else:
                thin_dot = thin_dot or drawn > bar.diameter_mm
                r = drawn / 2.0
                dots = []
                for x, y in bar.points:
                    dots.append(self._solid(
                        [(x - r, y, 1.0), (x + r, y, 1.0)], "bars"))
                    self.counts["bar_dots"] += 1
                self._drew("bar_dots", *dots, layer=self.layers.name("bars"),
                           points=list(bar.points))
                self.counts["bars"] += 1
        if thin_line:
            self.info.warnings.append(
                f"At 1:{self.n} a bar thinner than {MIN_BAR_W * n:g} mm would "
                f"print under {MIN_BAR_W} mm wide; such bars are drawn "
                f"{MIN_BAR_W} mm wide on the sheet, wider than to scale.")
        if thin_dot:
            self.info.warnings.append(
                f"At 1:{self.n} a bar seen end-on thinner than {MIN_DOT_D * n:g} "
                f"mm would print under {MIN_DOT_D} mm across; such bars are "
                f"drawn {MIN_DOT_D} mm across on the sheet, larger than to "
                "scale.")

    def _dimensions(self):
        n = self.k
        attribs = self._on("dims")
        for dim in self.drawing.dimensions:
            g = _dim_geometry(dim, n, self.drawing.unit)
            if dim.direction == "aligned":
                style = self.msp.add_aligned_dim(
                    p1=g.p1, p2=g.p2, distance=g.distance,
                    text=g.text, dimstyle=DIM_STYLE, dxfattribs=attribs)
            else:
                style = self.msp.add_linear_dim(
                    base=g.base, p1=dim.p1, p2=dim.p2, angle=g.angle,
                    text=g.text, dimstyle=DIM_STYLE, dxfattribs=attribs)
            # every number is placed where the code laid it out (ezdxf
            # would choose its own side for a dimension given right to
            # left or top to bottom)
            style.set_location(g.centre, leader=False, relative=False)
            style.render()
            self._drew("dimension", style.dimension,
                       layer=self.layers.name("dims"),
                       measured=g.measured, text=g.printed,
                       text_box=g.text_box,
                       upright=abs(g.angle) % 90.0 < 1e-6)
            self.counts["dimensions"] += 1

    def _callouts(self):
        n = self.k
        attribs = self._on("callouts")
        for callout in self.drawing.callouts:
            g = _callout_geometry(callout, n)
            leader = self.msp.add_leader(g.vertices, dimstyle=DIM_STYLE,
                                         dxfattribs=dict(attribs))
            self._drew("callout", leader, layer=self.layers.name("callouts"),
                       points=list(g.vertices))
            if g.mark_centre is not None:
                self.msp.add_circle(g.mark_centre, MARK_R * n,
                                    dxfattribs=dict(attribs))
                self._text(callout.mark, g.mark_centre, TEXT_H, "callouts",
                           bold=True, align="MIDDLE_CENTER")
            align = "MIDDLE_LEFT" if g.side > 0 else "MIDDLE_RIGHT"
            for line, y in zip(g.lines, g.line_ys):
                self._text(line, (g.text_x, y), TEXT_H, "callouts",
                           align=align)
            self.counts["callouts"] += 1

    # -- the sheet --------------------------------------------------------

    def _border_and_stamp(self):
        p = self.plan
        self._paper_box(MARGIN, MARGIN, p.width - MARGIN, p.height - MARGIN,
                        "border")
        x = p.width - MARGIN - p.strip_w
        self._paper_line(x, MARGIN, x, p.height - MARGIN, "title")
        # the stamp, top left, boxed
        stamp = self.style.stamp
        w = text_width(stamp, TITLE_H, bold=True)
        room = p.area[2] - p.area[0] - 4.0
        if w > room:
            raise DrawingError(
                f"The stamp is {w:.0f} mm wide and a "
                f"{self.drawing.sheet.size} sheet has {room:.0f} mm for "
                "it: use a larger sheet (tabloid, a3).")
        x0 = MARGIN + PAD
        y1 = p.height - MARGIN - PAD
        y0 = y1 - TITLE_H - 3.0
        self._paper_box(x0, y0, x0 + w + 4.0, y1, "stamp")
        self._paper_text(stamp, x0 + 2.0, (y0 + y1) / 2.0, TITLE_H, "stamp",
                         bold=True, align="MIDDLE_LEFT")

    def _title_block(self):
        p = self.plan
        tb = self.drawing.title_block
        x0 = p.width - MARGIN - p.strip_w
        x1 = p.width - MARGIN
        y0 = MARGIN
        y1 = y0 + p.title_block_h
        self._paper_line(x0, y1, x1, y1, "title")
        if p.title_cut:
            self.info.warnings.append(
                "Title block: the title is longer than its three lines and "
                "is cut, ending in '...'.")
        y = y1 - 1.5
        for line in p.title_lines:
            y -= TITLE_H * 1.6
            self._paper_text(line, x0 + PAD, y + TITLE_H * 0.3, TITLE_H,
                             "title_text", bold=True)
        rows_top = y0 + _TB_ROWS * _TB_ROW_H
        self._paper_line(x0, rows_top, x1, rows_top, "title")
        mid = (x0 + x1) / 2.0
        half = p.strip_w / 2.0 - 2.0 * 1.5
        full = p.strip_w - 2.0 * 1.5
        rows = [
            [("PROJECT: " + tb.project, full)],
            [("NO.: " + tb.project_number, half),
             ("DWG: " + tb.drawing_number, half)],
            [("DRAWN: " + tb.drawn_by, half),
             ("CHECKED: " + tb.checked_by, half)],
            [("DATE: " + tb.date, half),
             (f"SCALE 1:{self.n}  ({self.drawing.sheet.size})", half)],
        ]
        for i, row in enumerate(rows):
            top = rows_top - i * _TB_ROW_H
            base = top - _TB_ROW_H
            if i:
                self._paper_line(x0, top, x1, top, "title")
            if len(row) == 2:
                self._paper_line(mid, base, mid, top, "title")
            for j, (text, room) in enumerate(row):
                shown = fit(text, room, TEXT_H)
                if shown != text:
                    self.info.warnings.append(
                        f"Title block: '{text}' is too long for its box "
                        f"and is printed as '{shown}'.")
                self._paper_text(shown, (x0 if j == 0 else mid) + 1.5,
                                 base + _TB_ROW_H / 2.0, TEXT_H,
                                 "title_text", align="MIDDLE_LEFT")

    def _notes(self):
        p = self.plan
        if not p.note_lines:
            return
        x = p.width - MARGIN - p.strip_w + PAD
        y = p.height - MARGIN - PAD - TEXT_H
        self._paper_text("NOTES", x, y, TEXT_H, "notes", bold=True)
        y -= 2.0
        for k, lines in enumerate(p.note_lines, start=1):
            for i, line in enumerate(lines):
                y -= PITCH
                if i == 0:
                    self._paper_text(f"{k}.", x, y, TEXT_H, "notes")
                self._paper_text(line, x + _NOTE_INDENT, y, TEXT_H, "notes")
            y -= _NOTE_GAP
            self.counts["notes"] += 1

    def _legend(self):
        """The legend, under the notes: a sample of each thing drawn and
        what it is."""
        p = self.plan
        if not p.legend_rows:
            return
        x = p.width - MARGIN - p.strip_w + PAD
        y = p.height - MARGIN - PAD - p.notes_h - 2.0 - TEXT_H
        self._paper_text("LEGEND", x, y, TEXT_H, "legend", bold=True)
        y -= 3.0
        for entry, lines in zip(_plans.legend_entries(self.drawing),
                                p.legend_rows):
            tall = max(_plans.ROW_H, 2.0 + len(lines) * PITCH)
            mid = y - tall / 2.0
            left, right = x, x + _plans.SAMPLE_W
            if entry["kind"] == "symbol":
                kind = entry["set"]
                self._insert(kind, self.P((left + right) / 2.0, mid), {
                    "ID": "", "SET": kind.name}, "legend_symbol")
            else:
                on = self._on(entry["layer"], entry["status"])
                if entry["kind"] == "outline":
                    self.msp.add_lwpolyline(
                        [self.P(left + 1.0, mid - 1.4),
                         self.P(right - 1.0, mid - 1.4),
                         self.P(right - 1.0, mid + 1.4),
                         self.P(left + 1.0, mid + 1.4)], close=True,
                        dxfattribs=on)
                else:
                    self.msp.add_line(self.P(left, mid), self.P(right, mid),
                                      dxfattribs=on)
            base = mid + (len(lines) - 1) * PITCH / 2.0 - TEXT_H / 2.0
            for i, line in enumerate(lines):
                self._paper_text(line, right + 2.0, base - i * PITCH,
                                 TEXT_H, "legend")
            self.info.drawn.append({"kind": "legend", "text": entry["text"],
                                    "set": (entry["set"].name if entry[
                                        "kind"] == "symbol" else None),
                                    "handles": []})
            y -= tall

    def _table(self) -> float:
        """Draw the table; return its right edge on the sheet."""
        p = self.plan
        table = self.drawing.table
        x0 = MARGIN + PAD
        if table is None:
            return x0
        y0 = MARGIN + PAD
        rows = [table.headers] + table.rows
        top = y0 + len(rows) * ROW_H
        if table.title:
            self._paper_text(table.title, x0, top + 1.5, TEXT_H, "table",
                             bold=True)
        width = sum(p.table_cols)
        for i in range(len(rows) + 1):
            y = top - i * ROW_H
            self._paper_line(x0, y, x0 + width, y, "table")
        x = x0
        for w in p.table_cols + [0.0]:
            self._paper_line(x, y0, x, top, "table")
            x += w
        for i, row in enumerate(rows):
            x = x0
            y = top - (i + 0.5) * ROW_H
            for cell, w in zip(row, p.table_cols):
                self._paper_text(cell, x + CELL_PAD, y, TEXT_H, "table",
                                 bold=(i == 0), align="MIDDLE_LEFT")
                x += w
        self.counts["table_rows"] = len(table.rows)
        return x0 + width

    def _scale_bar(self, x: float):
        """The scale bar, its left end at ``x`` on the sheet."""
        n = self.k
        # the longest 1-2-5 length that prints 45 mm or less (50 on a plan)
        plan = self.drawing.view == "plan"
        length = 1.0
        for exp in range(0, 8):
            for mant in (1.0, 2.0, 5.0):
                if mant * 10 ** exp / n <= (50.0 if plan else 45.0):
                    length = mant * 10 ** exp
        mant = length / 10 ** math.floor(math.log10(length))
        parts = 5 if abs(mant - 5.0) < 1e-9 else 4
        y = MARGIN + PAD + 1.0
        h = 1.4
        lp = length / n
        step = lp / parts
        bar = self._paper_box(x, y, x + lp, y + h, "scale_bar")
        self._drew("scale_bar", bar, layer=self.layers.name("scale_bar"),
                   length=length)
        for i in range(0, parts, 2):
            a, b = self.P(x + i * step, y), self.P(x + (i + 1) * step, y + h)
            self._solid([(a[0], a[1]), (b[0], a[1]), (b[0], b[1]),
                         (a[0], b[1])], "scale_bar")
        metres = plan or length >= 1000.0
        unit = "m" if metres else "mm"

        def label(v):
            return f"{v / 1000.0:g}" if metres and not plan else f"{v:g}"

        ty = y + h + 1.2
        self._paper_text("0", x, ty, TEXT_H, "scale_bar", align="CENTER")
        if parts == 4:
            self._paper_text(label(length / 2.0), x + lp / 2.0, ty, TEXT_H,
                             "scale_bar", align="CENTER")
        self._paper_text(f"{label(length)} {unit}", x + lp, ty, TEXT_H,
                         "scale_bar", align="CENTER")
        self._paper_text(f"SCALE 1:{self.n}", x, ty + TEXT_H + 2.0, TEXT_H,
                         "scale_bar", bold=True)

    # -- a plan's own -------------------------------------------------------

    def _insert(self, kind, at, attributes: Dict[str, str], what: str,
                status: Optional[str] = None):
        """One symbol, as a block with its values as hidden attributes."""
        name = _plans.ensure_block(self.doc, kind.symbol, kind.filled)
        size = kind.size_mm * self.k
        on = self._on(kind.layer, kind.status)
        entity = self.msp.add_blockref(name, at, dxfattribs={
            **on, "xscale": size, "yscale": size, "zscale": size})
        for tag, value in attributes.items():
            attrib = entity.add_attrib(tag, value, at, dxfattribs={
                "height": TEXT_H * self.k, "style": TEXT_STYLE,
                "layer": on["layer"]})
            attrib.is_invisible = True
        self._drew(what, entity, layer=on["layer"], at=tuple(at),
                   attributes=dict(attributes), block=name, across=size)
        return entity

    def _grid(self):
        """Crosses at round eastings and northings, numbered along the
        drawing area's left and lower edges. Returns the crosses, mm on the
        sheet."""
        if not self.drawing.grid:
            return []
        ax0, ay0, ax1, ay1 = self.plan.area
        (e0, n0), (e1, n1) = self.P(ax0, ay0), self.P(ax1, ay1)
        step = _plans.grid_step(min(e1 - e0, n1 - n0))
        eastings = _plans.grid_values(e0, e1, step)
        northings = _plans.grid_values(n0, n1, step)
        arm = _plans.GRID_CROSS * self.k
        on = self._on("grid")
        crosses = []
        words = self._word_boxes()
        for e in eastings:
            for v in northings:
                x, y = self.on_sheet((e, v))
                g = _plans.GRID_CROSS
                if any(_plans._meets((x - g, y - g, x + g, y + g), box, 0.5)
                       for box in words):
                    continue                    # it would run through a text
                a = self.msp.add_line((e - arm, v), (e + arm, v),
                                      dxfattribs=dict(on))
                b = self.msp.add_line((e, v - arm), (e, v + arm),
                                      dxfattribs=dict(on))
                self._drew("grid", a, b, layer=on["layer"], at=(e, v))
                crosses.append((x - g, y - g, x + g, y + g))
        for e in eastings:
            x, _y = self.on_sheet((e, n0))
            text = _plans.grid_label("E", e, step)
            half = text_width(text, TEXT_H) / 2.0
            if x - half < ax0 or x + half > ax1:
                continue
            self._paper_line(x, ay0 - 1.2, x, ay0, "grid")
            self._paper_text(text, x, ay0 - _plans.GRID_LABEL + 0.6, TEXT_H,
                             "grid_text", align="CENTER")
        for v in northings:
            _x, y = self.on_sheet((e0, v))
            text = _plans.grid_label("N", v, step)
            half = text_width(text, TEXT_H) / 2.0
            if y - half < ay0 or y + half > ay1:
                continue
            self._paper_line(ax0 - 1.2, y, ax0, y, "grid")
            self._paper_text(text, ax0 - 1.9, y, TEXT_H, "grid_text",
                             align="CENTER", rotation=90.0)
        self.info.grid_step = step
        return crosses

    def _word_boxes(self):
        """The dimensions' numbers and the callouts' texts, mm on the
        sheet."""
        boxes = [(*self.on_sheet(r["text_box"][:2]),
                  *self.on_sheet(r["text_box"][2:]))
                 for r in self.info.drawn if r.get("text_box")]
        for callout in self.drawing.callouts:
            g = _callout_geometry(callout, self.k)
            lo, hi = self.on_sheet(g.box[:2]), self.on_sheet(g.box[2:])
            far = self.on_sheet(g.vertices[-1])[0]
            boxes.append((far, lo[1], hi[0], hi[1]) if g.side > 0
                         else (lo[0], lo[1], far, hi[1]))
        return boxes

    def _symbols(self, crosses):
        """The symbols, and each one's label where there is room."""
        drawing = self.drawing
        if not drawing.symbols:
            return
        items = []
        for symbol in drawing.symbols:
            kind = drawing.symbol_set(symbol.set)
            self._insert(kind, symbol.at, {"ID": symbol.label,
                                           "SET": symbol.set, **symbol.data},
                         "symbol")
            items.append({"at": self.on_sheet(symbol.at),
                          "r": kind.size_mm / 2.0,
                          "lines": [t for t in (symbol.label, symbol.note)
                                    if t]})
        boxes, segments = list(crosses) + self._word_boxes(), []
        for rec in self.info.drawn:
            pts = rec.get("points") if rec["kind"] in (
                "outline", "line", "callout") else None
            if pts:
                pts = [self.on_sheet(p) for p in pts]
                if rec["kind"] == "outline":
                    pts.append(pts[0])
                segments += [(*a, *b) for a, b in zip(pts, pts[1:])]
        for dim in drawing.dimensions:
            g = _dim_geometry(dim, self.k, drawing.unit)
            segments.append((*self.on_sheet(g.a), *self.on_sheet(g.b)))
        for symbol, item, place in zip(
                drawing.symbols, items,
                _plans.place_labels(items, boxes, segments, self.plan.area)):
            if not place:
                continue
            kind = drawing.symbol_set(symbol.set)
            key = LABEL_KEY.get(kind.layer, "symbol_text")
            layer = self.layers.name(key)
            if layer not in self.info.label_layers:
                self.info.label_layers.append(layer)
            x0, _y0, _x1, y1 = place["box"]
            for i, line in enumerate(item["lines"]):
                self._paper_text(line, x0, y1 - TEXT_H
                                 - i * _plans.LINE_PITCH, TEXT_H, key)
            if place["leader"]:
                self._paper_line(*place["leader"], "label_leader")
        self.counts["symbols"] = len(drawing.symbols)

    def _north(self, x: float):
        """The north arrow, its left side at ``x`` on the sheet. North is up:
        the drawing is in the site's own eastings and northings."""
        y = MARGIN + PAD + 0.5
        h, half = _plans.NORTH_H - TITLE_H - 1.5, 2.4
        tip, foot = (x + half, y + h), (x + half, y + h * 0.28)
        for side in (-1.0, 1.0):
            path = [self.P(*tip), self.P(x + half + side * half, y),
                    self.P(*foot)]
            if side < 0:
                self._solid(path, "north")
            self.msp.add_lwpolyline(path, close=True,
                                    dxfattribs=self._on("north"))
        self._paper_text("N", x + half, y + h + 1.2, TITLE_H, "north",
                         bold=True, align="CENTER")

    def build(self):
        self._outlines()
        self._lines()
        self._bars()
        self._dimensions()
        self._callouts()
        crosses = self._grid()
        self._symbols(crosses)
        self._border_and_stamp()
        self._title_block()
        self._notes()
        self._legend()
        right = self._table()
        bar = right + (10.0 if self.drawing.table else 2.0)
        self._scale_bar(bar)
        if self.drawing.view == "plan":
            self._north(bar + 63.0)
        for name, colour, weight, linetype in self.layers.specs.values():
            self.doc.layers.add(name, color=colour, lineweight=weight,
                                linetype=linetype)
        self.info.layer_names = sorted(self.layers.specs)
        self.info.counts = dict(self.counts)
        self.info.layers = sorted(
            {e.dxf.layer for e in self.msp if e.dxf.hasattr("layer")})
        self.info.n_entities = len(self.msp)
        return self.doc, self.info


def build_dxf(drawing: Drawing, style: Optional[SheetStyle] = None):
    """``drawing`` as a new ezdxf document, stamped as ``style`` says.

    Returns ``(doc, info)``: the document (model space, millimetres, the
    sheet drawn round the object at N times its printed size) and a
    :class:`SheetInfo`. Raises :class:`~planlens.draw.description.DrawingError`
    when the drawing does not fit its sheet."""
    drawing.validate()
    return _Builder(drawing, style).build()
