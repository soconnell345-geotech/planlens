"""
What only a plan has: symbols as blocks, their labels, the legend, the
north arrow and the coordinate grid (PL-53, phase 2).

The label places are found by the code, not given: each label is tried
beside its symbol, then further out with a thin leader, and takes the first
place clear of the other symbols and texts, crossing as few lines as it
can. Nothing here knows what a boring is: a set of symbols has the name and
the mark its description gives it.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from planlens.draw.description import Drawing, SymbolSet
from planlens.draw.layers import LEGEND_WORDS
from planlens.draw.lettering import text_width, wrap

Box = Tuple[float, float, float, float]
Seg = Tuple[float, float, float, float]

TEXT_H = 2.5
LINE_PITCH = 3.4            # a label's two lines
SAMPLE_W = 12.0             # the legend's column of samples
ROW_H = 5.5                 # a legend row
GRID_LABEL = 5.0            # room for the grid's numbers, left and below
GRID_CROSS = 1.5            # half a grid cross
NORTH_H = 12.0
TEXT_GAP = 1.6              # the least space beside a label

#: How far from its symbol a label is tried, mm on the sheet; from the
#: second on it has a leader.
RINGS = (0.8, 5.0, 9.0, 14.0, 20.0, 28.0, 38.0, 50.0)
DIRECTIONS = ("E", "W", "NE", "SE", "NW", "SW", "N", "S")
#: How many times the labels that found no clear place are placed again,
#: and how many times round all the labels are moved after each.
PASSES = 6
SWEEPS = 4
#: More than this without a clear place is a sheet at too small a scale:
#: placing them again would take long and help little.
MOST_STUCK = 40


# ---------------------------------------------------------------------------
# symbols
# ---------------------------------------------------------------------------

def block_name(symbol: str, filled: bool) -> str:
    return "SYM-" + symbol.upper() + ("-FILLED" if filled else "")


def ensure_block(doc, symbol: str, filled: bool) -> str:
    """The block of one symbol, 1 unit across, on layer 0 (so it takes the
    layer it is placed on). The shapes are the plan markups' own."""
    name = block_name(symbol, filled)
    if name in doc.blocks:
        return name
    from planlens.document.plan_marks import _glyph_vertices
    block = doc.blocks.new(name)
    for tag in ("ID", "SET"):
        block.add_attdef(tag, (0, 0), dxfattribs={
            "height": 0.5, "flags": 1, "prompt": tag})
    r = 0.5

    def solid(path) -> None:
        hatch = block.add_hatch(dxfattribs={"layer": "0", "color": 256})
        hatch.paths.add_polyline_path(path, is_closed=True)

    layer0 = {"layer": "0"}
    if symbol in ("circle", "circle-cross", "half-filled-circle"):
        block.add_circle((0, 0), r, dxfattribs=layer0)
        if symbol == "half-filled-circle":
            # the left half
            solid([(0.0, r, 1.0), (0.0, -r, 0.0)])
        elif filled and symbol == "circle":
            solid([(-r, 0.0, 1.0), (r, 0.0, 1.0)])
        elif symbol == "circle-cross":
            if filled:              # two opposite quarters
                q = math.tan(math.pi / 8.0)
                solid([(0.0, 0.0, 0.0), (r, 0.0, q), (0.0, r, 0.0)])
                solid([(0.0, 0.0, 0.0), (-r, 0.0, q), (0.0, -r, 0.0)])
            block.add_line((-r, 0), (r, 0), dxfattribs=layer0)
            block.add_line((0, -r), (0, r), dxfattribs=layer0)
        return name
    if symbol == "square":
        k = r * 0.9
        pts = [(-k, -k), (k, -k), (k, k), (-k, k)]
    else:                           # its points are y down; a sheet is y up
        pts = [(x, -y) for x, y in _glyph_vertices(symbol, (0.0, 0.0), r)]
    if filled:
        solid(pts)
    block.add_lwpolyline(pts, close=True, dxfattribs=layer0)
    return name


