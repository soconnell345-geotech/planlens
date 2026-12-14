"""A sheet that writes a scale per view (BACKLOG PL-47 (1)): a distance is
converted with the scale of the view it is measured in, and a scale note
in another language is read. Made-up sheets, made-up words."""

import pytest

pymupdf = pytest.importorskip("pymupdf")

from planlens.document import open_document  # noqa: E402
from planlens.document.measuring import measure  # noqa: E402
from planlens.document.scale import has_scale_word, parse_ratio  # noqa: E402


def _sheet(path, views, title_above=False):
    """A made-up 17 x 11 sheet: a border, a title block and ``views``, each
    ``(x0, y0, w, h, scale, title)``, framed and hatched, with a 72 pt line
    in its middle and its title (and scale) under it, or over it."""
    doc = pymupdf.open()
    page = doc.new_page(width=1224, height=792)
    page.draw_rect(pymupdf.Rect(18, 18, 1206, 774), width=1.5)
    page.draw_rect(pymupdf.Rect(1000, 18, 1206, 774), width=1)
    page.insert_text((1010, 700), "SHEET Q-501", fontsize=10)
    ends = []
    for x0, y0, w, h, scale, title in views:
        page.draw_rect(pymupdf.Rect(x0, y0, x0 + w, y0 + h), width=0.8)
        for k in range(6):
            y = y0 + 10 + 12 * k
            page.draw_line((x0 + 10, y), (x0 + w - 10, y), width=0.2)
        ym = y0 + h / 2
        page.draw_line((x0 + 20, ym), (x0 + 92, ym), width=0.6)
        ty = y0 - 30 if title_above else y0 + h + 22
        page.draw_circle((x0 + 12, ty + 2), 11, width=0.8)
        page.insert_text((x0 + 30, ty), title, fontsize=9)
        page.insert_text((x0 + 30, ty + 13), scale, fontsize=7)
        ends.append(([x0 + 18, ym - 2, x0 + 22, ym + 2],
                     [x0 + 90, ym - 2, x0 + 94, ym + 2]))
    doc.save(str(path))
    return ends


def _feet(doc, a, b, **kw):
    got = measure(doc, 0, a, kind="distance", to=b, **kw)
    return got, got["value"]["distance"]


def test_each_view_is_measured_at_its_own_scale(tmp_path):
    path = tmp_path / "details.pdf"
    ends = _sheet(path, [
        (60, 80, 380, 300, 'SCALE: 1/4" = 1\'-0"', "DETAIL 1"),
        (520, 80, 380, 300, 'SCALE: 1/2" = 1\'-0"', "DETAIL 2")])
    with open_document(str(path)) as doc:
        one, d1 = _feet(doc, *ends[0])
        two, d2 = _feet(doc, *ends[1])
    # 72 pt is one inch of paper: 4 ft at 1/4" = 1'-0", 2 ft at 1/2"
    assert d1 == pytest.approx(4.0, abs=0.05)
    assert d2 == pytest.approx(2.0, abs=0.05)
    assert "1/2" in two["view"]["note"] and "1/4" in one["view"]["note"]


def test_a_title_over_its_view_and_a_grid_of_views(tmp_path):
    path = tmp_path / "grid.pdf"
    ends = _sheet(path, [
        (60, 90, 380, 220, 'SCALE: 1/4" = 1\'-0"', "DETAIL 1"),
        (520, 90, 380, 220, 'SCALE: 1/2" = 1\'-0"', "DETAIL 2"),
        (60, 440, 380, 220, 'SCALE: 1" = 1\'-0"', "DETAIL 3"),
        (520, 440, 380, 220, 'SCALE: 1/4" = 1\'-0"', "DETAIL 4")],
        title_above=True)
    with open_document(str(path)) as doc:
        got = [_feet(doc, *e)[1] for e in ends]
    assert got == pytest.approx([4.0, 2.0, 1.0, 4.0], abs=0.05)


