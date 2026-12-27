"""Plans: site coordinates, symbols and their labels, the legend, the north
arrow, the grid, and what checks them (BACKLOG PL-53, phase 2). Every value
here is made up."""

import copy
import io
import json
import re

import ezdxf
import pymupdf
import pytest

from planlens.draw import (
    PLAN_LAYERS, PLAN_LINE_LAYERS, PLAN_OUTLINE_LAYERS, PLAN_SCHEMA, SCHEMA,
    SYMBOL_LAYERS, SYMBOLS, Drawing, DrawingError, build_dxf, render_sheet,
)
from planlens.draw import checks as C
from planlens.draw import plan as P
from planlens.draw.layers import LAYERS, LEGEND_WORDS, Layers, layer_spec
from planlens.draw.render import dxf_bytes
from planlens.draw.sheet import choose_scale

from .test_drawing_sheet import general

E, N = 500000.0, 4300000.0


def at(x, y):
    return [E + x, N + y]


def site() -> dict:
    """A small made-up site that uses every part a plan has."""
    return {
        "view": "plan", "coordinate_system": "a made-up grid", "grid": True,
        "symbol_sets": [
            {"name": "Boring", "symbol": "circle-cross", "layer": "boring",
             "filled": True},
            {"name": "Boring by others", "symbol": "circle",
             "layer": "boring", "status": "existing"},
            {"name": "Test pit", "symbol": "square", "layer": "test_pit"},
            {"name": "Never placed", "symbol": "star"}],
        "symbols": [
            {"set": "Boring", "at": at(10, 10), "label": "B-1",
             "note": "El. 100.5", "data": {"depth": 15, "Elev m": "100.5"}},
            {"set": "Boring", "at": at(60, 30), "label": "B-2"},
            {"set": "Boring by others", "at": at(35, 22), "label": "SB-7"},
            {"set": "Test pit", "at": at(70, 8), "label": "TP-1"},
            {"set": "Test pit", "at": at(5, 40)}],
        "outlines": [
            {"points": [at(20, 5), at(55, 5), at(55, 35), at(20, 35)],
             "layer": "building", "status": "new"},
            {"points": [at(62, 12), at(78, 12), at(78, 25), at(62, 25)],
             "layer": "building", "status": "existing"}],
        "lines": [{"points": [at(0, 0), at(80, 0), at(80, 45), at(0, 45),
                              at(0, 0)], "layer": "property"},
                  {"points": [at(0, 2), at(80, 44)], "layer": "hidden"}],
        "dimensions": [{"p1": at(20, 5), "p2": at(55, 5), "offset_mm": -12,
                        "second_unit": "ft"}],
        "callouts": [{"at": at(20, 30), "text_at": at(-8, 36),
                      "text": "New building"}],
        "notes": ["A made-up site."],
        "title_block": {"title": "Plan", "project": "Test",
                        "drawn_by": "XY", "date": "2026-01-01"}}


def built(description):
    return build_dxf(Drawing.from_dict(description))


def checked(description, spoil=None) -> dict:
    drawing = Drawing.from_dict(description)
    doc, info = build_dxf(drawing)
    if spoil:
        spoil(doc, info)
    return {c["name"]: c for c in C.check_sheet(dxf_bytes(doc), drawing,
                                                info)}


# -- the description -----------------------------------------------------------

def test_a_plan_round_trips_and_a_section_is_what_it_was():
    drawing = Drawing.from_dict(site())
    data = json.loads(json.dumps(drawing.to_dict()))
    assert data["schema"] == PLAN_SCHEMA and data["view"] == "plan"
    assert Drawing.from_dict(data).to_dict() == drawing.to_dict()
    section = Drawing.from_dict(general()).to_dict()
    assert section["schema"] == SCHEMA
    assert not {"view", "symbols", "grid"} & set(section)
    assert "status" not in section["outlines"][0]