# ---------------------------------------------------------------------------
# labels
# ---------------------------------------------------------------------------

def label_size(lines: Sequence[str]) -> Tuple[float, float]:
    return (max(text_width(t, TEXT_H) for t in lines),
            TEXT_H + (len(lines) - 1) * LINE_PITCH)


def _meets(a: Box, b: Box, gap: float = 0.0) -> bool:
    return (a[0] < b[2] + gap and b[0] < a[2] + gap
            and a[1] < b[3] + gap and b[1] < a[3] + gap)


def _hits(box: Box, seg: Seg) -> bool:
    """Whether a straight piece runs through ``box``."""
    x0, y0, x1, y1 = seg
    t0, t1 = 0.0, 1.0
    for s, d, lo, hi in ((x0, x1 - x0, box[0], box[2]),
                         (y0, y1 - y0, box[1], box[3])):
        if abs(d) < 1e-12:
            if s < lo or s > hi:
                return False
            continue
        a, b = (lo - s) / d, (hi - s) / d
        t0, t1 = max(t0, min(a, b)), min(t1, max(a, b))
    return t0 <= t1


def _cross(a: Seg, b: Seg) -> bool:
    """Whether two straight pieces cross."""
    def side(s: Seg, x: float, y: float) -> float:
        return (s[2] - s[0]) * (y - s[1]) - (s[3] - s[1]) * (x - s[0])
    return (side(a, b[0], b[1]) * side(a, b[2], b[3]) < 0
            and side(b, a[0], a[1]) * side(b, a[2], a[3]) < 0)


def _candidate(c: Tuple[float, float], reach: float, w: float, h: float,
               direction: str) -> Box:
    x, y = c
    d = reach * (0.7071 if len(direction) == 2 else 1.0)
    if "E" in direction:
        x0 = x + d
    elif "W" in direction:
        x0 = x - d - w
    else:
        x0 = x - w / 2.0
    if "N" in direction:
        y0 = y + d
    elif "S" in direction:
        y0 = y - d - h
    else:
        y0 = y - h / 2.0
    return x0, y0, x0 + w, y0 + h


def leader_ends(c: Tuple[float, float], r: float, box: Box) -> Seg:
    """A leader from a symbol's edge to the nearest point of its label."""
    px = min(max(c[0], box[0]), box[2])
    py = min(max(c[1], box[1]), box[3])
    d = math.hypot(px - c[0], py - c[1]) or 1.0
    return (c[0] + (px - c[0]) * r / d, c[1] + (py - c[1]) * r / d,
            px - (px - c[0]) * 0.5 / d, py - (py - c[1]) * 0.5 / d)


