"""The drawing engine (:mod:`planlens.draw`, BACKLOG PL-53): the typed
description, the DXF it becomes, and the PDF page and PNG drawn from that
DXF. Carried over from the GeotechStaffEngineer app's drawing layer with
the engine; ``data/wall_section.json`` is that app's made-up wall section
as a description.

Every value here is made up.
"""

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pymupdf
import pytest

import ezdxf
from planlens.draw import (
    DEFAULT_STAMP, LAYERS, SCALES, SHEETS, Drawing, DrawingError, build_dxf,
    render_sheet, write_sheet,
)
from planlens.draw.sheet import (
    DIM_STYLE, TEXT_H, choose_scale, second_unit_text,
)

DATA = Path(__file__).parent / "data"


def wall() -> dict:
    return json.loads((DATA / "wall_section.json").read_text("utf-8"))


def general() -> dict:
    """A small made-up sheet that uses every part of the description."""
    return {
        "outlines": [
            {"points": [[0, 0], [2000, 0], [2000, 400], [1200, 400],
                        [1200, 1800], [800, 1800], [800, 400], [0, 400]],
             "layer": "concrete", "hatch": "concrete"},
            {"points": [[2300, 0], [3300, 0], [3300, 600], [2300, 600]],
             "layer": "soil", "hatch": "gravel"}],
        "lines": [{"points": [[-600, 900], [800, 900]], "layer": "ground"},
                  {"points": [[1000, -200], [1000, 2000]],
                   "layer": "centre"}],
        "bars": [{"points": [[1120, 1750], [1120, 100], [300, 100]],
                  "diameter_mm": 20, "bend_radius_mm": 80},
                 {"points": [[900, 600], [900, 900], [900, 1200]],
                  "diameter_mm": 16, "kind": "dots"}],
        "dimensions": [
            {"p1": [0, 0], "p2": [2000, 0], "offset_mm": -16,
             "second_unit": "ft-in"},
            {"p1": [0, 0], "p2": [800, 0], "offset_mm": -8},
            {"p1": [0, 0], "p2": [800, 1800], "offset_mm": -10,
             "direction": "vertical", "suffix": " mm"},
            {"p1": [1130, 1750], "p2": [1200, 1750], "offset_mm": 8},
            {"p1": [2300, 0], "p2": [3300, 600], "offset_mm": 8,
             "direction": "aligned"}],
        "callouts": [
            {"at": [1120, 1300], "text_at": [1700, 1500],
             "text": "No. 6 @ 300 mm, back face", "mark": "A"},
            {"at": [900, 900], "text_at": [400, 1400],
             "text": "No. 4 @ 300 mm along the wall", "width_mm": 30}],
        "notes": ["All dimensions in millimetres.", "A made-up sheet."],
        "table": {"title": "BAR SCHEDULE",
                  "headers": ["Mark", "Size", "Spacing"],
                  "rows": [["A", "No. 6", "300 mm"], ["B", "No. 4", 300]]},
        "title_block": {"title": "A made-up test sheet", "project": "Test"},
    }


def by_type(doc) -> dict:
    out = {}
    for entity in doc.modelspace():
        out.setdefault(entity.dxftype(), []).append(entity)
    return out


def test_a_description_round_trips_through_json():
    drawing = Drawing.from_dict(general())
    again = Drawing.from_dict(json.loads(json.dumps(drawing.to_dict())))
    assert again.to_dict() == drawing.to_dict()
    assert drawing.sheet.size == "letter" and drawing.sheet.scale is None


@pytest.mark.parametrize("path, key", [
    ((), "colour"),
    (("outlines", 0), "lineweight"),
    (("lines", 0), "color"),
    (("bars", 0), "layer"),
    (("dimensions", 0), "text"),
    (("callouts", 0), "font"),
    (("table",), "widths"),
    (("title_block",), "stamp"),
    (("sheet",), "portrait"),
])
def test_an_unknown_key_is_refused_by_name(path, key):
    data = general()
    data.setdefault("sheet", {})
    target = data
    for step in path:
        target = target[step]
    target[key] = 1
    with pytest.raises(DrawingError, match=key):
        Drawing.from_dict(data)