@pytest.mark.parametrize("change, says", [
    (lambda d: d.update(view="elevation"), "view"),
    (lambda d: d.pop("view"), "symbol_sets"),
    (lambda d: d.update(bars=[{"points": [[0, 0], [1, 0]],
                               "diameter_mm": 20}]), "bars"),
    (lambda d: d["symbols"][0].update(set="Borings"), "no symbol set"),
    (lambda d: d["symbol_sets"].append({"name": "Boring"}), "twice"),
    (lambda d: d["symbol_sets"][0].update(symbol="pentagon"), "symbol"),
    (lambda d: d["symbol_sets"][0].update(size_mm=50), "size_mm"),
    (lambda d: d["symbols"][0].update(data={"ID": "x"}), "ID"),
    (lambda d: d["symbols"][0].update(label="x" * 25), "label"),
    (lambda d: d["symbols"][0].update(colour="red"), "colour"),
    (lambda d: d["outlines"][0].update(status="proposed"), "status"),
    (lambda d: d["outlines"][0].update(layer="concrete"), "layer"),
    (lambda d: d["lines"][0].update(layer="ground"), "layer"),
    (lambda d: d.update(sheet={"scale": 10}), "scale"),
    (lambda d: d.update(grid="yes"), "grid"),
    (lambda d: d["symbols"][0].update(at=[3.0e7, 0]), "at x"),
])
def test_a_bad_plan_is_refused_in_plain_words(change, says):
    data = site()
    change(data)
    with pytest.raises(DrawingError, match=says):
        Drawing.from_dict(data)


def test_a_section_refuses_what_only_a_plan_has():
    for key, value in (("symbols", [{"set": "a", "at": [0, 0]}]),
                       ("coordinate_system", "x"), ("grid", True)):
        with pytest.raises(DrawingError, match=key):
            Drawing.from_dict({**general(), key: value})
    data = general()
    data["outlines"][0]["status"] = "new"
    with pytest.raises(DrawingError, match="only a plan"):
        Drawing.from_dict(data)


# -- the DXF -------------------------------------------------------------------

def test_a_plan_is_in_the_sites_own_metres():
    doc, info = built(site())
    assert doc.units == 6                       # metres
    assert info.k == pytest.approx(info.scale / 1000.0)
    outline = next(e for e in doc.modelspace().query("LWPOLYLINE")
                   if e.dxf.layer == "C-BLDG-FTPT-N")
    assert [tuple(p) for p in outline.get_points("xy")][0] == (E + 20, N + 5)
    dim = doc.modelspace().query("DIMENSION").first
    assert dim.get_measurement() == pytest.approx(35.0)
    assert C._dimension_text(dim) == "35.00 (114.83 ft)"


def test_symbols_are_blocks_at_their_coordinates_with_their_values():
    doc, _info = built(site())
    inserts = {next(a.dxf.text for a in e.attribs if a.dxf.tag == "ID"): e
               for e in doc.modelspace().query("INSERT")
               if any(a.dxf.tag == "ID" and a.dxf.text for a in e.attribs)}
    assert set(inserts) == {"B-1", "B-2", "SB-7", "TP-1"}
    b1 = inserts["B-1"]
    assert (b1.dxf.insert.x, b1.dxf.insert.y) == (E + 10, N + 10)
    assert b1.dxf.layer == "B-BORE-HOLE"
    assert inserts["SB-7"].dxf.layer == "B-BORE-HOLE-E"
    values = {a.dxf.tag: a.dxf.text for a in b1.attribs}
    assert values == {"ID": "B-1", "SET": "Boring", "DEPTH": "15",
                      "ELEV_M": "100.5"}
    assert all(a.is_invisible for a in b1.attribs)
    # the block's shapes take the layer the symbol is placed on
    assert {e.dxf.layer for e in doc.blocks.get(b1.dxf.name)} == {"0"}


@pytest.mark.parametrize("filled", [False, True])
@pytest.mark.parametrize("symbol", SYMBOLS)
def test_every_symbol_draws_inside_its_circle(symbol, filled):
    from ezdxf import bbox
    doc = ezdxf.new()
    name = P.ensure_block(doc, symbol, filled)
    assert P.ensure_block(doc, symbol, filled) == name      # once
    shapes = [e for e in doc.blocks.get(name) if e.dxftype() != "ATTDEF"]
    assert any(e.dxftype() == "HATCH" for e in shapes) == (
        filled or symbol == "half-filled-circle")
    box = bbox.extents(shapes)
    assert max(abs(v) for v in (box.extmin.x, box.extmin.y, box.extmax.x,
                                box.extmax.y)) <= 0.5 + 1e-6
    assert box.size.x > 0.8


