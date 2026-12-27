"""The checks a sheet passes before it is handed over, the host's settings,
the layer names, and where the files go (BACKLOG PL-53). Every value here
is made up."""

import copy
import json

import pytest

from planlens.draw import (
    DEFAULT_STAMP, LAYERS, Drawing, DrawingError, SheetStyle, build_dxf,
    draw_sheet, render_sheet,
)
from planlens.draw import checks as C
from planlens.draw.layers import Layers, layer_spec
from planlens.draw.render import dxf_bytes
from planlens.draw.schema import description_schema

from .test_drawing_sheet import general, wall


def clear() -> dict:
    """A small sheet with nothing wrong on it."""
    return {
        "outlines": [{"points": [[0, 0], [2000, 0], [2000, 400], [0, 400]],
                      "layer": "concrete", "hatch": "concrete"}],
        "bars": [{"points": [[75, 90], [1925, 90]], "diameter_mm": 16},
                 {"points": [[100, 110], [400, 110], [700, 110]],
                  "diameter_mm": 12, "kind": "dots"}],
        "lines": [{"points": [[-600, 400], [0, 400]], "layer": "ground"}],
        "dimensions": [{"p1": [0, 0], "p2": [2000, 0], "offset_mm": -8,
                        "second_unit": "ft-in"}],
        "callouts": [{"at": [1900, 90], "text_at": [2500, 700],
                      "text": "No. 5 @ 200 mm", "mark": "A"}],
        "notes": ["A made-up footing; 90%%d hooks."],
        "table": {"headers": ["Mark"], "rows": [["A"]]},
        "title_block": {"title": "Footing", "project": "Test",
                        "drawn_by": "XY", "date": "2026-01-01"},
    }


def by_name(checks) -> dict:
    return {c["name"]: c for c in checks}


def check(description, spoil=None):
    """The checks of ``description``'s sheet, its DXF first spoiled by
    ``spoil(doc, info)``."""
    drawing = Drawing.from_dict(description)
    doc, info = build_dxf(drawing)
    if spoil:
        spoil(doc, info)
    return by_name(C.check_sheet(dxf_bytes(doc), drawing, info))


def test_a_clean_sheet_passes_every_check():
    for data in (clear(), wall()):
        got = check(data)
        assert set(got) == {"audit", "layers", "text_height", "read_back",
                            "scale_bar", "inside", "labels", "title_block"}
        failed = [n for n, c in got.items() if not c["passed"]]
        assert failed in ([], ["title_block"]), got


def drawn(info, kind):
    return next(r for r in info.drawn if r["kind"] == kind)


def moved_line(doc, info):
    entity = doc.entitydb.get(drawn(info, "outline")["handles"][0])
    entity.set_points([(x + 5.0, y) for x, y in entity.get_points("xy")],
                      format="xy")


def wrong_layer(doc, info):
    doc.entitydb.get(drawn(info, "line")["handles"][0]).dxf.layer = "0"


def lost_bar(doc, info):
    doc.modelspace().delete_entity(
        doc.entitydb.get(drawn(info, "bar")["handles"][0]))


def changed_text(doc, info):
    doc.entitydb.get(drawn(info, "text")["handles"][0]).dxf.text = "OTHER"


def small_text(doc, info):
    doc.entitydb.get(drawn(info, "text")["handles"][0]).dxf.height = 1.0


def short_scale_bar(doc, info):
    entity = doc.entitydb.get(drawn(info, "scale_bar")["handles"][0])
    x0 = min(p[0] for p in entity.get_points("xy"))
    entity.set_points([(x0 + (x - x0) * 0.9, y)
                       for x, y in entity.get_points("xy")], format="xy")


def stretched_dimension(doc, info):
    dim = doc.entitydb.get(drawn(info, "dimension")["handles"][0])
    dim.dxf.defpoint3 = dim.dxf.defpoint3.replace(
        x=dim.dxf.defpoint3.x + 50.0)


def outside_the_border(doc, info):
    doc.modelspace().add_line(
        (0, 0), (info.scale * 1000.0, 0),
        dxfattribs={"layer": layer_spec("general")[0]})