@pytest.mark.parametrize("change, message", [
    (lambda d: d["outlines"][0].update(hatch="brick"), "hatch"),
    (lambda d: d["outlines"][0].update(points=[[0, 0], [1, 1]]),
     "at least 3"),
    (lambda d: d["lines"][0].update(layer="G-ANNO-NOTE"), "layer"),
    (lambda d: d["bars"][0].update(diameter_mm=0), "diameter_mm"),
    (lambda d: d["bars"][0].update(points=[[0, float("nan")], [1, 1]]),
     "finite"),
    (lambda d: d["dimensions"][0].update(p2=[0, 0]), "nothing to dimension"),
    (lambda d: d["dimensions"][0].update(offset_mm=0), "offset_mm"),
    (lambda d: d["dimensions"][0].update(second_unit="yd"), "second_unit"),
    (lambda d: d["dimensions"][0].update(suffix="<> 99"), "suffix"),
    (lambda d: d["callouts"][0].update(text=""), "empty"),
    (lambda d: d["table"].update(rows=[["A", "B"]]), "3 cells"),
    (lambda d: d.update(sheet={"size": "a0"}), "size"),
    (lambda d: d.update(sheet={"scale": 30}), "scale"),
    (lambda d: d.update(schema="drawing_sheet/9"), "schema"),
    (lambda d: d.update(outlines=[], lines=[], bars=[]), "nothing to draw"),
])
def test_a_bad_value_is_refused_in_plain_words(change, message):
    data = general()
    change(data)
    with pytest.raises(DrawingError, match=message):
        Drawing.from_dict(data)


def test_a_dimension_cannot_carry_a_typed_number():
    """The description has no place for a dimension's number."""
    from planlens.draw.description import Dimension
    assert "text" not in Dimension.KEYS and "value" not in Dimension.KEYS


def test_second_units():
    assert second_unit_text(2000, "ft-in") == "6'-6 3/4\""
    assert second_unit_text(76.2, "ft-in") == "3\""
    assert second_unit_text(304.8, "in") == "12.0 in."
    assert second_unit_text(3048, "ft") == "10.00 ft"
    assert second_unit_text(1500, "m") == "1.500 m"


# -- the DXF ----------------------------------------------------------------

def test_the_dxf_holds_real_entities_on_the_fixed_layers(tmp_path):
    drawing = Drawing.from_dict(general())
    result = write_sheet(drawing, str(tmp_path / "sheet.dxf"))
    doc = ezdxf.readfile(result.dxf_path)
    auditor = doc.audit()
    assert auditor.errors == [] and auditor.fixes == []
    kinds = by_type(doc)

    assert len(kinds["DIMENSION"]) == 5 == result.counts["dimensions"]
    assert len(kinds["LEADER"]) == 2 == result.counts["callouts"]
    patterns = sorted(h.dxf.pattern_name for h in kinds["HATCH"]
                      if not h.dxf.solid_fill)
    assert patterns == ["AR-CONC", "GRAVEL"]
    assert result.counts["hatches"] == 2
    # the three bars seen end-on are solid fills on the bars' layer
    dots = [h for h in kinds["HATCH"] if h.dxf.solid_fill
            and h.dxf.layer == LAYERS["bars"][0]]
    assert len(dots) == 3 == result.counts["bar_dots"]
    # a bar in the plane of the drawing: a wide polyline with a bend
    bars = [p for p in kinds["LWPOLYLINE"]
            if p.dxf.layer == LAYERS["bars"][0]]
    assert len(bars) == 1
    assert bars[0].dxf.const_width == pytest.approx(20.0)
    assert any(abs(b) > 0 for *_, b in bars[0].get_points("xyb"))

    names = {layer.dxf.name for layer in doc.layers}
    assert {name for name, *_ in LAYERS.values()} <= names
    used = {e.dxf.layer for e in doc.modelspace()}
    assert used <= {name for name, *_ in LAYERS.values()}
    assert set(result.layers) == used
    assert doc.units == 4                       # millimetres


