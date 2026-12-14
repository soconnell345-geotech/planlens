"""Audit of how planlens reads a report (2026-11-18): exact search and the
punctuation a word processor sets.

A report written in a word processor prints "contractor’s" (a curly
apostrophe), “quoted” words and "−1.2" (a minus sign); a reader
types "contractor's", "quoted" and "-1.2". The search said "not found" for
words that are on the page.
"""

import pytest

pymupdf = pytest.importorskip("pymupdf")

from planlens.document import open_document  # noqa: E402
from planlens.document.search_text import fold  # noqa: E402

LINES = [
    "The contractor’s schedule shows the ‘final’ lift.",
    "The “drainage blanket” is placed first.",
    "Elevation change is −1.2 ft at boring QX-2; range 2–4 ft.",
]


@pytest.fixture(scope="module")
def doc():
    pdf = pymupdf.open()
    page = pdf.new_page(width=612, height=792)
    writer = pymupdf.TextWriter(page.rect)
    font = pymupdf.Font("helv")
    for i, line in enumerate(LINES):
        writer.append((72, 100 + 14 * i), line, font=font, fontsize=11)
    writer.write_text(page)
    data = pdf.tobytes()
    pdf.close()
    d = open_document(data, name="made-up-report")
    yield d
    d.close()


def test_the_page_holds_the_typeset_punctuation(doc):
    assert [ln.text for ln in doc.page(0).lines] == LINES


@pytest.mark.parametrize("typed, on_the_page", [
    ("contractor's schedule", "contractor’s schedule"),
    ("'final'", "‘final’"),
    ('"drainage blanket"', "“drainage blanket”"),
    ("-1.2 ft", "−1.2 ft"),
    ("2-4 ft", "2–4 ft"),
])
def test_a_plainly_typed_search_finds_the_typeset_text(doc, typed,
                                                       on_the_page):
    out = doc.search(typed)
    assert out["n_hits"] == 1, out
    assert out["hits"][0]["match"] == on_the_page


def test_the_typeset_form_still_finds_itself(doc):
    assert doc.search("contractor’s")["n_hits"] == 1


def test_folding_maps_back_to_the_page_characters():
    text = "the contractor’s"
    folded = fold(text)
    assert folded.text == "the contractor's"
    i = folded.text.index("'")
    assert text[slice(*folded.span(i, i + 1))] == "’"


# -- PL-46 (1): a page number printed alone in the footer ---------------------

def _numbered_report(numbers):
    pdf = pymupdf.open()
    font = pymupdf.Font("helv")
    for n in numbers:
        page = pdf.new_page(width=612, height=792)
        writer = pymupdf.TextWriter(page.rect)
        writer.append((72, 40), "Zorvex Ridge Report - Project 4471",
                      font=font, fontsize=8)
        for i in range(20):
            writer.append((72, 100 + 14 * i),
                          f"Line {i} of the narrative about blorite fill.",
                          font=font, fontsize=10)
        writer.append((72, 762), "Quillfen Associates", font=font,
                      fontsize=8)
        if n:
            writer.append((300, 762), n, font=font, fontsize=9)
        writer.write_text(page)
    data = pdf.tobytes()
    pdf.close()
    return open_document(data, name="made-up-numbered-report")


def test_a_bare_number_in_the_footer_is_the_printed_page():
    d = _numbered_report(["1", "2", "- 3 -"])
    try:
        assert [d.summary(i).printed_page for i in range(3)] == [1, 2, 3]
        assert d.summary(1).evidence.get("printed_page_alone") is True
        assert d.segments()[0].get("printed_pages") == "1-3"
    finally:
        d.close()


def test_a_number_alone_counts_only_in_sequence_with_a_neighbour():
    # a cover with none, then 2 and 3; a stray 7 between unnumbered pages;
    # read in any order
    d = _numbered_report(["", "2", "3", "", "7", ""])
    try:
        assert d.summary(4).printed_page is None
        assert [d.summary(i).printed_page for i in range(6)] == [
            None, 2, 3, None, None, None]
    finally:
        d.close()


def test_a_single_page_number_alone_is_not_read():
    d = _numbered_report(["4"])
    try:
        assert d.summary(0).printed_page is None
    finally:
        d.close()


def test_a_year_or_a_letter_number_is_not_read_as_one():
    d = _numbered_report(["2026", "A-1", "ii"])
    try:
        assert [d.summary(i).printed_page for i in range(3)] == [None] * 3
    finally:
        d.close()


# -- PL-46 (4): a number's grouping comma -------------------------------------

def test_a_grouping_comma_is_folded_both_ways():
    assert fold("1,250 kips").text == "1250 kips"
    assert fold("1,250,000 lb").text == "1250000 lb"
    assert fold("1,2500 and 3,45 and (2, 100)").text == (
        "1,2500 and 3,45 and (2, 100)")
    f = fold("Load 1,250 kips")
    start = f.text.index("1250 kips")
    assert f.span(start, start + len("1250 kips")) == (5, 15)


def test_a_search_finds_a_number_written_either_way():
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "The pile capacity is 1,250 kips at Zorvex.")
    page.insert_text((72, 100), "The wall load is 3400 kN.")
    data = pdf.tobytes()
    pdf.close()
    d = open_document(data, name="made-up-numbers")
    try:
        (hit,) = d.search("1250 kips")["hits"]
        assert hit["match"] == "1,250 kips"
        (hit,) = d.search("3,400 kN")["hits"]
        assert hit["match"] == "3400 kN"
        # a regular expression is matched as written: one that names the
        # comma still finds it
        (hit,) = d.search(r"\d,\d{3} kips", regex=True)["hits"]
        assert hit["match"] == "1,250 kips"
        assert d.search("1250 kips", regex=True)["n_hits"] == 0
    finally:
        d.close()


# -- PL-46 (2): a page label printed alone ("5-12", "A-3", "iv") --------------

def test_chapter_appendix_and_roman_labels_in_sequence_are_read():
    d = _numbered_report(["ii", "iii", "iv", "3-7", "3-8", "A - 1", "A - 2"])
    try:
        rows = d.page_map()
        assert [r.printed_label for r in rows] == [
            "ii", "iii", "iv", "3-7", "3-8", "A-1", "A-2"]
        assert all(r.printed_page is None for r in rows)
        assert rows[3].to_dict()["printed_label"] == "3-7"
    finally:
        d.close()


def test_a_label_out_of_sequence_or_not_a_label_is_not_read():
    d = _numbered_report(["3-7", "5-2", "iiii", "vi", "2026-12", "B-4"])
    try:
        assert [r.printed_label for r in d.page_map()] == [None] * 6
    finally:
        d.close()


def test_label_follows():
    from planlens.document.structure import label_follows, label_page_number
    assert label_follows("5-12", "5-13", 1)
    assert label_follows("5-13", "5-12", -1)
    assert not label_follows("5-12", "6-13", 1)
    assert label_follows("ix", "x", 1)
    assert label_page_number(["Page 3 of 9", "iv"]) is None
    assert label_page_number(["A-101"], is_sheet=True) is None
    assert label_page_number(["SHEET C-2"]) is None
