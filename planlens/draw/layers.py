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
differently says so on its own entities (:class:`Layers`).
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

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


#: What only a plan draws. The sheet's own keys (border, title, notes ...)
#: are :data:`LAYERS`'. An existing or a new thing is on its layer with the
#: standard's status code (Table 4-1: E existing to remain, N new work).
PLAN_LAYERS: Dict[str, Tuple[str, int, int, str]] = {
    # General (p. A3)
    "north": ("G-ANNO-SYMB", 7, 25, "CONTINUOUS"),  # miscellaneous symbols
    "legend": ("G-ANNO-LEGN", 7, 25, "CONTINUOUS"),  # legends and symbol keys
    "grid": ("G-GRID-COOR", 8, 13, "CONTINUOUS"),  # X-Y coordinate grid lines
    "grid_text": ("G-GRID-COOR-IDEN", 7, 13, "CONTINUOUS"),  # X-Y coordinate grid lines annotation
    "label_leader": ("G-ANNO-TEXT", 7, 13, "CONTINUOUS"),  # miscellaneous text
    "symbol_text": ("V-SITE-IDEN", 7, 18, "CONTINUOUS"),  # site feature annotation (p. A18)
    # Buildings and site (pp. A27, A32-A36)
    "building": ("C-BLDG-FTPT", 7, 50, "CONTINUOUS"),  # building footprints
    "structure": ("C-SITE-STRC", 7, 35, "CONTINUOUS"),  # structures
    "parking": ("C-PRKG-OTLN", 7, 25, "CONTINUOUS"),  # parking lot outlines
    "property": ("C-PROP-LINE", 7, 50, "PHANTOM"),  # property lines
    "setback": ("C-PROP-SBCK", 7, 25, "DASHED"),  # setback lines
    "fence": ("C-SITE-FENC", 7, 18, "DASHDOT"),  # fences and handrails
    "walk": ("C-SITE-WALK", 7, 18, "CONTINUOUS"),  # walks, trails and bicycle paths
    "curb": ("C-ROAD-CURB", 7, 25, "CONTINUOUS"),  # curbs and gutters
    "road_centre": ("C-ROAD-CNTR", 8, 18, "CENTER"),  # road centerlines
    "contour_major": ("C-TOPO-MAJR", 34, 25, "CONTINUOUS"),  # major contours
    "contour_minor": ("C-TOPO-MINR", 34, 13, "CONTINUOUS"),  # minor contours
    "water": ("C-RIVR-EDGE", 5, 25, "CONTINUOUS"),  # river edge
    "section_line": ("C-SURV-LINE", 1, 35, "DASHDOT"),  # survey, baseline, and control lines
    # Foundations (p. A40)
    "footing": ("S-FNDN-FTNG", 7, 35, "CONTINUOUS"),  # footings
    "pile_cap": ("S-FNDN-PCAP", 7, 35, "CONTINUOUS"),  # pile caps
    "grade_beam": ("S-FNDN-GRBM", 7, 35, "CONTINUOUS"),  # grade beams
    "pile": ("S-FNDN-PILE", 7, 35, "CONTINUOUS"),  # piles
    "drilled_shaft": ("S-FNDN-PIER", 7, 35, "CONTINUOUS"),  # piers, drilled shafts, caissons
    # Geotechnical investigation (pp. A22-A25)
    "boring": ("B-BORE-HOLE", 7, 25, "CONTINUOUS"),  # boring locations
    "cone": ("B-BORE-CONE", 7, 25, "CONTINUOUS"),  # cone penetrometer test location
    "boring_text": ("B-BORE-IDEN", 7, 18, "CONTINUOUS"),  # location identification
    "auger": ("B-SAMP-AUGR", 7, 25, "CONTINUOUS"),  # auger sample location
    "core": ("B-SAMP-CORE", 7, 25, "CONTINUOUS"),  # core sample location
    "percolation": ("B-SAMP-PERC", 7, 25, "CONTINUOUS"),  # percolation test hole
    "test_pit": ("B-SAMP-PITS", 7, 25, "CONTINUOUS"),  # test pit sample location
    "sample_text": ("B-SAMP-IDEN", 7, 18, "CONTINUOUS"),  # sample location identification
    "inclinometer": ("B-INST-INCL", 7, 25, "CONTINUOUS"),  # inclinometers
    "inclinometer_text": ("B-INST-INCL-IDEN", 7, 18, "CONTINUOUS"),
    "settlement_point": ("B-INST-SETL", 7, 25, "CONTINUOUS"),  # settlement monuments
    "settlement_point_text": ("B-INST-SETL-IDEN", 7, 18, "CONTINUOUS"),
    "pressure_gage": ("B-INST-GAGE", 7, 25, "CONTINUOUS"),  # pressure gages
    "pressure_gage_text": ("B-INST-GAGE-IDEN", 7, 18, "CONTINUOUS"),
    "excavation": ("B-EXCV-PROP", 7, 35, "DASHED"),  # proposed excavation
    "general": ("B-DETL-GRPH", 7, 25, "CONTINUOUS"),  # graphics, gridlines, non-text items
    "hidden": ("B-DETL-GRPH", 8, 18, "DASHED"),
    "centre": ("B-DETL-GRPH", 8, 18, "CENTER"),
    # Survey control (p. A9)
    "benchmark": ("V-CTRL-BMRK", 7, 25, "CONTINUOUS"),  # benchmarks
    "benchmark_text": ("V-CTRL-IDEN", 7, 18, "CONTINUOUS"),  # control point annotation
}

