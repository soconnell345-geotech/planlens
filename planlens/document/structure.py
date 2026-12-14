"""Document structure from what the pages themselves print.

A stapled submittal is several documents: a transmittal, a review letter, a
drawing set, a calculation package with a report nested inside it, appendices.
Nobody wrote a table of contents for the stapled whole, but every constituent
carries its own running header or footer and its own printed page numbers —
and those change exactly where one document ends and the next begins. This
module reads them:

- the **header** and **footer** bands of each page (top and bottom 8%);
- the **printed page number** ("Page 15 of 300", "Page 7") found there,
  the **sheet number** ("SHEET NO. S-201A") read in the title-block bands
  by the sheet index's rules for one sheet, and the **sheet count**
  ("SHEET 1 OF 7"), which is never the sheet number;
- **divider pages** — a cover or tab whose heading says APPENDIX, ATTACHMENT,
  ITEM, SECTION, CONTENTS, ...;
- **duplicates** — a page whose words repeat an earlier page's and whose
  picture is the same (or, where it has too few words of its own to say, the
  same picture alone: :mod:`planlens.document.imagehash`);
- and from these, **segments**: runs of consecutive pages that share a running
  header/footer and numbering, split at dividers, at a change of page size or
  between drawing sheets and everything else, and where the printed page
  number restarts at 1 (a nested document).

Measured on a real 260-page submittal, the footers alone separate the drawing
set, the checked calculation package (its stamp counts 1-245) and the
narrative report embedded in it (its own "Page 1-13").
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from typing import Any, Dict, List, Optional, Sequence, Tuple

from planlens.document.model import PageSummary, TextLine

#: Fraction of the page height that counts as the header / footer band.
BAND_FRACTION = 0.08

#: Longest header / footer text kept on a summary.
BAND_MAX_CHARS = 120

_PAGE_OF = re.compile(r"\bpage\s+(\d{1,4})(?:\s+of\s+(\d{1,4}))?\b", re.I)
#: A page number printed alone in the header or footer ("7", "- 7 -"), the
#: way most reports number their pages; up to 999, so a year is not one.
_BARE_PAGE = re.compile(r"\s*(?:-\s*)?([1-9]\d{0,2})(?:\s*-)?\s*")
_SHEET_OF = re.compile(r"\bsheet\s+(\d{1,3})\s+of\s+(\d{1,3})\b", re.I)
#: A sheet number straight after a bare SHEET / SHT / DWG at the start of a
#: line ("SHEET A-101"): the one form the old reading took that the sheet
#: index's labels (which want NO., # or NUMBER) do not.
_SHEET_WORD_NUMBER = re.compile(r"^\s*(?:SHEET|SHT|DWG)\.?\s+(\S+)", re.I)
_DIVIDER = re.compile(
    r"^(appendix|attachment|addendum|annex|exhibit|item|section|part|tab|"
    r"chapter|volume|schedule|enclosure|cover|contents|index|transmittal|"
    r"figures|tables|plates|photographs|calculations|drawings|"
    r"specifications)\b", re.I)

#: Shortest running key that may match another by containment (a package's
#: page stamp is a suffix of the longer footers printed inside it).
_CONTAIN_MIN = 12
_DIVIDER_WHOLE = {"table of contents", "contents", "cover", "cover sheet",
                  "transmittal", "letter of transmittal", "index", "drawings",
                  "calculations", "specifications", "figures", "tables",
                  "photographs", "boring logs", "back to toc page"}

#: Pages with fewer words than this can be dividers.
DIVIDER_MAX_WORDS = 60

#: Fewest words of a page's OWN — outside the header and footer bands, where
#: every page of a document repeats the same running text — before its words
#: may name it a repeat of an earlier page. Below this the words say too
#: little: the stroke-lettered drawing set of the review suite has no text
#: layer at all, and the rule that keyed such a page on its kind and path
#: count alone called 22 of its 24 different sheets duplicates.
TEXT_DUP_MIN_WORDS = 15


def _norm_key(text: str) -> str:
    """Digits masked, case and whitespace folded, purely numeric fragments
    dropped — what stays the same from one page of a document to the next.
    (A boring log's footer band catches stray depth numbers; a stamp does
    not change.)"""
    parts = []
    for frag in text.split("|"):
        frag = frag.strip()
        if sum(ch.isalpha() for ch in frag) >= 3:
            parts.append(re.sub(r"\d", "#", frag).lower())
    return re.sub(r"\s+", " ", " | ".join(parts)).strip()


def _same_running(a: str, b: str) -> bool:
    """Equal keys, or one contains the other (a package stamp inside a
    longer footer)."""
    if not a or not b:
        return False
    if a == b:
        return True
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    return len(short) >= _CONTAIN_MIN and short in long_


def band_texts(lines: Sequence[TextLine], height: float
               ) -> Tuple[List[str], List[str]]:
    """Text lines in the top and bottom bands, in reading order."""
    top, bottom = [], []
    for ln in lines:
        if ln.bbox is None:
            continue
        if ln.bbox[3] <= BAND_FRACTION * height:
            top.append(ln)
        elif ln.bbox[1] >= (1.0 - BAND_FRACTION) * height:
            bottom.append(ln)
    key = lambda l: (round(l.bbox[1] / 4.0), l.bbox[0])   # noqa: E731
    return ([l.text for l in sorted(top, key=key)],
            [l.text for l in sorted(bottom, key=key)])


def body_word_count(lines: Sequence[TextLine], height: float) -> int:
    """Words on the page outside the header and footer bands (the bands
    :func:`band_texts` reads); a line with no box counts as body."""
    n = 0
    for ln in lines:
        if ln.bbox is not None and (
                ln.bbox[3] <= BAND_FRACTION * height
                or ln.bbox[1] >= (1.0 - BAND_FRACTION) * height):
            continue
        n += len(ln.text.split())
    return n


def _band_line(width: float, height: float, is_sheet: bool):
    """Where a page prints its sheet number: on a sheet, the title-block
    bands the sheet index reads (right and bottom) and the header band;
    on any other page, the header and footer bands."""
    from planlens.document.sheets import _in_band

    def inside(bbox) -> bool:
        if bbox[3] <= BAND_FRACTION * height:
            return True
        if is_sheet:
            return _in_band(bbox, width, height)
        return bbox[1] >= (1.0 - BAND_FRACTION) * height
    return inside


def _sheet_word_number(texts: Sequence[str]) -> Optional[str]:
    """``"SHEET A-101"``: a whole sheet number after a bare SHEET, SHT or
    DWG that starts a line (not a count, not a page's number)."""
    from planlens.document.sheets import WHOLE_SHEET_NUMBER
    for text in texts:
        m = _SHEET_WORD_NUMBER.match(text or "")
        if m and WHOLE_SHEET_NUMBER.match(m.group(1).rstrip(".,;:")):
            return m.group(1).rstrip(".,;:")
    return None


def _labelled_in_texts(texts: Sequence[str]) -> Optional[str]:
    """A sheet number in text with no positions: the value of a number
    label on the label's own line, or the whole of the text after a label
    that stands alone (the next cell, read next)."""
    from planlens.document.sheets import (NOT_A_SHEET_BEFORE, SHEET_COUNT,
                                          SHEET_NUMBER, WHOLE_SHEET_NUMBER,
                                          _after_label, _label_in)
    texts = [str(t or "") for t in texts]
    for i, text in enumerate(texts):
        label = _label_in(text)
        if label is None:
            continue
        masked = SHEET_COUNT.sub(lambda m: " " * len(m.group(0)), text)
        for m in SHEET_NUMBER.finditer(masked, label.end()):
            if (_after_label(masked[label.end():m.start()])
                    and not NOT_A_SHEET_BEFORE.search(masked[:m.start()])):
                return m.group(0)
        if _after_label(text[label.end():]) and i + 1 < len(texts):
            nxt = texts[i + 1].strip()
            if WHOLE_SHEET_NUMBER.match(nxt):
                return nxt
    return None


#: Mojibake: UTF-8 read as Windows-1252 ("Ã©" for "é", "â€™" for "’"), the
#: mark of a text layer written in the wrong encoding.
_MOJIBAKE = re.compile(
    "[\u00c2\u00c3\u00e2][\u0080-\u00bf\u20ac\u201a\u0192\u201e"
    "\u2026\u2020\u2021\u02c6\u2030\u0160\u2039\u0152\u017d\u2018"
    "\u2019\u201c\u201d\u2022\u2013\u2014\u02dc\u2122\u0161\u203a"
    "\u0153\u017e\u0178]+")
#: Characters no printed page means: the replacement character, an inverted
#: question mark not opening a Spanish question, a private-use character, a
#: control character.
_JUNK = re.compile("\ufffd|\u00bf(?![A-Za-z\u00c0-\u024f])|"
                   "[\ue000-\uf8ff]|[\x00-\x08\x0b\x0c\x0e-\x1f]")
#: A page whose text layer is this garbled, with at least
#: :data:`MIN_GARBLED_CHARS` such characters, is read off its picture.
MAX_GARBLED_FRACTION = 0.3
MIN_GARBLED_CHARS = 40


def garbled(text: str) -> Tuple[float, int]:
    """``(fraction, count)`` of ``text``'s non-space characters that are
    mojibake or junk (:data:`_MOJIBAKE`, :data:`_JUNK`): a text layer that
    is there and does not say what the page says (audit 2026-11-18, app
    BACKLOG PL-46 (6))."""
    chars = sum(1 for c in text if not c.isspace())
    if not chars:
        return 0.0, 0
    bad = (sum(len(m.group()) for m in _MOJIBAKE.finditer(text))
           + len(_JUNK.findall(text)))
    return min(1.0, bad / chars), bad


def bare_page_number(texts: Sequence[str], is_sheet: bool = False
                     ) -> Optional[int]:
    """A page number printed alone in the header or footer band (``texts``,
    one string a line): "7", "- 7 -". ``None`` where the band has a "Page N"
    (read by :func:`printed_numbers`), on a drawing sheet, in a band that
    says SHEET (a sheet count: "SHEET", "3", "OF 24"), or where no line is a
    number alone.

    A number alone can be anything (a section number, a figure's), so it is
    the page's number only where a neighbouring page prints the number that
    follows from it (:func:`band_page_number` there): the caller checks
    that (BACKLOG PL-46 (1), the audit of 2026-11-18)."""
    joined = " ".join(texts)
    if is_sheet or "sheet" in joined.lower() or _PAGE_OF.search(joined):
        return None
    return next((int(m.group(1)) for t in texts
                 for m in [_BARE_PAGE.fullmatch(t or "")] if m), None)


#: A page number that is not a whole number, alone in the band: a chapter's
#: or an appendix's ("5-12", "A-3", "B - 7") or front matter's ("iv").
_LABEL_PAGE = re.compile(
    r"\s*(?:-\s*)?(?:(?P<pre>[A-Z]{1,2}|\d{1,2})\s?[-\u2013]\s?"
    r"(?P<num>\d{1,3})|(?P<roman>[ivxlc]{1,7}))(?:\s*-)?\s*")
_ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}