def place_labels(items: Sequence[Dict[str, Any]], boxes: Sequence[Box],
                 segments: Sequence[Seg], area: Box) -> List[Dict[str, Any]]:
    """A place for each label, all in mm on the sheet.

    ``items``: ``{"at": (x, y), "r": radius, "lines": [...]}``; ``boxes``:
    what no label may cover; ``segments``: lines a label had better not
    cross. Returns, for each, ``{"box", "leader": Seg or None, "clear":
    bool}``; ``None`` for a symbol with no label. Symbols in a crowd are
    placed first, since they have the fewest places."""
    marks = [(it["at"][0] - it["r"], it["at"][1] - it["r"],
              it["at"][0] + it["r"], it["at"][1] + it["r"]) for it in items]

    def crowd(i: int) -> int:
        x, y = items[i]["at"]
        return sum(1 for j, it in enumerate(items) if j != i
                   and abs(it["at"][0] - x) < 25 and abs(it["at"][1] - y) < 12)

    out: List[Optional[Dict[str, Any]]] = [None] * len(items)
    order = sorted((i for i, it in enumerate(items) if it["lines"]),
                   key=lambda i: (-crowd(i), i))

    def clashes(i: int, box: Box, leader: Optional[Seg], taken, leaders
                ) -> float:
        """What a place costs: most for a text or a symbol covered, then
        leaders that cross, then a line of the drawing behind the text."""
        # a text beside a text needs a word's space between them
        wide = (box[0] - TEXT_GAP, box[1], box[2] + TEXT_GAP, box[3])
        hard = sum(_meets(wide, b, 0.4) for b in taken)
        hard += sum(_meets(box, m, 0.3) for j, m in enumerate(marks)
                    if j != i)
        hard += sum(_hits(box, s) for s in leaders)
        tangled = 0
        if leader:
            hard += sum(_hits(b, leader) for b in taken)
            hard += sum(_hits(m, leader) for j, m in enumerate(marks)
                        if j != i)
            tangled = sum(_cross(leader, s) for s in leaders)
        near = (box[0] - 0.3, box[1] - 0.3, box[2] + 0.3, box[3] + 0.3)
        soft = sum(_hits(near, s) for s in segments)
        return hard * 1000 + tangled * 60 + soft * 12

    def best_place(i: int) -> Dict[str, Any]:
        it = items[i]
        w, h = label_size(it["lines"])
        placed = [p for j, p in enumerate(out) if p and j != i]
        taken = list(boxes) + [p["box"] for p in placed]
        leaders = [p["leader"] for p in placed if p["leader"]]
        best = None
        for ring, away in enumerate(RINGS):
            for turn, direction in enumerate(DIRECTIONS):
                box = _candidate(it["at"], it["r"] + away, w, h, direction)
                if (box[0] < area[0] or box[1] < area[1]
                        or box[2] > area[2] or box[3] > area[3]):
                    continue
                leader = (leader_ends(it["at"], it["r"], box) if ring
                          else None)
                base = ring * 5 + turn * 0.5
                cost = base + clashes(i, box, leader, taken, leaders)
                if best is None or cost < best[0]:
                    best = (cost, box, leader, base)
            if best and best[0] < 5 * (ring + 1):   # no further ring is better
                break
        if best is None:                        # no room on the sheet
            best = (0.0, _candidate(it["at"], it["r"] + RINGS[0], w, h, "E"),
                    None, 0.0)
        return {"box": best[1], "leader": best[2], "base": best[3],
                "cost": best[0]}

    def _cost_of(i: int) -> float:
        """What label ``i``'s place costs with the others as they stand."""
        placed = [p for j, p in enumerate(out) if p and j != i]
        return out[i]["base"] + clashes(
            i, out[i]["box"], out[i]["leader"],
            list(boxes) + [p["box"] for p in placed],
            [p["leader"] for p in placed if p["leader"]])

    for i in order:
        out[i] = best_place(i)

    def stuck() -> List[int]:
        return [i for i in order
                if not best_place_is_clear(i, out, boxes, marks)]

    def settle() -> None:
        """Each label in turn takes its best place with the others where
        they stand, until none moves."""
        for _sweep in range(SWEEPS):
            moved = False
            for i in order:
                new = best_place(i)
                if new["cost"] < _cost_of(i) - 1e-6:
                    out[i], moved = new, True
            if not moved:
                return

    left = stuck()
    if left and len(left) <= MOST_STUCK:
        settle()
        best, fewest = list(out), len(stuck())
        for _pass in range(PASSES):
            left = stuck()
            if not left:
                break
            for i in left:              # out of its neighbours' way, first
                near = _beside(i, out)
                for j in near:
                    out[j] = None
                out[i] = best_place(i)
                for j in near:
                    out[j] = best_place(j)
            settle()
            if len(stuck()) < fewest:
                best, fewest = list(out), len(stuck())
        out = best
    for i in order:
        out[i] = {"box": out[i]["box"], "leader": out[i]["leader"],
                  "clear": best_place_is_clear(i, out, boxes, marks)}
    return out