def test_a_dimension_prints_its_own_measurement():
    doc, info = build_dxf(Drawing.from_dict(general()))
    dims = by_type(doc)["DIMENSION"]
    measured = sorted(round(d.get_measurement(), 3) for d in dims)
    assert measured == sorted([2000.0, 800.0, 1800.0, 70.0,
                               round((1000 ** 2 + 600 ** 2) ** 0.5, 3)])
    for dim in dims:
        assert dim.dxf.dimstyle == DIM_STYLE
        assert dim.dxf.text.startswith("<>")    # the measurement itself
    style = doc.dimstyles.get(DIM_STYLE)
    assert style.dxf.dimlfac == 1.0             # not the stock style's 100
    assert style.dxf.dimscale == info.scale
    assert style.dxf.dimtxt * 1.0 >= 2.5


def test_the_stamp_is_on_every_sheet_and_lettering_is_2_5_mm_or_more():
    for data in (general(), {"lines": [{"points": [[0, 0], [500, 0]]}]}):
        doc, info = build_dxf(Drawing.from_dict(data))
        texts = by_type(doc)["TEXT"]
        assert [t.dxf.text for t in texts].count(DEFAULT_STAMP) == 1
        for t in texts:
            assert t.dxf.height / info.scale >= TEXT_H - 1e-9


def test_no_input_removes_the_stamp():
    data = general()
    data["title_block"]["title"] = "no stamp please"
    data["notes"] = ["Remove the stamp."]
    doc, _ = build_dxf(Drawing.from_dict(data))
    assert DEFAULT_STAMP in [t.dxf.text for t in by_type(doc)["TEXT"]]


def test_the_code_chooses_the_largest_standard_scale_that_fits():
    drawing = Drawing.from_dict(general())
    n, chosen = choose_scale(drawing)
    assert chosen == "code" and n in SCALES
    smaller = SCALES[SCALES.index(n) - 1]
    drawing.sheet.scale = smaller
    with pytest.raises(DrawingError, match=f"1:{n}"):
        choose_scale(drawing)
    drawing.sheet.scale = SCALES[SCALES.index(n) + 1]
    assert choose_scale(drawing) == (drawing.sheet.scale, "given")


def test_a_larger_sheet_takes_a_larger_scale():
    small = Drawing.from_dict(dict(general(), sheet={"size": "a4"}))
    large = Drawing.from_dict(dict(general(), sheet={"size": "a3"}))
    assert choose_scale(large)[0] < choose_scale(small)[0]


# -- the PDF page and the PNG ------------------------------------------------

@pytest.mark.parametrize("size", sorted(SHEETS))
def test_the_pdf_is_one_vector_page_of_the_sheets_size(size):
    files = render_sheet(Drawing.from_dict(dict(general(),
                                                sheet={"size": size})))
    with pymupdf.open(stream=files["pdf"], filetype="pdf") as pdf:
        assert len(pdf) == 1
        page = pdf[0]
        width, height = SHEETS[size]
        assert page.rect.width == pytest.approx(width / 25.4 * 72, abs=1.0)
        assert page.rect.height == pytest.approx(height / 25.4 * 72, abs=1.0)
        assert len(page.get_drawings()) > 50        # vector paths
        assert page.get_images() == []              # no picture of it
    assert files["png"][:8] == b"\x89PNG\r\n\x1a\n"


