"""A garbled text layer is not handed on as text (app BACKLOG PL-46 (6)).
Every page is made up; odd characters are built with chr()."""

import pytest

pymupdf = pytest.importorskip("pymupdf")

from planlens.document import open_document  # noqa: E402
from planlens.document.structure import garbled  # noqa: E402


def _s(*codes):
    return "".join(map(chr, codes))


#: "Ã¢â‚¬ ¿¿¿ Ã©Ã¨ ": UTF-8 read as Windows-1252, and a broken encoder's ¿.
JUNK = _s(0xC3, 0xA2, 0xE2, 0x201A, 0xAC, 0x20, 0xBF, 0xBF, 0xBF, 0x20,
          0xC3, 0xA9, 0xC3, 0xA8, 0x20)
#: "¿Qué pasó con el muro de Zorvex? Sí, señor."
SPANISH = (_s(0xBF) + "Qu" + _s(0xE9) + " pas" + _s(0xF3)
           + " con el muro de Zorvex? S" + _s(0xED) + ", se" + _s(0xF1)
           + "or.")
#: "The contractorâ€™s wall": one mis-encoded apostrophe.
STRAY = "The contractor" + _s(0xE2, 0x20AC, 0x2122) + "s wall at Blorite."


def _one_page(lines):
    pdf = pymupdf.open()
    page = pdf.new_page()
    for i, text in enumerate(lines):
        page.insert_text((72, 72 + 16 * i), text)
    data = pdf.tobytes()
    pdf.close()
    return open_document(data, name="made-up-page")


def test_the_measure():
    frac, bad = garbled(JUNK * 4)
    assert frac >= 0.9 and bad >= 40
    assert garbled(SPANISH * 8) == (0.0, 0)
    assert garbled(STRAY)[1] == 3


def test_a_layer_of_mojibake_is_not_handed_on_as_text():
    d = _one_page([JUNK * 4 for _ in range(6)])
    try:
        s = d.summary(0)
        assert s.evidence.get("text_unreliable") is True
        assert s.evidence.get("needs_ocr") is True
        assert s.evidence.get("text_garbled", 0) >= 0.3
    finally:
        d.close()


def test_spanish_and_a_stray_mis_encoded_quote_stay_text():
    d = _one_page([SPANISH] * 8 + [STRAY])
    try:
        s = d.summary(0)
        assert not s.evidence.get("text_unreliable")
        assert "text_garbled" not in s.evidence
    finally:
        d.close()