def test_the_plan_layers_are_the_standards():
    for key, (name, *_rest) in PLAN_LAYERS.items():
        assert re.fullmatch(r"[BCGSV]-[A-Z0-9]{4}(-[A-Z]{4}){1,2}",
                            name), key
    known = set(PLAN_LAYERS) | set(LAYERS)
    for key in PLAN_OUTLINE_LAYERS + PLAN_LINE_LAYERS + SYMBOL_LAYERS:
        assert key in known, key
        if key not in ("general", "hidden", "centre"):
            assert key in LEGEND_WORDS or key in SYMBOL_LAYERS, key
    assert layer_spec("building", "plan", "new")[0] == "C-BLDG-FTPT-N"
    assert layer_spec("building", "plan", "existing")[2] < \
        layer_spec("building", "plan", "new")[2]
    # the standard's own names for an excavation
    assert layer_spec("excavation", "plan", "existing")[0] == "B-EXCV-EXST"
    assert layer_spec("excavation", "plan", "new")[0] == "B-EXCV-PROP"
    # a plan's file holds only the layers it uses
    _doc, info = built(site())
    assert set(info.layer_names) == set(info.layers)
    assert not Layers("plan").specs


# -- the sheet -------------------------------------------------------------------

def test_the_legend_lists_what_is_drawn_once_and_nothing_else():
    doc, info = built(site())
    texts = [e.dxf.text for e in doc.modelspace().query("TEXT")
             if e.dxf.layer == "G-ANNO-LEGN"]
    assert texts == ["LEGEND", "Boring", "Boring by others, existing",
                     "Test pit", "Building, new", "Building, existing",
                     "Property line"]
    assert "NOTES" not in texts and "Never placed" not in texts


def test_the_note_says_what_the_coordinates_are():
    doc, _ = built(site())
    texts = [e.dxf.text for e in doc.modelspace().query("TEXT")]
    assert any(t.startswith("Coordinates in metres: a made-up") for t in
               texts)
    data = site()
    data.pop("coordinate_system")
    got = checked(data)["title_block"]
    assert got["detail"] == "the coordinate system is empty"
    assert not got["refuses"]


def test_the_scale_is_a_plans():
    n, chosen = choose_scale(Drawing.from_dict(site()))
    assert (n, chosen) == (1000, "code")
    large = Drawing.from_dict(dict(site(), sheet={"size": "a3"}))
    assert choose_scale(large) == (500, "code")
    big = site()
    big["lines"].append({"points": [at(0, 0), at(30000, 0)]})
    with pytest.raises(DrawingError, match="metres"):
        choose_scale(Drawing.from_dict(big))


def test_the_grid_is_round_and_numbered():
    doc, info = built(site())
    assert info.grid_step == 50.0
    crosses = [r for r in info.drawn if r["kind"] == "grid"]
    assert len(crosses) >= 6
    for r in crosses:
        assert r["at"][0] % info.grid_step == pytest.approx(0, abs=1e-6)
    labels = [e.dxf.text for e in doc.modelspace().query("TEXT")
              if e.dxf.layer == "G-GRID-COOR-IDEN"]
    assert "E 500,050" in labels and "N 4,300,050" in labels
    without = dict(site(), grid=False)
    assert built(without)[1].grid_step == 0


@pytest.mark.parametrize("span, step", [
    (100, 20), (200, 50), (45, 10), (3000, 1000), (4, 1), (0.9, 0.2)])
def test_grid_steps(span, step):
    assert P.grid_step(span) == pytest.approx(step)
    assert 2 <= len(P.grid_values(0.0, span, step)) - 1 <= 5


# -- the labels --------------------------------------------------------------------