def test_a_distance_across_two_views_keeps_the_primary_and_says_so(
        tmp_path):
    path = tmp_path / "across.pdf"
    ends = _sheet(path, [
        (60, 80, 380, 300, 'SCALE: 1/4" = 1\'-0"', "DETAIL 1"),
        (520, 80, 380, 300, 'SCALE: 1/2" = 1\'-0"', "DETAIL 2")])
    with open_document(str(path)) as doc:
        got = measure(doc, 0, ends[0][0], kind="distance", to=ends[1][1])
        named = measure(doc, 0, ends[1][0], kind="distance", to=ends[1][1],
                        scale=got["scale"]["id"])
    assert "view" not in got
    assert any("in none of the views" in w for w in got["warnings"])
    # a scale named by the caller is used as named
    assert named["scale"]["id"] == got["scale"]["id"]
    assert named["value"]["distance"] == pytest.approx(4.0, abs=0.05)


def test_the_listing_gives_each_written_scale_its_view(tmp_path):
    path = tmp_path / "listing.pdf"
    _sheet(path, [
        (60, 80, 380, 300, "SCALE 1:50", "SECTION A"),
        (520, 80, 380, 300, "SCALE 1:20", "SECTION B")])
    with open_document(str(path)) as doc:
        listed = measure(doc, 0)
    plan = next(f for f in listed["scales"]["frames"] if f["kind"] == "plan")
    views = {s["found_by"]["note"]: s["found_by"]["view"]
             for s in plan["scales"]}
    assert set(views) == {"SCALE 1:50", "SCALE 1:20"}
    assert views["SCALE 1:50"][2] < 450 < views["SCALE 1:20"][0]
    assert any("each in a view's title" in w for w in plan["warnings"])
    assert not any("re-plotted" in w for w in plan["warnings"])


def test_one_scale_on_a_sheet_ties_no_views(tmp_path):
    path = tmp_path / "one.pdf"
    ends = _sheet(path, [
        (60, 80, 380, 300, "SCALE 1:50", "SECTION A"),
        (520, 80, 380, 300, "SCALE 1:50", "SECTION B")])
    with open_document(str(path)) as doc:
        got, d = _feet(doc, *ends[1])
        listed = measure(doc, 0)
    plan = next(f for f in listed["scales"]["frames"] if f["kind"] == "plan")
    assert "views" not in (plan.get("found_by") or {})
    assert "view" not in got
    assert d == pytest.approx(72 / 72 * 0.0254 * 50, abs=0.01)


@pytest.mark.parametrize("note, ratio", [
    ("E= 1 : 100", 100.0), ("ESCALA 1:50", 50.0), ("ESC. 1:20", 20.0),
    ("Échelle : 1:50", 50.0), ("Maßstab 1:200", 200.0), ("M 1:100", 100.0),
    ("SKALA 1:25", 25.0), ("schaal 1:10", 10.0), ("Scala 1:5", 5.0),
])
def test_a_scale_note_in_another_language_is_read(note, ratio):
    assert has_scale_word(note)
    got = parse_ratio(note)
    assert got is not None and got[2] / got[0] == pytest.approx(ratio)


@pytest.mark.parametrize("text", [
    "E = 200 GPa", "M12 bolts", "Mortar 1:3", "EXCAVATE 1:2",
    "Escalante 1:2", "1:100"])
def test_other_text_is_not_a_scale_note(text):
    assert not has_scale_word(text)


def test_views_titled_in_spanish_are_measured_each_at_its_scale(tmp_path):
    path = tmp_path / "es.pdf"
    ends = _sheet(path, [
        (60, 80, 380, 300, "E= 1 : 100", "PLANTA"),
        (520, 80, 380, 300, "E= 1 : 20", "DETALLE")])
    with open_document(str(path)) as doc:
        _one, d1 = _feet(doc, *ends[0])
        _two, d2 = _feet(doc, *ends[1])
    # one inch of paper: 2.54 m at 1:100, 0.508 m at 1:20 (in metres:
    # a ratio states no unit)
    assert d1 == pytest.approx(2.54, abs=0.03)
    assert d2 == pytest.approx(0.508, abs=0.01)
