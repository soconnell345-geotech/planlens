"""PL-48: a decimal comma (``24,50 m²``) read whole, when the caller says so.

Every value is invented. The forms are the ones a user's report named: a
label with ``=``, a bare length, and a dot used as the thousands separator.
"""

import pytest

from planlens.document.quantities import DECIMAL_MARKS, scan_text

pymupdf = pytest.importorskip("pymupdf")
from planlens.document import open_document  # noqa: E402


def _one(text, **kw):
    found = scan_text(text, **kw)
    assert len(found) == 1, [m.to_dict() for m in found]
    return found[0]


@pytest.mark.parametrize("text, value, units", [
    ("A=12,30 m²", 12.3, "m^2"),
    ("h=3,40 m", 3.4, "m"),
    ("2.345,60 m²", 2345.6, "m^2"),
    ("1,250 m", 1.25, "m"),
    ("1.250 m", 1250.0, "m"),
])
def test_a_decimal_comma_is_read_whole(text, value, units):
    men = _one(text, decimal=",")
    assert men.value == pytest.approx(value)
    assert men.units == units
    assert men.note is None


def test_the_text_is_as_printed_after_the_swap():
    men = _one("Slab area 2.345,60 m² net", decimal=",")
    assert men.text == "2.345,60 m²"
    assert "Slab area 2.345,60 m² net"[men.span[0]:men.span[1]] == men.text


@pytest.mark.parametrize("text", ["A=12,30 m²", "h=3,40 m", "2.345,60 m²"])
def test_the_default_reading_says_when_a_comma_was_split(text):
    men = scan_text(text)[-1]
    assert men.note and 'decimal=","' in men.note
    assert "note" in men.to_dict()


@pytest.mark.parametrize("text, value", [
    ("1,250 m", 1250.0),
    ("12.30 m", 12.3),
    ("3 m, 4 m", 3.0),
])
def test_the_default_reading_is_unchanged_where_nothing_is_split(text, value):
    men = scan_text(text)[0]
    assert men.value == pytest.approx(value)
    assert men.note is None
    assert "note" not in men.to_dict()


def test_a_dot_split_under_the_comma_mark_says_so():
    men = scan_text("A=12.30 m²", decimal=",")[-1]
    assert men.note and 'decimal="."' in men.note and '"12.30"' in men.note
    assert men.text == "30 m²"


def test_an_unknown_mark_is_refused():
    assert DECIMAL_MARKS == (".", ",")
    with pytest.raises(ValueError):
        scan_text("12 m", decimal=";")


@pytest.fixture(scope="module")
def comma_pdf():
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    page.insert_textbox(pymupdf.Rect(72, 90, 540, 300),
                        "Wall height h=3,40 m.\nSpan 12,75 m between grids.",
                        fontsize=11, fontname="helv")
    out = doc.tobytes()
    doc.close()
    return out


def test_document_quantities_takes_the_mark(comma_pdf):
    with open_document(comma_pdf, name="comma") as doc:
        values = sorted(m.value for m in doc.quantities(decimal=","))
        assert values == pytest.approx([3.4, 12.75])
        flagged = [m for m in doc.quantities() if m.note]
        assert len(flagged) == 2
        with pytest.raises(ValueError):
            doc.quantities(decimal=";")