def test_a_crowd_of_borings_is_labelled_with_no_text_on_another():
    """Twelve borings, their two-line labels closer than they are wide."""
    data = {"view": "plan", "coordinate_system": "x",
            "symbol_sets": [{"name": "Boring", "layer": "boring"}],
            "symbols": [{"set": "Boring", "at": at(7 * (i % 6), 5 * (i // 6)),
                         "label": f"B-{i + 1}", "note": f"El. {90 + i}.5"}
                        for i in range(12)],
            "lines": [{"points": [at(-40, -30), at(90, 60)],
                       "layer": "section_line"}],
            "sheet": {"size": "tabloid"},
            "title_block": {"project": "T", "drawn_by": "X", "date": "D"}}
    got = checked(data)
    assert got["labels"]["passed"], got["labels"]["detail"]
    assert got["read_back"]["passed"]


def test_a_label_keeps_off_other_symbols_and_crosses_no_line_if_it_can():
    items = [{"at": (50.0, 50.0), "r": 1.75, "lines": ["B-1"]},
             {"at": (55.0, 50.0), "r": 1.75, "lines": []}]
    area = (0.0, 0.0, 100.0, 100.0)
    one = P.place_labels(items, [], [], area)[0]
    assert one["box"][2] < 50 and one["leader"] is None     # to its left
    # a line down its left side sends it above or below, still beside it
    two = P.place_labels(items, [], [(46.0, 0.0, 46.0, 100.0)], area)[0]
    assert not P._hits(two["box"], (46.0, 0.0, 46.0, 100.0))
    # inside a small outline: further out, past its lines, with a leader
    ring = [(46.0, 46.0, 58.0, 46.0), (58.0, 46.0, 58.0, 54.0),
            (58.0, 54.0, 46.0, 54.0), (46.0, 54.0, 46.0, 46.0)]
    far = P.place_labels(items, [], ring, area)[0]
    assert far["leader"] and far["clear"]
    assert not any(P._hits(far["box"], line) for line in ring)
    # nowhere at all: said, never dropped
    full = P.place_labels(items, [area], [], area)[0]
    assert full is not None and not full["clear"]


def test_a_text_on_a_symbol_is_said():
    data = site()
    data["callouts"] = [{"at": at(20, 30), "text_at": at(14, 10),
                         "text": "Over B-1"}]
    detail = checked(data)["labels"]["detail"]
    assert "'Over B-1' is on the symbol of B-1" in detail


def test_leaders_do_not_cross_where_there_is_another_place():
    assert P._cross((0, 0, 10, 10), (0, 10, 10, 0))
    assert not P._cross((0, 0, 10, 10), (0, 1, 10, 11))


# -- the checks ----------------------------------------------------------------------

def test_a_clean_plan_passes_every_check_and_its_picture_shows_it():
    files = render_sheet(Drawing.from_dict(site()))
    assert [c for c in files["checks"] if not c["passed"]] == []
    names = [c["name"] for c in files["checks"]]
    assert "legend" in names and names[-1] == "picture"
    assert ezdxf.read(io.StringIO(files["dxf"].decode())).units == 6


def moved_symbol(doc, info):
    rec = next(r for r in info.drawn if r["kind"] == "symbol")
    entity = doc.entitydb.get(rec["handles"][0])
    entity.dxf.insert = entity.dxf.insert + (2.0, 0.0, 0.0)


def renamed_symbol(doc, info):
    rec = next(r for r in info.drawn if r["kind"] == "symbol")
    for a in doc.entitydb.get(rec["handles"][0]).attribs:
        if a.dxf.tag == "ID":
            a.dxf.text = "B-9"


def legend_line_lost(doc, info):
    info.drawn[:] = [r for r in info.drawn if not (
        r["kind"] == "legend" and r["set"] == "Boring")]


@pytest.mark.parametrize("spoil, name, says", [
    (moved_symbol, "read_back", "B-1 is not at its coordinates"),
    (renamed_symbol, "read_back", "does not carry the values"),
    (legend_line_lost, "legend", "'Boring' is on the plan"),
])
def test_a_spoiled_plan_fails_the_check_that_names_it(spoil, name, says):
    got = checked(site(), spoil)[name]
    assert not got["passed"] and got["refuses"]
    assert says in got["detail"]


def test_a_blank_or_misplaced_picture_is_refused():
    """The first plan drawn passed every check of its DXF, and its page was
    blank: it had been plotted a thousand times too small."""
    from planlens.draw.render import pdf_page_bytes, png_bytes
    doc, info = built(site())
    good = png_bytes(pdf_page_bytes(doc, info))
    assert C.check_picture(good, info)["passed"]
    wrong = copy.copy(info)
    wrong.k = info.k * 1000.0
    got = C.check_picture(png_bytes(pdf_page_bytes(doc, wrong)), info)
    assert not got["passed"] and got["refuses"]
    blank = pymupdf.open()
    blank.new_page(width=792, height=612)
    assert "empty" in C.check_picture(
        blank[0].get_pixmap(dpi=100).tobytes("png"), info)["detail"]
