"""The description's JSON schema, as a model is shown it: built from the
description's own keys, words and limits, so it cannot drift from them.
What a description is checked against is :meth:`Drawing.from_dict`."""

from __future__ import annotations

from typing import Any, Dict

from planlens.draw.description import (
    BAR_KINDS, DIMENSION_DIRECTIONS, HATCHES, LINE_LAYERS, MAX_DATA,
    MAX_LABEL, MAX_NOTES, MAX_SUFFIX, MAX_TABLE_COLS, MAX_TABLE_ROWS,
    OUTLINE_LAYERS, PLAN_LINE_LAYERS, PLAN_OUTLINE_LAYERS, PLAN_SCALES,
    SCALES, SECOND_UNITS, SHEETS, STATUSES, SYMBOL_LAYERS, SYMBOLS, VIEWS,
    TitleBlock,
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


def _either(section, plan) -> list:
    """The words a section and a plan take, each once: which view takes
    which is said beside them and checked by the description."""
    return list(section) + [w for w in plan if w not in section]


def _words(section, plan) -> str:
    return (f"section: {', '.join(section)}; plan: {', '.join(plan)}")


def description_schema() -> Dict[str, Any]:
    """The schema of ``drawing``."""
    status = {"type": "string", "enum": list(STATUSES),
              "description": "plan only"}
    point = {"type": "array", "items": {"type": "number"},
             "minItems": 2, "maxItems": 2}
    points = _array(point)
    number = {"type": "number"}
    text = {"type": "string"}
    return _object({
        "view": {"type": "string", "enum": list(VIEWS), "description": (
            "section (default): a section or detail, coordinates in "
            "millimetres at true size; plan: a site or layout plan, "
            "coordinates in the site's own metres [easting, northing], "
            "north up")},
        "outlines": _array(_object({
            "points": points,
            "layer": {"type": "string",
                      "enum": _either(OUTLINE_LAYERS, PLAN_OUTLINE_LAYERS),
                      "description": _words(OUTLINE_LAYERS,
                                            PLAN_OUTLINE_LAYERS)},
            "hatch": {"type": "string", "enum": list(HATCHES)},
            "status": status,
        }, ["points"]), "closed shapes, each given once round"),
        "lines": _array(_object({
            "points": points,
            "layer": {"type": "string",
                      "enum": _either(LINE_LAYERS, PLAN_LINE_LAYERS),
                      "description": _words(LINE_LAYERS, PLAN_LINE_LAYERS)},
            "status": status,
        }, ["points"]),
            "open lines; ground is a ground surface, hidden is dashed, "
            "centre is chain-dotted"),
        "bars": _array(_object({
            "points": points, "diameter_mm": number,
            "kind": {"type": "string", "enum": list(BAR_KINDS)},
            "bend_radius_mm": number,
        }, ["points", "diameter_mm"]),
            "reinforcing bars, in a section only: path is a bar along its centreline, dots "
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
        "symbol_sets": _array(_object({
            "name": dict(text, description="what the legend calls it"),
            "symbol": {"type": "string", "enum": list(SYMBOLS)},
            "layer": {"type": "string", "enum": list(SYMBOL_LAYERS)},
            "filled": {"type": "boolean"},
            "size_mm": dict(number, description="on the sheet, default 3.5"),
            "status": {"type": "string", "enum": list(STATUSES)},
        }, ["name"]),
            "a plan's kinds of symbol; the legend is made from the ones "
            "used"),
        "symbols": _array(_object({
            "set": dict(text, description="a symbol set's name"),
            "at": point,
            "label": dict(text, maxLength=MAX_LABEL, description=(
                "its ID; the code finds a clear place for it")),
            "note": dict(text, maxLength=MAX_LABEL, description=(
                "a second line under the ID, such as an elevation")),
            "data": {"type": "object", "additionalProperties": {
                "type": ["string", "number"]}, "description": (
                f"at most {MAX_DATA} values kept on the symbol in the DXF, "
                "not printed")},
        }, ["set", "at"]), "a plan's symbols, each at its coordinates"),
        "coordinate_system": dict(text, description=(
            "a plan's grid, zone and datum as the source names them; leave "
            "it out if the source does not say")),
        "grid": {"type": "boolean", "description": (
            "a plan's coordinate grid, numbered along the edges")},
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
            "scale": {"type": "integer",
                      "enum": sorted(set(SCALES) | set(PLAN_SCALES)),
                      "description": "N of 1:N; leave it out and the code "
                                     "takes the largest that fits"},
        }),
    }, description="coordinates at true size, x to the right and y up: "
                   "millimetres in a section, metres on a plan")


__all__ = ["description_schema"]