#: The standard has a layer of its own for an existing excavation (p. A22).
EXISTING = {"excavation": "B-EXCV-EXST"}

#: A symbol's layer key -> its label's.
LABEL_KEY: Dict[str, str] = {
    "boring": "boring_text", "cone": "boring_text",
    "auger": "sample_text", "core": "sample_text",
    "percolation": "sample_text", "test_pit": "sample_text",
    "inclinometer": "inclinometer_text",
    "settlement_point": "settlement_point_text",
    "pressure_gage": "pressure_gage_text", "benchmark": "benchmark_text",
}

#: What the legend calls a line or an outline on a plan; one that is not
#: here (general, hidden, centre) has no line in the legend.
LEGEND_WORDS: Dict[str, str] = {
    "building": "Building", "structure": "Structure", "footing": "Footing",
    "pile_cap": "Pile cap", "pile": "Pile",
    "drilled_shaft": "Drilled shaft", "grade_beam": "Grade beam",
    "excavation": "Excavation", "parking": "Parking", "water": "Water's edge",
    "property": "Property line", "setback": "Setback line",
    "fence": "Fence", "curb": "Curb", "road_centre": "Road centreline",
    "walk": "Walk", "contour_major": "Major contour",
    "contour_minor": "Minor contour", "section_line": "Section line",
}

Spec = Tuple[str, int, int, str]


def layer_spec(key: str, view: str = "section", status: Optional[str] = None
               ) -> Spec:
    """``key``'s layer name, colour, line weight and line type in ``view``;
    an existing thing is drawn lighter than a new one."""
    spec = PLAN_LAYERS.get(key) if view == "plan" else None
    name, colour, weight, linetype = spec or LAYERS[key]
    if status == "existing":
        return (EXISTING.get(key) or f"{name}-E", 8, min(weight, 18),
                linetype)
    if status == "new" and key not in EXISTING:
        name = f"{name}-N"
    return name, colour, weight, linetype


class Layers:
    """The layers of one sheet, each defined as the first thing on it is
    drawn; a thing drawn otherwise says so on its own entities."""

    def __init__(self, view: str = "section"):
        self.view = view
        self.specs: Dict[str, Spec] = {}
        if view != "plan":          # a section's file holds them all
            for key in LAYERS:
                self._define(key)

    def _define(self, key: str, status: Optional[str] = None) -> Spec:
        spec = layer_spec(key, self.view, status)
        return self.specs.setdefault(spec[0], spec)

    def name(self, key: str, status: Optional[str] = None) -> str:
        return layer_spec(key, self.view, status)[0]

    def attribs(self, key: str, status: Optional[str] = None
                ) -> Dict[str, Any]:
        """What puts an entity on ``key``'s layer, drawn as ``key`` is."""
        first = self._define(key, status)
        name, colour, weight, linetype = layer_spec(key, self.view, status)
        out: Dict[str, Any] = {"layer": name}
        if colour != first[1]:
            out["color"] = colour
        if weight != first[2]:
            out["lineweight"] = weight
        if linetype != first[3]:
            out["linetype"] = linetype
        return out


__all__ = ["LAYERS", "PLAN_LAYERS", "PATTERNS", "HATCH_KEY", "LABEL_KEY",
           "LEGEND_WORDS", "layer_spec", "Layers"]
