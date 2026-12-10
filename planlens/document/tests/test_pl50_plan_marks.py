"""PL-50: plan markups (symbols with labels, a legend, lines, arrows,
polylines, polygons, clouds) and placement by survey coordinates through a
frame fitted to control points.

Every sheet here is made up: a blank page with three (or four) crosses drawn
at made-up survey coordinates at 1:1000, so where each mark must land is
known exactly.
"""

import math
import os

import pytest

pymupdf = pytest.importorskip("pymupdf")

from planlens.document import plan_marks  # noqa: E402
from planlens.document.annotations import extract_annotations  # noqa: E402
from planlens.document.frame import to_display_point  # noqa: E402
from planlens.document.markup_writer import write_markups  # noqa: E402

E0, N0 = 500000.0, 4100000.0          # made-up survey origin, metres
S = 72.0 / 0.0254 / 1000.0            # points per metre at 1:1000
CONTROL = [(20.0, 20.0), (100.0, 80.0), (60.0, 110.0)]
CONTROL4 = CONTROL + [(120.0, 30.0)]


def _sheet(path, rotation=0, sx=S, sy=S, control=CONTROL4):
    """A one-page plan with a cross at each control point; returns a
    function giving the displayed page place of a point (metres east and
    north of the made-up origin)."""
    doc = pymupdf.open()
    page = doc.new_page(width=792, height=612)

    def drawn(e, n):
        return (100.0 + e * sx, 560.0 - n * sy)

    for e, n in control:
        x, y = drawn(e, n)
        page.draw_line((x - 4, y), (x + 4, y))
        page.draw_line((x, y - 4), (x, y + 4))
    if rotation:
        page.set_rotation(rotation)
    doc.save(str(path))
    doc.close()

    def shown(e, n):
        with pymupdf.open(str(path)) as d:
            return to_display_point(d[0], *drawn(e, n))
    return shown


def _frame(shown, control=CONTROL, fid="site", **kw):
    cps = []
    for e, n in control:
        x, y = shown(e, n)
        cps.append({"page": 0, "anchor": {"bbox": [x - 2, y - 2, x + 2, y + 2]},
                    "x": E0 + e, "y": N0 + n})
    return dict({"id": fid, "units": "m", "control": cps}, **kw)