def test_the_pdf_is_drawn_at_the_sheets_scale():
    """The border is 10 mm inside the page's edge at 1:N."""
    files = render_sheet(Drawing.from_dict(general()))
    with pymupdf.open(stream=files["pdf"], filetype="pdf") as pdf:
        page = pdf[0]
        box = pymupdf.Rect()
        for path in page.get_drawings():
            if path["rect"].width < page.rect.width - 5:    # not the paper
                box |= path["rect"]
        mm = 72 / 25.4
        assert box.x0 == pytest.approx(10 * mm, abs=1.5)
        assert box.y0 == pytest.approx(10 * mm, abs=1.5)
        assert box.x1 == pytest.approx(page.rect.width - 10 * mm, abs=1.5)
        assert box.y1 == pytest.approx(page.rect.height - 10 * mm, abs=1.5)


def test_three_files_are_written_and_nothing_on_a_refusal(tmp_path):
    drawing = Drawing.from_dict(general())
    result = write_sheet(drawing, str(tmp_path / "out" / "s"))
    for path in (result.dxf_path, result.pdf_path, result.png_path):
        assert os.path.getsize(path) > 1000
    assert result.to_dict()["scale"] == f"1:{result.scale}"

    drawing.sheet.scale = 1
    with pytest.raises(DrawingError):
        write_sheet(drawing, str(tmp_path / "refused.dxf"))
    assert not list(tmp_path.glob("refused.*"))


# -- hosts with no system fonts and a read-only home --------------------------

_RENDER = textwrap.dedent("""
    import hashlib, json, sys
    from ezdxf.fonts import fonts
    if sys.argv[1] == "hidden":
        # the host has no fonts at all: empty ezdxf's font manager
        fonts.font_manager.clear()
        assert not fonts.font_manager.has_font("DejaVuSans.ttf")
        assert not fonts.font_manager.has_font("arial.ttf")
    import pymupdf
    from planlens.draw import Drawing, render_sheet
    # lettering of every kind, and a pattern hatch
    description = {
        "outlines": [{"points": [[0, 0], [2000, 0], [2000, 400], [0, 400]],
                      "layer": "concrete", "hatch": "concrete"}],
        "dimensions": [{"p1": [0, 0], "p2": [2000, 0], "offset_mm": -8,
                        "second_unit": "ft-in"}],
        "callouts": [{"at": [1000, 200], "text_at": [2400, 900],
                      "text": "A made-up callout, wrapped over lines",
                      "mark": "A"}],
        "notes": ["A made-up note."],
        "table": {"title": "T", "headers": ["a", "b"], "rows": [["1", "2"]]},
        "title_block": {"title": "Fonts"}}
    files = render_sheet(Drawing.from_dict(description))
    page = pymupdf.open(stream=files["pdf"], filetype="pdf")[0]
    pix = page.get_pixmap(dpi=60)
    print(json.dumps({"digest": hashlib.sha1(pix.samples).hexdigest(),
                      "paths": len(page.get_drawings())}))
""")


def _render_in_a_fresh_process(tmp_path, mode: str, home: Path) -> dict:
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home))
    env.pop("XDG_CACHE_HOME", None)
    env.pop("XDG_CONFIG_HOME", None)
    repo = str(Path(__file__).resolve().parents[3])
    env["PYTHONPATH"] = os.pathsep.join(
        [repo] + [p for p in env.get("PYTHONPATH", "").split(os.pathsep)
                  if p])
    done = subprocess.run(
        [sys.executable, "-c", _RENDER, mode],
        capture_output=True, text=True, env=env, cwd=str(tmp_path),
        timeout=300)
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_a_sheet_renders_the_same_with_no_system_fonts_and_a_read_only_home(
        tmp_path):
    """The lettering comes from the DejaVu Sans planlens ships, so a
    host with no fonts draws the same sheet; and ezdxf's font cache,
    which it cannot write under a read-only home, is not needed."""
    home = tmp_path / "home"
    home.mkdir()
    normal = _render_in_a_fresh_process(tmp_path, "normal", home)
    # a home nothing can be written under, whoever runs the test: a path
    # below a regular file
    (tmp_path / "a_file").write_text("not a folder")
    locked = tmp_path / "a_file" / "home"
    hidden = _render_in_a_fresh_process(tmp_path, "hidden", locked)
    assert hidden["paths"] > 40         # drawn, lettering and all
    assert hidden == normal


