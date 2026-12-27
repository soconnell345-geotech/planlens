"""planlens.draw -- a drawing sheet from a typed description.

A description is data (outlines, lines, bars, dimensions, callouts, notes, a
table, a title block); fixed code draws it as one DXF and renders that same
file as a one-page PDF and a PNG. No code from a description ever runs::

    from planlens.draw import SheetStyle, draw_sheet

    result = draw_sheet(
        {"outlines": [{"points": [[0, 0], [2000, 0], [2000, 400], [0, 400]],
                       "layer": "concrete", "hatch": "concrete"}],
         "dimensions": [{"p1": [0, 0], "p2": [2000, 0], "offset_mm": -8}],
         "title_block": {"title": "Footing section"}},
        "footing", SheetStyle(stamp="DRAFT - NOT FOR CONSTRUCTION"))
    result.dxf_path, result.checks

Coordinates are millimetres at true size in a section, and the site's own
metres on a plan (``"view": "plan"``: symbols at their coordinates with
labels placed for them, a legend, a north arrow, a coordinate grid). The code
chooses the scale (metric 1:N), and sets the layers (the US National CAD Standard's names), the text
heights, the border and the stamp. Every sheet is read back and checked
before it is written (:mod:`planlens.draw.checks`), and never over a file
already there. See ``DESIGN.md``.

No reading code of planlens imports this package.
"""

from __future__ import annotations

from typing import Any, Mapping, Optional, Union

from planlens.draw.description import (
    HATCHES, LINE_LAYERS, OUTLINE_LAYERS, PLAN_LINE_LAYERS,
    PLAN_OUTLINE_LAYERS, PLAN_SCALES, PLAN_SCHEMA, SCALES, SCHEMA, SHEETS,
    SYMBOL_LAYERS, SYMBOLS, Bar, Callout, Dimension, Drawing, DrawingError,
    Line, Outline, Sheet, Symbol, SymbolSet, Table, TitleBlock,
)
from planlens.draw.layers import LAYERS, PLAN_LAYERS
from planlens.draw.render import (
    SheetResult, render_sheet, write_sheet,
)
from planlens.draw.sheet import SheetInfo, build_dxf
from planlens.draw.style import DEFAULT_STAMP, SheetStyle


def draw_sheet(description: Any, path: str,
               style: Union[SheetStyle, Mapping, bool, None] = None
               ) -> SheetResult:
    """Draw ``description`` (a dict) as ``<path>.dxf``, ``.pdf`` and
    ``.png``, with the host's ``style`` (a :class:`SheetStyle`, a mapping of
    its fields, or ``None`` for the defaults). Raises :class:`DrawingError`
    in plain words for a description or a drawing the engine refuses."""
    chosen = SheetStyle.from_option(style)
    return write_sheet(Drawing.from_dict(chosen.applied(description)), path,
                       chosen)


__all__ = [
    "SCHEMA", "PLAN_SCHEMA", "SHEETS", "SCALES", "PLAN_SCALES", "HATCHES",
    "OUTLINE_LAYERS", "LINE_LAYERS", "PLAN_OUTLINE_LAYERS",
    "PLAN_LINE_LAYERS", "SYMBOLS", "SYMBOL_LAYERS", "Symbol", "SymbolSet",
    "LAYERS", "PLAN_LAYERS", "DEFAULT_STAMP", "Drawing", "DrawingError", "Outline", "Line",
    "Bar", "Dimension", "Callout", "Table", "TitleBlock", "Sheet",
    "SheetInfo", "SheetResult", "SheetStyle", "build_dxf", "render_sheet",
    "write_sheet", "draw_sheet",
]
