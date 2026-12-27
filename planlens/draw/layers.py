"""
The layers of a drawing sheet: the US National CAD Standard's names.

The names, and what each layer holds, are read from print: ERDC/ITL
TR-12-6, "A/E/C CAD Standard, Release 6.0" (US Army Engineer Research and
Development Center, August 2015; approved for public release), Appendix A.
That standard is the US Department of Defense's use of the US National CAD
Standard: its layer names follow the NCS's AIA CAD Layer Guidelines (NIBS
2014; section 4.1), a discipline letter, a four-character major group and
optional four-character minor groups. Its General layers keep the letter G
whatever the discipline (section 4.2.2). Page numbers below are Appendix
A's.

The colours, line weights and line types are this engine's, not the
standard's: the standard recommends its own and allows a drawing to change
them for clarity (section 4.2.1).

A layer may hold more than one kind of thing (the stamp and the notes are
both general notes). It is drawn as its first key is; a key drawn
differently says so on its own entities (:func:`layer_overrides`).
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

#: What the sheet draws -> (layer name, AutoCAD colour index, line weight in
#: 1/100 mm, line type). The comment is the standard's words for the layer.
LAYERS: Dict[str, Tuple[str, int, int, str]] = {
    # General (p. A3)
    "border": ("G-ANNO-TTLB", 7, 50, "CONTINUOUS"),  # border and titleblock linework
    "title": ("G-ANNO-TTLB", 7, 25, "CONTINUOUS"),
    "title_text": ("G-ANNO-TEXT", 7, 25, "CONTINUOUS"),  # miscellaneous text
    "scale_bar": ("G-ANNO-SYMB", 7, 25, "CONTINUOUS"),  # miscellaneous symbols
    "notes": ("G-ANNO-NOTE", 7, 18, "CONTINUOUS"),  # general notes and general remarks
    "stamp": ("G-ANNO-NOTE", 1, 35, "CONTINUOUS"),
    "dims": ("G-ANNO-DIMS", 3, 13, "CONTINUOUS"),  # witness/extension lines, dimension terminators, dimension text
    "callouts": ("G-ANNO-KEYN", 4, 13, "CONTINUOUS"),  # reference keynotes with associated leaders
    "table": ("G-ANNO-SCHD", 7, 18, "CONTINUOUS"),  # schedules
    # Structural sections and details (p. A45), reinforcement (p. A43)
    "concrete": ("S-SECT-MCUT", 7, 50, "CONTINUOUS"),  # material cut by section
    "structure": ("S-SECT-MCUT", 7, 50, "CONTINUOUS"),
    "hidden": ("S-SECT-MBND", 8, 18, "DASHED"),  # material beyond section cut
    "structure_hatch": ("S-SECT-PATT", 8, 13, "CONTINUOUS"),  # textures and hatch patterns
    "general": ("S-DETL-GRPH", 7, 25, "CONTINUOUS"),  # graphics, gridlines, non-text items
    "centre": ("S-DETL-GRPH", 8, 18, "CENTER"),
    "bars": ("S-REIN-RBAR", 1, 0, "CONTINUOUS"),  # steel reinforcing, welded wire fabric
    # Geotechnical sections (p. A25)
    "soil": ("B-SECT-MCUT", 30, 35, "CONTINUOUS"),  # material cut by section
    "soil_hatch": ("B-SECT-PATT", 8, 13, "CONTINUOUS"),  # textures and hatch patterns
    # Civil grading (p. A29): a design section shows the finished ground
    "ground": ("C-GRAD-FNSH", 30, 50, "CONTINUOUS"),  # finished grade
}

#: hatch name -> (DXF pattern, pattern scale per unit of N).
PATTERNS: Dict[str, Tuple[str, float]] = {
    "concrete": ("AR-CONC", 0.03),
    "earth": ("EARTH", 0.35),
    "gravel": ("GRAVEL", 0.35),
}

#: hatch name -> the key of the layer it is drawn on.
HATCH_KEY: Dict[str, str] = {
    "concrete": "structure_hatch",
    "earth": "soil_hatch",
    "gravel": "soil_hatch",
}


def layer_name(key: str) -> str:
    """The layer ``key`` is drawn on."""
    return LAYERS[key][0]


def layer_table() -> List[Tuple[str, int, int, str]]:
    """Every layer once: name, colour, line weight, line type (its first
    key's)."""
    seen: Dict[str, Tuple[str, int, int, str]] = {}
    for spec in LAYERS.values():
        seen.setdefault(spec[0], spec)
    return list(seen.values())


def layer_overrides(key: str) -> Dict[str, Any]:
    """What an entity of ``key`` says for itself because its layer is drawn
    otherwise (nothing, for a layer's first key)."""
    name, colour, weight, linetype = LAYERS[key]
    first = next(s for s in LAYERS.values() if s[0] == name)
    out: Dict[str, Any] = {}
    if colour != first[1]:
        out["color"] = colour
    if weight != first[2]:
        out["lineweight"] = weight
    if linetype != first[3]:
        out["linetype"] = linetype
    return out


__all__ = ["LAYERS", "PATTERNS", "HATCH_KEY", "layer_name", "layer_table",
           "layer_overrides"]