def _roman_value(text: str) -> Optional[int]:
    """A lower-case roman numeral's value, or ``None`` (not a well-formed
    one)."""
    total, prev = 0, 0
    for ch in reversed(text):
        v = _ROMAN[ch]
        total, prev = (total - v, prev) if v < prev else (total + v, v)
    out, rest = "", total
    for v, s in ((100, "c"), (90, "xc"), (50, "l"), (40, "xl"), (10, "x"),
                 (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
        while rest >= v:
            out, rest = out + s, rest - v
    return total if out == text and total else None


def label_page_number(texts: Sequence[str], is_sheet: bool = False
                      ) -> Optional[str]:
    """A page number alone in the band that is not a whole number:
    "5-12", "A-3" (as ``prefix-number``) or "iv". ``None`` where the band
    has a "Page N", on a drawing sheet (whose "A-101" is a sheet number), in
    a band that says SHEET, or where no line is one. Like a number alone
    (:func:`bare_page_number`), it counts only where a neighbouring page
    prints the label that follows (:func:`label_follows`; app BACKLOG
    PL-46 (2))."""
    joined = " ".join(texts)
    if is_sheet or "sheet" in joined.lower() or _PAGE_OF.search(joined):
        return None
    for t in texts:
        m = _LABEL_PAGE.fullmatch(t or "")
        if m is None:
            continue
        if m.group("roman"):
            if _roman_value(m.group("roman")) is not None:
                return m.group("roman")
            continue
        return f"{m.group('pre')}-{int(m.group('num'))}"
    return None


def _label_place(label: Optional[str]) -> Optional[Tuple[str, int]]:
    if not label:
        return None
    if "-" in label:
        pre, _, num = label.rpartition("-")
        return pre, int(num)
    value = _roman_value(label)
    return ("roman", value) if value else None


def label_follows(label: Optional[str], other: Optional[str],
                  step: int) -> bool:
    """Whether ``other`` is the label ``step`` pages on from ``label``:
    the same prefix and the number ``step`` higher ("5-12" then "5-13"),
    or the next roman numeral."""
    a, b = _label_place(label), _label_place(other)
    return bool(a and b and a[0] == b[0] and b[1] - a[1] == step)


def band_page_number(texts: Sequence[str], is_sheet: bool = False
                     ) -> Optional[int]:
    """The number a page prints in its header or footer band: its "Page N",
    else a number alone (:func:`bare_page_number`); a neighbour's, to
    confirm a page's own number alone."""
    m = _PAGE_OF.search(" ".join(texts))
    if m is not None:
        return int(m.group(1))
    return bare_page_number(texts, is_sheet)


def printed_numbers(texts: Sequence[str], lines: Optional[Sequence[TextLine]]
                    = None, width: float = 0.0, height: float = 0.0,
                    is_sheet: bool = False) -> Dict[str, Any]:
    """Printed page and sheet numbers.

    ``texts``: the header and footer bands' text, where the page number
    ("Page 15 of 300", "Page 7") is read. The sheet number is read by the
    sheet index's rules for one sheet (:func:`planlens.document.sheets.
    page_sheet_number`): the value of a number label ("SHEET NO. S-201A",
    "DWG. NO.: A-101", "DRAWING NUMBER" with its value alone in the cell
    beside or under it), else, on a sheet (``is_sheet``), a number alone in
    the title block's corner in lettering well above the rest. With the
    page's ``lines`` (and its ``width`` and ``height``) it is read, on a
    sheet, in the title-block bands (right and bottom) and the header band,
    and on any other page in the header and footer bands; without them, in
    ``texts``. A label inside a sentence ("REFER TO DWG NO. S-201") names
    another sheet and is not read.

    ``sheet_count`` is the sheet's place in the set ("SHEET 3 OF 24", or
    "3 of 24" in a band that says SHEET): never the sheet number, and never
    a page's "Page 3 of 24".
    """
    joined = " ".join(texts)
    out: Dict[str, Any] = {}
    best = None
    for m in _PAGE_OF.finditer(joined):
        cand = (int(m.group(1)), int(m.group(2)) if m.group(2) else None)
        # "Page N of M" beats a bare "Page N" (the stamp that spans a package).
        if best is None or (cand[1] is not None and best[1] is None):
            best = cand
    if best is not None:
        out["printed_page"] = best[0]
        if best[1] is not None:
            out["printed_of"] = best[1]
    where = (_band_line(float(width), float(height), bool(is_sheet))
             if lines is not None and width and height else None)
    band = ([ln for ln in lines if ln.bbox is not None and where(ln.bbox)]
            if where is not None else [])
    # The count. A page's own "Page 3 of 24" is masked first: it numbers
    # the page, not the sheet.
    unpaged = _PAGE_OF.sub(" ", joined)
    m = _SHEET_OF.search(unpaged)
    if m is None and "sheet" in unpaged.lower():
        m = re.search(r"\b(\d{1,3})\s+of\s+(\d{1,3})\b", unpaged, re.I)
    if m is None:
        m = next((c for ln in band
                  for c in [_SHEET_OF.search(_PAGE_OF.sub(" ", ln.text))]
                  if c), None)
    if m and int(m.group(1)) <= int(m.group(2)):
        out["sheet_count"] = f"{int(m.group(1))} of {int(m.group(2))}"
    # The number.
    if where is not None:
        from planlens.document.sheets import page_sheet_number
        number = page_sheet_number(lines, width, height, is_sheet, where)
        number = number or _sheet_word_number([ln.text for ln in band])
    else:
        number = _labelled_in_texts(texts) or _sheet_word_number(texts)
    if number:
        out["sheet"] = number.upper()
    return out


def divider_title(heading: Optional[str], n_words: int,
                  first_lines: Sequence[str]) -> Optional[str]:
    """The title of a divider / tab / cover page, else None."""
    if n_words > DIVIDER_MAX_WORDS:
        return None
    candidates = [heading] if heading else []
    candidates += list(first_lines[:3])
    for text in candidates:
        if not text:
            continue
        t = " ".join(text.split())
        low = t.lower().strip(" :.-")
        if low in _DIVIDER_WHOLE or _DIVIDER.match(t):
            # A cover's name is its largest text ("Project Alpha") even when
            # the word that made it a divider sits in a subtitle ("Cover").
            return (" ".join(heading.split()) if heading else t)[:100]
    return None


#: Markup kinds whose words are DRAWN on the page, as a tab's title is: a
#: text box or a stamp (a sticky note's words sit in a pop-up).
DIVIDER_MARKUP_KINDS = ("FreeText", "Stamp")

#: Most words a markup may have and still be a tab's title.
DIVIDER_MARKUP_MAX_WORDS = 8


def markup_divider_title(markups, n_words: int
                         ) -> Tuple[Optional[str], Optional[str]]:
    """``(title, markup id)`` when a markup titles a divider page, else
    ``(None, None)`` (PL-02).

    A scanned tab sheet carries no text layer; when someone labelled it with
    a text box or a stamp, that markup is the page's title. The rules are
    :func:`divider_title`'s, read over the drawn markups largest first, each
    no longer than :data:`DIVIDER_MARKUP_MAX_WORDS` words. A callout (``/IT
    /FreeTextCallout``: it points at something on the page) and a markup in a
    reply thread are a reviewer's comments, not a tab's title: on a scanned
    page they otherwise read as one ("Figures need a scale bar" titled a
    segment). The intent is the test, not ``points_at``: PyMuPDF writes a
    ``/CL`` on every text box it adds, callout or not.
    """
    cands = []
    for m in markups:
        if m.kind not in DIVIDER_MARKUP_KINDS:
            continue
        if ("callout" in (m.intent or "").lower()
                or m.in_reply_to or m.replies):
            continue
        text = " ".join((m.text or m.appearance_text or "").split())
        if not text or len(text.split()) > DIVIDER_MARKUP_MAX_WORDS:
            continue
        x0, y0, x1, y1 = m.bbox
        cands.append(((x1 - x0) * (y1 - y0), text, m.id))
    for _area, text, mid in sorted(cands, key=lambda c: -c[0]):
        title = divider_title(None, n_words, [text])
        if title is not None:
            return title, mid
    return None, None


def content_hash(kind: str, lines: Sequence[TextLine], n_paths: int) -> str:
    h = hashlib.sha1()
    h.update(kind.encode())
    h.update(str(n_paths).encode())
    for ln in lines:
        h.update(ln.text.encode("utf-8", "replace"))
        h.update(b"\n")
    return h.hexdigest()[:16]


def _size_class(s: PageSummary) -> str:
    area = (s.width / 72.0) * (s.height / 72.0)
    if area >= 250.0:
        return "large"
    return "tabloid" if area >= 150.0 else "letter"


def _strip_numbering(text: str) -> str:
    t = _PAGE_OF.sub("", text)
    t = _SHEET_OF.sub("", t)
    t = re.sub(r"\s*\|\s*(\|\s*)+", " | ", t)
    return t.strip(" |")


def segments(summaries: Sequence[PageSummary]) -> List[Dict[str, Any]]:
    """Runs of pages that belong to the same constituent document."""
    runs: List[List[PageSummary]] = []
    prev: Optional[PageSummary] = None
    for s in summaries:
        new = prev is None
        if prev is not None:
            hk, fk = _norm_key(s.header or ""), _norm_key(s.footer or "")
            phk, pfk = _norm_key(prev.header or ""), _norm_key(prev.footer or "")
            same_running = _same_running(hk, phk) or _same_running(fk, pfk)
            both_sheets = (s.kind == "drawing_sheet"
                           and prev.kind == "drawing_sheet")
            if s.divider_title:
                new = True
            elif _size_class(s) != _size_class(prev):
                new = True
            elif (s.kind == "drawing_sheet") != (prev.kind == "drawing_sheet"):
                new = True
            elif both_sheets:
                # A drawing set's bands are full of labels that differ sheet
                # to sheet; consecutive sheets of one size are one set.
                new = False
            elif (s.printed_page == 1 and prev.printed_page is not None
                  and prev.printed_page != 1 and not same_running):
                new = True
            elif (hk or fk) and not same_running:
                new = True
            elif not (hk or fk) and (phk or pfk) and s.kind != "blank":
                new = True
        if new:
            runs.append([s])
        else:
            runs[-1].append(s)
        prev = s

    out: List[Dict[str, Any]] = []
    for i, run in enumerate(runs):
        first = run[0]
        headers = Counter(_norm_key(s.header) for s in run if s.header)
        footers = Counter(_norm_key(s.footer) for s in run if s.footer)
        header = next((s.header for s in run if s.header
                       and _norm_key(s.header) == headers.most_common(1)[0][0]),
                      None) if headers else None
        footer = next((s.footer for s in run if s.footer
                       and _norm_key(s.footer) == footers.most_common(1)[0][0]),
                      None) if footers else None
        kinds = Counter(s.kind for s in run)
        sheet_refs = [s.sheet for s in run if s.sheet]
        if first.divider_title:
            title = first.divider_title
        elif set(kinds) == {"drawing_sheet"}:
            title = "Drawing sheets"
            if sheet_refs:
                title += f" {sheet_refs[0]}" + (
                    f" .. {sheet_refs[-1]}" if len(sheet_refs) > 1 else "")
            elif first.label:
                title += f" {first.label}" + (
                    f" .. {run[-1].label}" if run[-1].label and len(run) > 1
                    else "")
        elif header:
            title = _strip_numbering(header)
        elif footer and _strip_numbering(footer):
            title = _strip_numbering(footer)
        elif first.heading:
            title = first.heading
        else:
            title = kinds.most_common(1)[0][0]
        printed = [s.printed_page for s in run if s.printed_page is not None]
        seg: Dict[str, Any] = {
            "id": i,
            "pages": (f"{first.page}-{run[-1].page}" if len(run) > 1
                      else str(first.page)),
            "n_pages": len(run),
            "title": title[:100],
            "kinds": dict(kinds.most_common()),
        }
        if first.heading and first.heading != title:
            seg["first_heading"] = first.heading[:100]
        if printed:
            seg["printed_pages"] = (f"{min(printed)}-{max(printed)}"
                                    if len(printed) > 1 else str(printed[0]))
            of = [s.printed_of for s in run if s.printed_of]
            if of:
                seg["printed_of"] = Counter(of).most_common(1)[0][0]
        if header:
            seg["header"] = header[:BAND_MAX_CHARS]
        if footer:
            seg["footer"] = footer[:BAND_MAX_CHARS]
        if sheet_refs:
            seg["sheets"] = sheet_refs[:20]
        out.append(seg)
        for s in run:
            s.segment = i
    return out