@pytest.mark.parametrize("spoil, name, says", [
    (moved_line, "read_back", "outline's points"),
    (wrong_layer, "layers", "layer 0"),
    (wrong_layer, "read_back", "not C-GRAD-FNSH"),
    (lost_bar, "read_back", "missing"),
    (changed_text, "read_back", "OTHER"),
    (small_text, "text_height", "under 2.5 mm"),
    (short_scale_bar, "scale_bar", "its label says"),
    (stretched_dimension, "read_back", "measures"),
    (outside_the_border, "inside", "outside the border"),
])
def test_a_spoiled_file_fails_the_check_that_names_it(spoil, name, says):
    got = check(clear(), spoil)
    assert not got[name]["passed"] and got[name]["refuses"]
    assert says in got[name]["detail"]


def test_a_sheet_that_fails_a_refusing_check_is_not_written(
        tmp_path, monkeypatch):
    bad = {"name": "read_back", "passed": False, "detail": "made up",
           "refuses": True}
    monkeypatch.setattr("planlens.draw.render.check_sheet",
                        lambda *a: [bad])
    with pytest.raises(DrawingError, match="read_back: made up"):
        draw_sheet(clear(), str(tmp_path / "s"))
    assert list(tmp_path.iterdir()) == []


def test_text_on_text_or_on_a_line_is_said():
    got = check(clear())["labels"]
    assert got["passed"] and not got["refuses"]
    data = clear()
    data["callouts"].append(dict(data["callouts"][0], at=[1000, 200],
                                 text="Another", mark="B"))
    got = check(data)["labels"]
    assert not got["passed"] and "overlaps" in got["detail"]
    # a callout set across the slab's top edge
    data = clear()
    data["callouts"][0]["text_at"] = [600, 400]
    data["callouts"][0]["at"] = [200, 100]
    got = check(data)["labels"]
    assert "'No. 5 @ 200 mm' is crossed by an outline" in got["detail"]
    # and the app's own general sheet, seen by eye: a callout over a
    # dimension line and a number over the ground line
    got = check(general())["labels"]
    assert "'No. 4 @ 300 mm' is crossed by a dimension line" in got["detail"]
    assert "'1800 mm' is crossed by a line" in got["detail"]


def test_a_dimensions_own_lines_and_a_slanted_number_are_not_crossings():
    data = {"outlines": [{"points": [[0, 0], [3000, 0], [3000, 2000],
                                     [0, 2000]]}],
            "dimensions": [{"p1": [0, 2000], "p2": [3000, 2000]},
                           {"p1": [3000, 0], "p2": [3000, 2000],
                            "direction": "vertical"},
                           {"p1": [0, 0], "p2": [-1500, 1500],
                            "direction": "aligned", "offset_mm": 8}]}
    assert check(data)["labels"]["passed"]


def test_an_empty_title_block_is_said_and_drawn():
    got = check(dict(clear(), title_block={"title": "Footing"}))
    assert got["title_block"]["detail"] == (
        "project is empty; drawn by is empty; date is empty")
    assert not got["title_block"]["refuses"]


# -- the layers ---------------------------------------------------------------

def test_the_layers_are_the_standards():
    """A discipline letter, a four-character major group, then one or two
    minor groups (A/E/C CAD Standard R6.0, Fig. 4-3)."""
    import re
    for name, *_ in LAYERS.values():
        assert re.fullmatch(r"[GBCS]-[A-Z]{4}(-[A-Z]{4}){1,2}", name), name
    assert LAYERS["dims"][0] == "G-ANNO-DIMS"
    assert LAYERS["bars"][0] == "S-REIN-RBAR"
    assert LAYERS["soil"][0] == "B-SECT-MCUT"
    assert set(Layers().specs) == {n for n, *_ in LAYERS.values()}


def test_a_thing_that_shares_a_layer_says_how_it_is_drawn():
    on = Layers().attribs
    assert on("border") == {"layer": "G-ANNO-TTLB"}
    assert on("title") == {"layer": "G-ANNO-TTLB", "lineweight": 25}
    assert on("stamp") == {"layer": "G-ANNO-NOTE", "color": 1,
                           "lineweight": 35}
    assert on("centre") == {"layer": "S-DETL-GRPH", "color": 8,
                            "lineweight": 18, "linetype": "CENTER"}
    doc, _ = build_dxf(Drawing.from_dict(general()))
    for entity in doc.modelspace():
        layer = doc.layers.get(entity.dxf.layer)
        assert layer.dxf.name in {n for n, *_ in LAYERS.values()}


# -- the host's settings --------------------------------------------------------

