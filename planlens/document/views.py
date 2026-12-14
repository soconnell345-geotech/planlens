"""The views of a drawing sheet, so a written scale can be tied to its view.

A detail or section sheet draws several views, each at its own scale, and
writes each scale in the view's title, under the view or over it. A distance
measured in one view must be converted with that view's scale, not with the
first scale the sheet writes (BACKLOG PL-47 (1): a made-up detail at
1/2" = 1'-0" measured 4.0 ft where 2.0 ft was drawn).

How the views are found: the sheet is rendered coarsely (:data:`VIEW_DPI`);
the long straight lines of the border and the title block are taken out
(:data:`LONG_LINE_FRACTION`); the ink left is grown over small gaps
(:data:`VIEW_GAP_PT`) and labelled. Each block at least :data:`VIEW_MIN_PT`
on both sides is a view; a smaller one is a title, a note or a mark. A scale
note's view is the smallest view block it sits in, else the nearest view
block within :data:`NOTE_REACH_PT` of it. Two notes that write different
scales and land on one block are both left without a view: the text cannot
say which is which, so the caller keeps its old choice and says so.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

BBox = Tuple[float, float, float, float]

#: The resolution the sheet is rendered at to find its views (1 px = 3 pt).
VIEW_DPI = 24.0
#: Ink closer than this is one block (a view's dimensions and its notes).
VIEW_GAP_PT = 12.0
#: A block narrower or lower than this is a title, a note or a mark.
VIEW_MIN_PT = 54.0
#: A straight run of ink longer than this share of the sheet's width (or
#: height) is the border's or the title block's, and is taken out.
LONG_LINE_FRACTION = 0.75
#: A view's title is at most this far from the view (1.5 in).
NOTE_REACH_PT = 108.0
#: A block covering more than this share of the sheet is not one view.
MAX_VIEW_SHARE = 0.9


def _drop_long_runs(mask, min_len: int):
    """``mask`` with every run along its rows of ``min_len`` or more cleared."""
    from planlens.document.raster import _np
    np = _np()
    h, w = mask.shape
    padded = np.zeros((h, w + 2), dtype=np.int8)
    padded[:, 1:-1] = mask
    d = np.diff(padded, axis=1)
    sr, sc = np.nonzero(d == 1)
    _er, ec = np.nonzero(d == -1)
    out = mask.copy()
    for r, a, b in zip(sr.tolist(), sc.tolist(), ec.tolist()):
        if b - a >= min_len:
            out[r, a:b] = False
    return out


def _grow(mask, r: int):
    """``mask`` grown by ``r`` pixels each way (a square structuring box)."""
    out = mask.copy()
    for k in range(1, r + 1):
        out[:, k:] |= mask[:, :-k]
        out[:, :-k] |= mask[:, k:]
    rows = out.copy()
    for k in range(1, r + 1):
        out[k:, :] |= rows[:-k, :]
        out[:-k, :] |= rows[k:, :]
    return out


def ink_blocks(page) -> List[BBox]:
    """The blocks of ink on ``page`` (displayed frame, points), border and
    title-block lines taken out, gaps under :data:`VIEW_GAP_PT` closed."""
    from planlens.document.raster import _component_slices, render
    ras = render(page, dpi=VIEW_DPI)
    ink = ras.grey < 250
    h, w = ink.shape
    ink = _drop_long_runs(ink, max(2, int(LONG_LINE_FRACTION * w)))
    ink = _drop_long_runs(ink.T, max(2, int(LONG_LINE_FRACTION * h))).T
    r = max(1, int(round(VIEW_GAP_PT / 2.0 * ras.z)))
    grown = _grow(ink, r)
    g = r / ras.z
    out: List[BBox] = []
    for (a, b, c, d, _n, _sr, _sc) in _component_slices(grown):
        x0, y0, x1, y1 = ras.box_to_page(b, a, d, c)
        out.append((x0 + g, y0 + g, x1 - g, y1 - g))
    return out


def _gap(a: BBox, b: BBox) -> float:
    dx = max(0.0, max(a[0], b[0]) - min(a[2], b[2]))
    dy = max(0.0, max(a[1], b[1]) - min(a[3], b[3]))
    return (dx * dx + dy * dy) ** 0.5


def _area(b: BBox) -> float:
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def contains(box: Sequence[float], x: float, y: float,
             slack: float = 0.0) -> bool:
    return (box[0] - slack <= x <= box[2] + slack
            and box[1] - slack <= y <= box[3] + slack)


def note_views(page, notes: Dict[str, BBox],
               groups: Optional[Dict[str, float]] = None
               ) -> Dict[str, BBox]:
    """``{note id: its view's box}`` for the scale notes ``notes`` (each a
    text box, displayed frame). ``groups`` gives each note's scale (any
    number that is equal for equal scales): two notes of different scales
    that land on one view are both dropped. A note with no view is left
    out."""
    blocks = ink_blocks(page)
    pw, ph = float(page.rect.width), float(page.rect.height)
    views = [b for b in blocks
             if b[2] - b[0] >= VIEW_MIN_PT and b[3] - b[1] >= VIEW_MIN_PT
             and _area(b) <= MAX_VIEW_SHARE * pw * ph]
    found: Dict[str, BBox] = {}
    for key, nb in notes.items():
        cx, cy = (nb[0] + nb[2]) / 2.0, (nb[1] + nb[3]) / 2.0
        inside = [v for v in views if contains(v, cx, cy)]
        if inside:
            found[key] = min(inside, key=_area)
            continue
        near = sorted(views, key=lambda v: _gap(v, nb))
        if near and _gap(near[0], nb) <= NOTE_REACH_PT:
            found[key] = near[0]
    if groups:
        by_view: Dict[BBox, set] = {}
        for key, v in found.items():
            by_view.setdefault(v, set()).add(groups.get(key))
        found = {k: v for k, v in found.items() if len(by_view[v]) == 1}
    return found


def view_of(views: Dict[str, Sequence[float]],
            points: Sequence[Tuple[float, float]], slack: float = 4.0
            ) -> Optional[str]:
    """The key of the smallest view in ``views`` that holds every point of
    ``points``, or None."""
    hits = [(_area(tuple(b)), k) for k, b in views.items()
            if all(contains(b, x, y, slack) for x, y in points)]
    if not hits:
        return None
    return min(hits)[1]
