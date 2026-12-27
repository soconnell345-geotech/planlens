"""BACKLOG PL-53 in the host layer: drawing a new sheet, for a host that asks.

``draw_dxf_sheet`` is offered only to a host built with
``ReviewHost(toolkit_options={"draw_sheets": ...})``, after every other
group; every other host is offered, specified and answered what it was.
Every value here is made up."""

import json
import os

import pytest

pymupdf = pytest.importorskip("pymupdf")

from planlens import review  # noqa: E402
from planlens.review import specs  # noqa: E402
from planlens.review.tests.conftest import make_tools  # noqa: E402

TOOL = "draw_dxf_sheet"
FOOTING = {
    "outlines": [{"points": [[0, 0], [2000, 0], [2000, 400], [0, 400]],
                  "layer": "concrete", "hatch": "concrete"}],
    "dimensions": [{"p1": [0, 0], "p2": [2000, 0], "offset_mm": -8}],
    "title_block": {"title": "Footing", "project": "Test", "drawn_by": "XY",
                    "date": "2026-01-01"}}


def _tools(folder, option=True):
    return make_tools(None, str(folder), toolkit_options={
        "draw_sheets": option})


def _call(tools, **kwargs):
    return json.loads(tools[TOOL].invoke(kwargs))


def _files(folder):
    return sorted(p for p in os.listdir(folder)
                  if os.path.isfile(os.path.join(folder, p)))


def test_a_host_that_did_not_ask_is_offered_and_specified_what_it_was():
    assert specs.DRAW_SHEET_TOOLS == (TOOL,)
    assert TOOL not in (specs.HOST_TOOLS + specs.SHEET_TOOLS
                        + specs.PLAN_TOOLS + specs.DRAWING_TOOLS)
    for look in (False, True):
        for more in ({}, {"sheet_tools": True}, {"plan_tools": True},
                     {"drawing_tools": True}, {"plan_marks": True}):
            for style in ("plain", "openai"):
                plain = specs.host_specs(style, look=look, **more)
                asked = specs.host_specs(style, look=look, draw_sheets=True,
                                         **more)
                assert asked[:-1] == plain and len(asked) == len(plain) + 1
    for option in (None, False):
        tools = make_tools(None, None, toolkit_options={
            "draw_sheets": option})
        assert TOOL not in tools
        assert json.loads(review.call(TOOL, {"drawing": FOOTING}))[
            "error"] == f"unknown tool '{TOOL}'"


def test_the_spec_shows_the_description_and_sends_plans_to_the_markups():
    spec = specs.host_specs(draw_sheets=True)[-1]
    assert spec["name"] == TOOL
    assert "annotate_document" in spec["description"]
    schema = spec["input_schema"]
    json.dumps(schema)
    assert schema["required"] == ["drawing"]
    assert set(schema["properties"]) == {"drawing", "output_path", "preview"}
    drawing = schema["properties"]["drawing"]
    assert drawing["additionalProperties"] is False
    assert "default" not in drawing
    assert schema["properties"]["preview"]["default"] is False


def test_the_sheet_goes_into_the_working_folder_with_the_hosts_stamp(tmp_path):
    tools = _tools(tmp_path, {"stamp": "CALCULATION SKETCH", "sheet": "a3"})
    got = _call(tools, drawing=FOOTING, output_path="footing.dxf")
    assert "error" not in got, got
    assert _files(tmp_path) == ["footing.dxf", "footing.pdf", "footing.png"]
    assert got["stamp"] == "CALCULATION SKETCH" and got["sheet"] == "a3"
    assert all(c["passed"] for c in got["checks"])
    assert set(got["checks"][0]) == {"name", "passed", "detail"}
    assert "LOOK" in got["note"]
    # a folder of the conversation's own is kept, never out of it, never
    # over a file already there
    sub = tmp_path / "sheets"
    again = _call(tools, drawing=FOOTING, output_path="sheets/footing.dxf")
    assert "error" not in again, again
    assert _files(sub) == ["footing.dxf", "footing.pdf", "footing.png"]
    up = _call(tools, drawing=FOOTING, output_path="../../footing.dxf")
    assert "error" not in up, up
    assert not (tmp_path.parent / "footing.dxf").exists()
    assert not (tmp_path.parent.parent / "footing.dxf").exists()
    assert _files(tmp_path)[:2] == ["footing (2).dxf", "footing (2).pdf"]
    assert len(_files(tmp_path)) == 6


def test_an_absolute_path_elsewhere_keeps_only_its_name(tmp_path):
    here, there = tmp_path / "here", tmp_path / "there"
    here.mkdir()
    there.mkdir()
    got = _call(_tools(here), drawing=FOOTING,
                output_path=str(there / "f.dxf"))
    assert "error" not in got, got
    assert _files(here) == ["f.dxf", "f.pdf", "f.png"]
    assert _files(there) == []


def test_a_preview_leaves_no_file_among_the_users(tmp_path):
    tools = _tools(tmp_path)
    got = _call(tools, drawing=FOOTING, output_path="footing.dxf",
                preview=True)
    assert got["preview"] is True and "dxf_path" not in got
    assert {c["name"] for c in got["checks"]} >= {"read_back", "labels"}
    assert _files(tmp_path) == []
    assert _files(tmp_path / ".scratch") == ["footing_preview.png"]


def test_a_description_sent_as_text_is_read_and_a_wrong_one_is_explained(
        tmp_path):
    tools = _tools(tmp_path)
    assert "error" not in _call(tools, drawing=json.dumps(FOOTING))
    assert _files(tmp_path)[0].startswith("drawing.")
    for drawing, says in (("not json", "not JSON"),
                          ({"outline": []}, "outline"),
                          ([1], "expected an object"),
                          ({**FOOTING, "sheet": {"scale": 1}},
                           "largest standard scale")):
        got = _call(tools, drawing=drawing, output_path="bad.dxf")
        assert says in got["error"], got
    assert not [f for f in _files(tmp_path) if f.startswith("bad")]
    assert "takes no argument" in json.loads(tools[TOOL].invoke(
        {"drawing": FOOTING, "stamp": "none"}))["error"]


def test_a_hosts_wrong_setting_is_its_own_error_not_a_crash(tmp_path):
    got = _call(_tools(tmp_path, {"stamp": ""}), drawing=FOOTING)
    assert "stamp" in got["error"]
    assert _files(tmp_path) == []


def test_the_other_tools_still_open_with_the_option_on(tmp_path):
    """The option is this layer's: the toolkit is built without it."""
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "A made-up page")
    tools = make_tools(None, str(tmp_path), {"a.pdf": doc.tobytes()},
                       toolkit_options={"draw_sheets": {"sheet": "a4"}})
    got = json.loads(tools["open_document"].invoke({"source": "a.pdf"}))
    assert "error" not in got, got