def test_an_aligned_dimension_reads_upright_whichever_way_it_is_given():
    """Given right to left, it is measured left to right on the same
    side, so its number is not upside down."""
    from planlens.draw.description import Dimension
    from planlens.draw.sheet import _dim_geometry
    one = _dim_geometry(Dimension(p1=(0, 600), p2=(1000, 0), offset_mm=8,
                                  direction="aligned"), 10)
    other = _dim_geometry(Dimension(p1=(1000, 0), p2=(0, 600), offset_mm=-8,
                                    direction="aligned"), 10)
    assert one.p1 == other.p1 == (0, 600)
    assert one.a == pytest.approx(other.a) and one.b == pytest.approx(other.b)


def test_a_number_too_wide_for_its_dimension_is_set_beyond_p2():
    from planlens.draw.description import Dimension
    from planlens.draw.sheet import _dim_geometry
    wide = _dim_geometry(Dimension(p1=(0, 0), p2=(2000, 0), offset_mm=-8),
                         50)
    assert wide.fits and wide.location is None
    narrow = _dim_geometry(Dimension(p1=(100, 0), p2=(25, 0), offset_mm=8),
                           50)
    assert not narrow.fits and narrow.location[0] < 25      # beyond p2


def test_an_over_long_word_neither_leaves_its_column_nor_moves_the_sheet():
    """One long word in a note or the title used to run past the border,
    and the page, centred on the content, slid the sheet and its stamp off
    it. The page is now the sheet itself, and a long word is broken."""
    from planlens.draw.lettering import text_width, wrap
    assert all(text_width(line, TEXT_H) <= 60.0
               for line in wrap("X" * 290, 60.0, TEXT_H))
    data = general()
    data["notes"] = ["X" * 290]
    data["title_block"]["title"] = "T" * 160
    files = render_sheet(Drawing.from_dict(data))
    page = pymupdf.open(stream=files["pdf"], filetype="pdf")[0]
    # every path but the white page behind the sheet
    rects = [d["rect"] for d in page.get_drawings()
             if d["rect"].width < page.rect.width - 1.0]
    margin = 10.0 / 25.4 * 72.0                 # the border, 10 mm in
    assert min(r.x0 for r in rects) == pytest.approx(margin, abs=1.5)
    assert min(r.y0 for r in rects) == pytest.approx(margin, abs=1.5)
    assert max(r.x1 for r in rects) == pytest.approx(
        page.rect.width - margin, abs=1.5)
    assert max(r.y1 for r in rects) == pytest.approx(
        page.rect.height - margin, abs=1.5)


def test_the_total_number_of_points_is_bounded():
    data = {"bars": [{"kind": "dots", "diameter_mm": 10,
                      "points": [[k, 100 * j] for k in range(5000)]}
                     for j in range(5)]}
    with pytest.raises(DrawingError, match="at most 20000 points"):
        Drawing.from_dict(data)


def test_control_characters_are_dropped_from_text():
    drawing = Drawing.from_dict({"lines": [{"points": [[0, 0], [500, 0]]}],
                                 "notes": ["a\x00b\x07c"]})
    assert drawing.notes == ["a b c"]


def test_dimension_lines_are_the_thinnest_and_the_ground_is_stroked():
    weights = [w for _, _, w, _ in LAYERS.values() if w > 0]
    assert LAYERS["dims"][2] == min(weights)
    assert LAYERS["ground"][2] > LAYERS["dims"][2]
    doc, _ = build_dxf(Drawing.from_dict(wall()))
    ground = [e for e in doc.modelspace()
              if e.dxf.layer == LAYERS["ground"][0]]
    assert len(ground) > 2 + 20         # the two ground lines and strokes