def test_the_host_sets_the_stamp_the_size_and_its_own_title_fields(tmp_path):
    result = draw_sheet(clear(), str(tmp_path / "a"),
                        {"stamp": " Calculation  sketch ", "sheet": "A3",
                         "title_fields": {"project": "The host's"}})
    assert result.stamp == "Calculation sketch" and result.sheet == "a3"
    import ezdxf
    texts = {e.dxf.text for e in ezdxf.readfile(result.dxf_path)
             .modelspace().query("TEXT")}
    assert "Calculation sketch" in texts and "PROJECT: The host's" in texts
    # a description's own size stands, and nothing in it is changed
    data = dict(clear(), sheet={"size": "tabloid"})
    before = copy.deepcopy(data)
    assert draw_sheet(data, str(tmp_path / "b"),
                      SheetStyle(sheet="a3")).sheet == "tabloid"
    assert data == before
    assert draw_sheet(clear(), str(tmp_path / "c")).stamp == DEFAULT_STAMP


@pytest.mark.parametrize("option, says", [
    ({"stamp": ""}, "may not be empty"),
    ({"stamp": "x" * 61}, "at most 60"),
    ({"sheet": "a0"}, "one of"),
    ({"title_fields": {"stamp": "x"}}, "unknown field"),
    ({"layers": {}}, "unknown key"),
    ("yes", "takes True"),
])
def test_a_wrong_setting_is_refused(option, says):
    with pytest.raises(DrawingError, match=says):
        SheetStyle.from_option(option)


def test_a_stamp_too_wide_for_the_sheet_is_refused():
    style = SheetStyle(stamp="W" * 60)
    with pytest.raises(DrawingError, match="The stamp is"):
        render_sheet(Drawing.from_dict(clear()), style)


# -- the files -------------------------------------------------------------------

def test_a_file_already_there_is_never_written_over(tmp_path):
    (tmp_path / "footing.png").write_bytes(b"the user's own picture")
    first = draw_sheet(clear(), str(tmp_path / "footing.dxf"))
    second = draw_sheet(clear(), str(tmp_path / "footing"))
    names = [p.rsplit("\\", 1)[-1].rsplit("/", 1)[-1] for p in
             (first.dxf_path, first.pdf_path, first.png_path,
              second.dxf_path)]
    assert names == ["footing (2).dxf", "footing (2).pdf",
                     "footing (2).png", "footing (3).dxf"]
    assert (tmp_path / "footing.png").read_bytes() == \
        b"the user's own picture"


def test_the_same_description_draws_the_same_sheet():
    import random
    data = Drawing.from_dict(general())
    random.seed(5)
    expected = random.random()
    random.seed(5)
    one = render_sheet(data)
    assert random.random() == expected      # the caller's numbers go on
    random.seed(99)
    assert render_sheet(data)["png"] == one["png"]


def test_a_sheet_that_takes_too_long_is_refused_and_nothing_written(
        tmp_path, monkeypatch):
    monkeypatch.setattr("planlens.draw.render.MAX_SECONDS", 0.0)
    with pytest.raises(DrawingError, match="fewer hatched outlines"):
        draw_sheet(clear(), str(tmp_path / "s"))
    assert list(tmp_path.iterdir()) == []


def test_without_pillow_it_says_what_is_missing(tmp_path, monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules, "ezdxf.addons.drawing", None)
    with pytest.raises(DrawingError, match="Pillow"):
        draw_sheet(clear(), str(tmp_path / "s"))
    assert list(tmp_path.iterdir()) == []


# -- the schema a model is shown -------------------------------------------------

def test_the_schema_shows_every_key_and_no_other():
    from planlens.draw import description as D
    schema = description_schema()
    json.dumps(schema)
    shown = schema["properties"]
    assert set(shown) == set(D.Drawing.KEYS) - {"schema"}
    for key, kind in (("outlines", D.Outline), ("lines", D.Line),
                      ("bars", D.Bar), ("dimensions", D.Dimension),
                      ("callouts", D.Callout)):
        item = shown[key]["items"]
        assert set(item["properties"]) == set(kind.KEYS), key
        assert item["additionalProperties"] is False
    assert set(shown["table"]["properties"]) == set(D.Table.KEYS)
    assert set(shown["sheet"]["properties"]) == set(D.Sheet.KEYS)
    assert set(shown["title_block"]["properties"]) == set(D.TitleBlock.KEYS)