def best_place_is_clear(i: int, places, boxes: Sequence[Box],
                        marks: Sequence[Box]) -> bool:
    """Whether label ``i`` and its leader touch no other label, leader,
    text or symbol where everything now stands."""
    mine = places[i]
    others = [p for j, p in enumerate(places) if p and j != i]
    solid = list(boxes) + [p["box"] for p in others]
    solid += [m for j, m in enumerate(marks) if j != i]
    if any(_meets(mine["box"], b) for b in solid):
        return False
    if any(p["leader"] and _hits(mine["box"], p["leader"]) for p in others):
        return False
    return not (mine["leader"]
                and any(_hits(b, mine["leader"]) for b in solid))


def _beside(i: int, places) -> List[int]:
    """The labels that touch label ``i`` or its leader."""
    mine = places[i]
    return [j for j, p in enumerate(places) if p and j != i and (
        _meets(mine["box"], p["box"])
        or (mine["leader"] and _hits(p["box"], mine["leader"]))
        or (p["leader"] and _hits(mine["box"], p["leader"])))]


# ---------------------------------------------------------------------------
# the legend, the notes and the grid
# ---------------------------------------------------------------------------

def legend_entries(drawing: Drawing) -> List[Dict[str, Any]]:
    """The legend: every symbol set with a symbol on the plan, then every
    kind of outline and line drawn, once each, in the order given."""
    used = {s.set for s in drawing.symbols}
    out: List[Dict[str, Any]] = [
        {"kind": "symbol", "set": s, "text": _with_status(s.name, s)}
        for s in drawing.symbol_sets if s.name in used]
    seen = set()
    for kind, group in (("outline", drawing.outlines),
                        ("line", drawing.lines)):
        for item in group:
            key = (item.layer, item.status)
            if item.layer in LEGEND_WORDS and key not in seen:
                seen.add(key)
                out.append({"kind": kind, "layer": item.layer,
                            "status": item.status,
                            "text": _with_status(LEGEND_WORDS[item.layer],
                                                 item)})
    return out


def _with_status(text: str, item) -> str:
    status = item.status
    if not status or (isinstance(item, SymbolSet)
                      and status in text.lower()):
        return text
    return f"{text}, {status}"


def legend_rows(drawing: Drawing, inner_w: float) -> List[List[str]]:
    """Each legend entry's text, wrapped beside its sample."""
    return [wrap(e["text"], inner_w - SAMPLE_W - 2.0, TEXT_H)
            for e in legend_entries(drawing)]


def legend_height(rows: Sequence[Sequence[str]], pitch: float) -> float:
    if not rows:
        return 0.0
    return pitch + 3.0 + sum(max(ROW_H, 2.0 + len(r) * pitch) for r in rows)


def plan_notes(drawing: Drawing) -> List[str]:
    """The note every plan carries: what its coordinates are."""
    if drawing.view != "plan":
        return []
    if drawing.coordinate_system:
        return [f"Coordinates in metres: {drawing.coordinate_system}."]
    return ["Coordinates in metres. The coordinate system was not given."]


def grid_step(span: float) -> float:
    """A round interval (1, 2 or 5 times a power of ten) that puts two to
    five grid lines across ``span`` metres, the drawing area's shorter side."""
    raw = max(span, 1e-6) / 5.0
    base = 10.0 ** math.floor(math.log10(raw))
    return next(m * base for m in (1.0, 2.0, 5.0, 10.0) if m * base >= raw)


def grid_values(lo: float, hi: float, step: float) -> List[float]:
    first = math.ceil(lo / step - 1e-9)
    return [k * step for k in range(first, int(math.floor(hi / step + 1e-9))
                                    + 1)]


def grid_label(letter: str, value: float, step: float) -> str:
    decimals = max(0, -int(math.floor(math.log10(step) + 1e-9)))
    return f"{letter} {value:,.{decimals}f}"
