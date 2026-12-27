"""The description's JSON schema, as a model is shown it: built from the
description's own keys, words and limits, so it cannot drift from them.
What a description is checked against is :meth:`Drawing.from_dict`."""

from __future__ import annotations

from typing import Any, Dict

from planlens.draw.description import (
    BAR_KINDS, DIMENSION_DIRECTIONS, HATCHES, LINE_LAYERS, MAX_NOTES,
    MAX_SUFFIX, MAX_TABLE_COLS, MAX_TABLE_ROWS, OUTLINE_LAYERS, SCALES,
    SECOND_UNITS, SHEETS, TitleBlock,
)


def _object(properties: Dict[str, Any], required=(), **more) -> Dict[str, Any]:
    out = {"type": "object", "properties": properties,
           "additionalProperties": False, **more}
    if required:
        out["required"] = list(required)
    return out


def _array(items: Dict[str, Any], description: str = "") -> Dict[str, Any]:
    out: Dict[str, Any] = {"type": "array", "items": items}
    if description:
        out["description"] = description
    return out


def description_schema() -> Dict[str, Any]:
    """The schema of ``drawing``."""
    point = {"type": "array", "items": {"type": "number"},
             "minItems": 2, "maxItems": 2}
    points = _array(point)
    number = {"type": "number"}
    text = {"type": "string"}
    return _object({
        "outlines": _array(_object({
            "points": points,
            "layer": {"type": "string", "enum": list(OUTLINE_LAYERS)},
            "hatch": {"type": "string", "enum": list(HATCHES)},
        }, ["points"]), "closed shapes, each given once round"),
        "lines": _array(_object({
            "points": points,
            "layer": {"type": "string", "enum": list(LINE_LAYERS)},
        }, ["points"]),
            "open lines; ground is a ground surface, hidden is dashed, "
            "centre is chain-dotted"),
        "bars": _array(_object({
            "points": points, "diameter_mm": number,
            "kind": {"type": "string", "enum": list(BAR_KINDS)},
            "bend_radius_mm": number,
        }, ["points", "diameter_mm"]),
            "reinforcing bars: path is a bar along its centreline, dots "
            "are bars seen end-on, one point each"),
        "dimensions": _array(_object({
            "p1": point, "p2": point,
            "offset_mm": dict(number, description=(
                "where the dimension line sits, mm ON THE SHEET (default "
                "8): horizontal, above the points if positive, below if "
                "negative; vertical, right if positive, left if negative")),
            "direction": {"type": "string",
                          "enum": list(DIMENSION_DIRECTIONS)},
            "suffix": dict(text, maxLength=MAX_SUFFIX),
            "second_unit": {"type": "string", "enum": list(SECOND_UNITS)},
        }, ["p1", "p2"]),
            "the number printed is measured from the points; it cannot be "
            "typed"),
        "callouts": _array(_object({
            "at": point, "text_at": point, "text": text,
            "mark": dict(text, maxLength=3),
            "width_mm": dict(number, description="wrap width on the sheet"),
        }, ["at", "text_at", "text"]),
            "a leader whose arrow touches at and whose text starts at "
            "text_at"),
        "notes": _array(text, f"at most {MAX_NOTES}, numbered by the code"),
        "table": _object({
            "title": text, "headers": _array(text),
            "rows": _array(_array({"type": ["string", "number", "null"]})),
        }, ["headers", "rows"],
            description=f"at most {MAX_TABLE_ROWS} rows and "
                        f"{MAX_TABLE_COLS} columns"),
        "title_block": _object({k: text for k in TitleBlock.KEYS}),
        "sheet": _object({
            "size": {"type": "string", "enum": list(SHEETS)},
            "scale": {"type": "integer", "enum": list(SCALES),
                      "description": "N of 1:N; leave it out and the code "
                                     "takes the largest that fits"},
        }),
    }, description="all coordinates in millimetres at true size, x to the "
                   "right and y up")


__all__ = ["description_schema"]