def _centre(box):
    return ((box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0)


def _symbol(e, n, **kw):
    return dict({"kind": "symbol", "page": 0, "glyph": "circle-cross",
                 "anchor": {"frame": "site", "x": E0 + e, "y": N0 + n}}, **kw)


@pytest.mark.parametrize("rotation", [0, 90, 270])
@pytest.mark.parametrize("transform", ["similarity", "affine"])
def test_marks_placed_by_frame_land_where_the_grid_says(tmp_path, rotation,
                                                        transform):
    src, out = tmp_path / "plan.pdf", tmp_path / "plan_marked.pdf"
    shown = _sheet(src, rotation=rotation)
    targets = [(35.0, 45.0), (80.0, 25.0), (110.0, 100.0)]
    report = write_markups(
        str(src), str(out), [_symbol(e, n, label=f"B-{i + 1}")
                             for i, (e, n) in enumerate(targets)],
        frames=[_frame(shown, CONTROL4, transform=transform)],
        check_images=False)
    (frame,) = report.frames
    assert frame["status"] == "fitted", frame
    assert frame["max_residual_pt"] < 0.5
    assert frame["scale"] == "1:1000"
    assert report.n_written == 3 and not report.skipped
    for row, (e, n) in zip(report.written, targets):
        assert math.dist(_centre(row.bbox), shown(e, n)) < 1.0
        assert row.anchored_by == "frame:site"


def test_the_north_is_reported_as_the_sheet_shows_it(tmp_path):
    src, out = tmp_path / "plan.pdf", tmp_path / "out.pdf"
    shown = _sheet(src, rotation=90)
    report = write_markups(str(src), str(out), [_symbol(50, 50)],
                           frames=[_frame(shown)], check_images=False)
    north = report.frames[0]["north_on_page_deg"]
    # drawn north-up, the page turned a quarter: north points sideways
    assert min(abs(north - 90.0), abs(north - 270.0)) < 0.5


def test_a_stretched_sheet_needs_an_affine_fit(tmp_path):
    src = tmp_path / "plan.pdf"
    shown = _sheet(src, sx=S, sy=1.3 * S)
    sim = write_markups(str(src), str(tmp_path / "a.pdf"), [_symbol(50, 50)],
                        frames=[_frame(shown, CONTROL4)], check_images=False)
    assert sim.frames[0]["status"] == "refused"
    assert "disagree" in sim.frames[0]["reason"]
    assert sim.n_written == 0 and "not fitted" in sim.skipped[0]["reason"]
    aff = write_markups(str(src), str(tmp_path / "b.pdf"), [_symbol(50, 50)],
                        frames=[_frame(shown, CONTROL4, transform="affine")],
                        check_images=False)
    assert aff.frames[0]["status"] == "fitted"
    assert math.dist(_centre(aff.written[0].bbox), shown(50, 50)) < 1.0


@pytest.mark.parametrize("control,transform,words", [
    (CONTROL[:1], "similarity", "at least 2"),
    (CONTROL[:2], "affine", "at least 3"),
    ([(10.0, 10.0), (50.0, 50.0), (90.0, 90.0)], "affine", "one line"),
])
def test_too_few_or_collinear_control_points_are_refused(tmp_path, control,
                                                         transform, words):
    src = tmp_path / "plan.pdf"
    shown = _sheet(src, control=control)
    report = write_markups(str(src), str(tmp_path / "out.pdf"),
                           [_symbol(50, 50)],
                           frames=[_frame(shown, control,
                                          transform=transform)],
                           check_images=False)
    assert report.frames[0]["status"] == "refused"
    assert words in report.frames[0]["reason"]
    assert report.n_written == 0


def test_a_misread_control_point_stops_the_marks(tmp_path):
    src = tmp_path / "plan.pdf"
    shown = _sheet(src)
    fr = _frame(shown, CONTROL4)
    fr["control"][2]["x"] += 10.0        # 10 m off: about 28 pt
    report = write_markups(str(src), str(tmp_path / "out.pdf"),
                           [_symbol(50, 50)], frames=[fr], check_images=False)
    (frame,) = report.frames
    assert frame["status"] == "refused"
    assert "tolerance" in frame["reason"]
    assert frame["max_residual_pt"] > 5.0
    assert report.n_written == 0


def test_two_control_points_fit_but_say_they_cannot_be_checked(tmp_path):
    src = tmp_path / "plan.pdf"
    shown = _sheet(src)
    report = write_markups(str(src), str(tmp_path / "out.pdf"),
                           [_symbol(50, 50)],
                           frames=[_frame(shown, CONTROL[:2])],
                           check_images=False)
    frame = report.frames[0]
    assert frame["status"] == "fitted"
    assert any("cannot check" in n for n in frame["notes"])


def test_a_control_point_read_off_a_whole_sheet_is_refused(tmp_path):
    src = tmp_path / "plan.pdf"
    shown = _sheet(src)
    fr = _frame(shown)
    fr["control"][0]["anchor"] = {"view": [0, 0, 792, 612],
                                  "image_box": [100, 800, 106, 808]}
    report = write_markups(str(src), str(tmp_path / "out.pdf"),
                           [_symbol(50, 50)], frames=[fr], check_images=False)
    assert report.frames[0]["status"] == "refused"
    assert "Zoom" in report.frames[0]["reason"]


def test_a_point_off_the_sheet_is_skipped_and_said(tmp_path):
    src = tmp_path / "plan.pdf"
    shown = _sheet(src)
    report = write_markups(str(src), str(tmp_path / "out.pdf"),
                           [_symbol(50, 50), _symbol(2000, 50)],
                           frames=[_frame(shown)], check_images=False)
    assert report.n_written == 1
    (skip,) = report.skipped
    assert skip["index"] == 1 and "off the sheet" in skip["reason"]


def test_lon_lat_control_points_are_read_in_degrees(tmp_path):
    src = tmp_path / "plan.pdf"
    lat0, lon0 = 15.0, -23.5            # made up
    r = plan_marks.EARTH_RADIUS_M
    k = math.cos(math.radians(lat0))

    def lonlat(e, n):
        return (lon0 + math.degrees(e / (r * k)), lat0 + math.degrees(n / r))

    shown = _sheet(src)
    cps = []
    for e, n in CONTROL4:
        x, y = shown(e, n)
        lon, lat = lonlat(e, n)
        cps.append({"page": 0, "anchor": {"point": [x, y]},
                    "lon": lon, "lat": lat})
    lon, lat = lonlat(50, 50)
    mark = {"kind": "symbol", "page": 0, "glyph": "triangle",
            "anchor": {"frame": "ll", "lon": lon, "lat": lat}}
    report = write_markups(str(src), str(tmp_path / "out.pdf"), [mark],
                           frames=[{"id": "ll", "units": "deg",
                                    "crs": "made-up", "control": cps}],
                           check_images=False)
    assert report.frames[0]["status"] == "fitted", report.frames
    assert math.dist(_centre(report.written[0].bbox), shown(50, 50)) < 1.0


def _every_kind():
    return [
        {"kind": "symbol", "page": 0, "glyph": g, "fill": i % 2 == 0,
         "point": [150 + 40 * i, 100], "comment": f"{g} made up",
         "label": f"P-{i}", "legend": f"{g} points"}
        for i, g in enumerate(plan_marks.GLYPHS)
    ] + [
        {"kind": "label", "page": 0, "point": [150, 200], "label": "NOTE A",
         "comment": "a free label"},
        {"kind": "line", "page": 0, "points": [[150, 250], [300, 250]],
         "comment": "a line", "color": "blue"},
        {"kind": "arrow", "page": 0, "points": [[150, 280], [300, 300]],
         "comment": "an arrow"},
        {"kind": "polyline", "page": 0,
         "points": [[150, 320], [200, 340], [260, 320]],
         "comment": "a polyline", "width": 2},
        {"kind": "polygon", "page": 0,
         "points": [[350, 250], [450, 250], [400, 320]], "fill": True,
         "comment": "a polygon", "color": "#228B22"},
        {"kind": "cloud", "page": 0, "bbox": [480, 240, 620, 330],
         "comment": "a cloud", "legend": "Area to confirm"},
        {"kind": "legend", "page": 0, "position": "bottom-right"},
    ]


def test_every_new_kind_reads_back_as_written(tmp_path):
    src, out = tmp_path / "plan.pdf", tmp_path / "out.pdf"
    _sheet(src)
    marks = _every_kind()
    report = write_markups(str(src), str(out), marks, author="checker",
                           check_images=False)
    assert report.n_written == len(marks), report.skipped
    with pymupdf.open(str(out)) as doc:
        page = doc[0]
        read, _ = extract_annotations(page, 0)
        by_xref = {m.xref: m for m in read}
        for row in report.written:
            m = by_xref[row.xref]
            assert m.subject == plan_marks.KIND_SUBJECT[row.kind], row.kind
            assert m.page == 0 and m.author == "checker"
            assert m.text == row.comment, row.kind
        kinds = {row.kind: by_xref[row.xref].kind for row in report.written}
        assert kinds["line"] == "Line" and kinds["arrow"] == "Line"
        assert kinds["polyline"] == "PolyLine"
        assert kinds["polygon"] == "Polygon" and kinds["cloud"] == "Polygon"
        assert kinds["label"] == "FreeText" and kinds["legend"] == "Square"
        cloud = next(r for r in report.written if r.kind == "cloud")
        assert doc.xref_get_key(cloud.xref, "BE/S") == ("name", "/C")
        assert doc.xref_get_key(cloud.xref, "IT") == ("name", "/PolygonCloud")
        ap = int(doc.xref_get_key(cloud.xref, "AP/N")[1].split()[0])
        assert not doc.xref_stream(ap).rstrip().endswith(b"s\nQ")
        arrow = next(r for r in report.written if r.kind == "arrow")
        assert "OpenArrow" in doc.xref_get_key(arrow.xref, "LE")[1]
        # a symbol's parts and its label are grouped to it
        cross = next(r for r in report.written
                     if r.kind == "symbol" and "circle-cross" in r.comment)
        grouped = [m for m in read if m.in_reply_to == by_xref[cross.xref].id]
        assert {g.kind for g in grouped} >= {"Ink", "FreeText"}
        for g in grouped:
            assert doc.xref_get_key(g.xref, "RT") == ("name", "/Group")


def test_ten_close_points_get_labels_that_do_not_overlap(tmp_path):
    src, out = tmp_path / "plan.pdf", tmp_path / "out.pdf"
    shown = _sheet(src)
    marks = [_symbol(60 + 2.0 * (i % 4), 60 + 2.0 * (i // 4),
                     label=f"B-{101 + i}") for i in range(10)]
    report = write_markups(str(src), str(out), marks,
                           frames=[_frame(shown, CONTROL4)],
                           check_images=False)
    assert report.n_written == 10
    labels = [r.label_bbox for r in report.written]
    symbols = [r.bbox for r in report.written]

    def overlap(a, b):
        return min(a[2], b[2]) > max(a[0], b[0]) and \
            min(a[3], b[3]) > max(a[1], b[1])

    for i, a in enumerate(labels):
        for b in labels[i + 1:]:
            assert not overlap(a, b), (a, b)
        for s in symbols:
            assert not overlap(a, s), (a, s)
    with pymupdf.open(str(out)) as doc:
        read, _ = extract_annotations(doc[0], 0)
    assert sum(m.subject == "Leader" for m in read) >= 1


def test_the_auto_legend_lists_what_carries_a_legend_text(tmp_path):
    src, out = tmp_path / "plan.pdf", tmp_path / "out.pdf"
    shown = _sheet(src)
    marks = [_symbol(40, 40, fill=True, label="B-1", legend="Existing boring"),
             _symbol(45, 70, fill=True, label="B-2", legend="Existing boring"),
             _symbol(90, 60, color="#C00000", label="B-101",
                     legend="Proposed boring"),
             {"kind": "legend", "page": 0, "entries": "auto"}]
    report = write_markups(str(src), str(out), marks,
                           frames=[_frame(shown)], check_images=False)
    legend = next(r for r in report.written if r.kind == "legend")
    assert "Existing boring; Proposed boring" in legend.comment
    x0, y0, x1, y1 = legend.bbox
    assert 0 <= x0 < x1 <= 792 and 0 <= y0 < y1 <= 612
    for r in report.written:
        if r.kind == "symbol":
            assert not (min(r.bbox[2], x1) > max(r.bbox[0], x0)
                        and min(r.bbox[3], y1) > max(r.bbox[1], y0))


def test_an_auto_legend_with_nothing_to_list_is_skipped_and_said(tmp_path):
    src = tmp_path / "plan.pdf"
    _sheet(src)
    report = write_markups(str(src), str(tmp_path / "out.pdf"),
                           [{"kind": "symbol", "page": 0, "point": [200, 200]},
                            {"kind": "legend", "page": 0}],
                           check_images=False)
    assert report.n_written == 1
    assert "legend text" in report.skipped[0]["reason"]


def test_the_check_image_shows_the_marked_page(tmp_path):
    src, out = tmp_path / "plan.pdf", tmp_path / "out.pdf"
    _sheet(src)
    report = write_markups(str(src), str(out),
                           [{"kind": "symbol", "page": 0,
                             "point": [200, 200], "label": "B-1"}])
    (img,) = report.check_images
    assert img["page"] == 0 and os.path.isfile(img["path"])
    assert max(img["px"]) <= 1600


@pytest.mark.parametrize("mark,words", [
    ({"kind": "symbol", "page": 0, "glyph": "hexagon", "point": [1, 1]},
     "glyph"),
    ({"kind": "symbol", "page": 0, "x": 1.0, "y": 2.0}, "frame"),
    ({"kind": "line", "page": 0, "point": [1, 1]}, "several places"),
    ({"kind": "symbol", "page": 0, "point": [1, 1], "bbox": [0, 0, 2, 2]},
     "give one"),
    ({"kind": "cloud", "page": 0, "points": [[1, 1], [2, 2], [3, 1]],
      "label": "no"}, "comment"),
    ({"kind": "dimension", "page": 0, "points": [[1, 1], [2, 2]],
      "scale": "big"}, "scale"),
    ({"kind": "line", "page": 0, "points": [[1, 1], [2, 2]],
      "scale": "1:100"}, "measurement"),
    ({"kind": "area", "page": 0, "bbox": [0, 0, 9, 9], "offset": 3},
     "dimension's"),
    ({"kind": "dimension", "page": 0, "bbox": [0, 0, 9, 9]},
     "points, not a bbox"),
])
def test_a_malformed_plan_markup_is_refused_before_anything_is_written(
        tmp_path, mark, words):
    src, out = tmp_path / "plan.pdf", tmp_path / "out.pdf"
    _sheet(src)
    with pytest.raises(ValueError) as err:
        write_markups(str(src), str(out), [mark])
    assert words in str(err.value)
    assert not out.exists()


def test_the_review_kinds_still_refuse_a_colour_and_keep_theirs(tmp_path):
    src, out = tmp_path / "plan.pdf", tmp_path / "out.pdf"
    _sheet(src)
    report = write_markups(str(src), str(out), [
        {"kind": "box", "page": 0, "bbox": [100, 100, 150, 150],
         "comment": "made up", "color": "blue"}])
    assert report.n_written == 1 and report.adjusted
    assert not report.frames and not report.check_images


def test_the_toolkit_passes_frames_and_returns_the_fit(tmp_path):
    from planlens.tools import ReviewToolkit
    src = tmp_path / "plan.pdf"
    shown = _sheet(src)
    kit = ReviewToolkit(output_dir=str(tmp_path / "out"))
    try:
        opened = kit.call("open_document", {"source": str(src)})
        out = kit.call("annotate_document", {
            "handle": opened["handle"], "output_path": "plan_marked.pdf",
            "frames": [_frame(shown, CONTROL4)],
            "markups": [_symbol(50, 50, label="B-1", legend="Boring",
                                comment="made up"),
                        {"kind": "legend", "page": 0, "comment": ""}]})
    finally:
        kit.close()
    assert out.get("n_written") == 2, out
    assert out["frames"][0]["status"] == "fitted"
    assert os.path.isfile(out["check_images"][0]["path"])
    assert "LOOK" in out["check_images_note"]


# -- measurements: dimension, polylength, area -------------------------------

SQ = chr(178)


def _measures(out):
    with pymupdf.open(str(out)) as doc:
        read, _ = extract_annotations(doc[0], 0)
    return [m for m in read if m.measure is not None]


def _calibrated(tmp_path, ratio="1:500", magnification=500.0):
    """The sheet with a calibration in the PDF: a /VP viewport over the
    whole page, as a viewer that calibrates a sheet writes it."""
    src, cal = tmp_path / "plan.pdf", tmp_path / "calibrated.pdf"
    _sheet(src)
    per_pt = magnification * 0.0254 / 72.0
    with pymupdf.open(str(src)) as doc:
        doc.xref_set_key(doc[0].xref, "VP", (
            "[<</Type/Viewport/BBox[0 0 792 612]/Measure<</Type/Measure"
            f"/Subtype/RL/R({ratio})/X[<</U(m)/C {per_pt:.10g}>>]"
            "/D[<</U(m)/C 1>>]/A[<</U(sq m)/C 1>>]>>>>]"))
        doc.save(str(cal))
    return cal


@pytest.mark.parametrize("rotation", [0, 90])
def test_a_dimension_placed_by_frame_states_the_survey_distance(tmp_path,
                                                                rotation):
    src, out = tmp_path / "plan.pdf", tmp_path / "out.pdf"
    shown = _sheet(src, rotation=rotation)
    report = write_markups(str(src), str(out), [
        {"kind": "dimension", "page": 0, "frame": "site",
         "points": [[E0 + 20, N0 + 20], [E0 + 100, N0 + 80]],
         "comment": "made up", "offset": 10}],
        frames=[_frame(shown, CONTROL4)], check_images=False)
    (row,) = report.written
    assert row.measure["value"] == pytest.approx(100.0, abs=1e-6)
    assert row.measure["text"] == "100.00 m"
    assert row.measure["scale_from"] == "frame:site"
    assert row.measure["scale"] == "1:1000"
    assert row.comment == "100.00 m; made up"
    (read,) = _measures(out)
    assert read.subject == "Length Measurement"
    assert read.measure.stated.value == pytest.approx(100.0)
    assert read.measure.derived.value == pytest.approx(100.0, rel=1e-4)
    with pymupdf.open(str(out)) as doc:
        assert doc.xref_get_key(row.xref, "IT") == ("name", "/LineDimension")
        assert doc.xref_get_key(row.xref, "Cap") == ("bool", "true")
        assert doc.xref_get_key(row.xref, "LL") == ("int", "10")


def test_page_points_are_measured_through_the_page_frame(tmp_path):
    src, out = tmp_path / "plan.pdf", tmp_path / "out.pdf"
    shown = _sheet(src, sx=S, sy=1.3 * S)
    a, b = shown(30, 40), shown(30, 100)
    report = write_markups(str(src), str(out), [
        {"kind": "dimension", "page": 0, "points": [list(a), list(b)]}],
        frames=[_frame(shown, CONTROL4, transform="affine")],
        check_images=False)
    # the sheet is stretched north-south: the fit, not the page length,
    # says these two places are 60 m apart
    assert report.written[0].measure["value"] == pytest.approx(60.0,
                                                               rel=1e-4)


def test_a_scale_as_printed_measures_a_path_and_an_area(tmp_path):
    src, out = tmp_path / "plan.pdf", tmp_path / "out.pdf"
    _sheet(src)
    report = write_markups(str(src), str(out), [
        {"kind": "polylength", "page": 0,
         "points": [[100, 100], [172, 100], [172, 172]],
         "scale": "1 in = 20 ft"},
        {"kind": "area", "page": 0, "bbox": [450, 300, 522, 372],
         "scale": "1:1000"},
        {"kind": "area", "page": 0, "bbox": [450, 400, 522, 472],
         "scale": "1:1000", "units": "ft", "fill": False}],
        check_images=False)
    path, area, area_ft = (r.measure for r in report.written)
    assert path["text"] == "40.00 ft"            # two inches at 1 in = 20 ft
    assert area["value"] == pytest.approx(645.16)    # a 25.4 m square
    assert area["unit"] == "m" + SQ
    assert area_ft["unit"] == "ft" + SQ
    assert area_ft["value"] == pytest.approx(645.16 / 0.3048 ** 2)
    assert all(r.label == r.measure["text"] for r in report.written)
    read = _measures(out)
    assert [m.subject for m in read] == ["Polylength Measurement",
                                         "Area Measurement",
                                         "Area Measurement"]
    assert read[0].measure.derived.value == pytest.approx(40.0, rel=1e-4)
    assert read[1].measure.derived_area.value == pytest.approx(645.16,
                                                               rel=1e-4)


def test_a_sheet_calibrated_in_the_pdf_is_measured_by_its_own_scale(
        tmp_path):
    src = _calibrated(tmp_path)
    report = write_markups(str(src), str(tmp_path / "out.pdf"), [
        {"kind": "dimension", "page": 0, "points": [[100, 300], [172, 300]]}],
        check_images=False)
    m = report.written[0].measure
    assert m["value"] == pytest.approx(12.7)          # an inch at 1:500
    assert m["scale_from"] == "viewport" and m["scale"] == "1:500"
    assert "notes" not in m


def test_two_scales_that_disagree_are_said(tmp_path):
    src = _calibrated(tmp_path)
    report = write_markups(str(src), str(tmp_path / "out.pdf"), [
        {"kind": "dimension", "page": 0, "points": [[100, 300], [172, 300]],
         "scale": "1:1000"}], check_images=False)
    m = report.written[0].measure
    assert m["value"] == pytest.approx(25.4)
    assert m["scale_from"] == "scale 1:1000"
    assert "viewport gives 1:500" in m["notes"][0]
    assert "differ" in m["notes"][0]


def test_a_measurement_with_no_scale_is_skipped_and_said(tmp_path):
    src = tmp_path / "plan.pdf"
    _sheet(src)
    report = write_markups(str(src), str(tmp_path / "out.pdf"), [
        {"kind": "dimension", "page": 0, "points": [[100, 300], [172, 300]]}],
        check_images=False)
    assert report.n_written == 0
    assert "no scale" in report.skipped[0]["reason"]


# -- PL-51: rows in spec order, and a preview --------------------------------

def test_rows_come_back_in_the_order_the_specs_were_given(tmp_path):
    src, out = tmp_path / "plan.pdf", tmp_path / "out.pdf"
    _sheet(src)
    report = write_markups(str(src), str(out), [
        {"kind": "legend", "page": 0, "entries": [
            {"glyph": "circle", "text": "Boring"}]},
        {"kind": "symbol", "page": 0, "point": [200, 200]},
        {"kind": "box", "page": 0, "bbox": [300, 300, 340, 330],
         "comment": "made up"}], check_images=False)
    assert [r.kind for r in report.written] == ["legend", "symbol", "box"]
    assert [r.index for r in report.written] == [0, 1, 2]


def test_the_toolkit_previews_without_writing(tmp_path):
    from planlens.tools import ReviewToolkit
    src = tmp_path / "plan.pdf"
    _sheet(src)
    folder = tmp_path / "out"
    kit = ReviewToolkit(output_dir=str(folder))
    try:
        opened = kit.call("open_document", {"source": str(src)})
        out = kit.call("annotate_document", {
            "handle": opened["handle"], "output_path": "plan_marked.pdf",
            "preview": True,
            "markups": [{"kind": "symbol", "page": 0, "point": [200, 200],
                         "label": "B-1", "comment": "made up"}]})
    finally:
        kit.close()
    assert out.get("preview") is True, out
    assert "output_path" not in out
    assert os.path.isfile(out["check_images"][0]["path"])
    assert not (folder / "plan_marked.pdf").exists()
    assert not list(folder.glob("*_preview_*.pdf"))
