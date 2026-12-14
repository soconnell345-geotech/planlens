"""Data model of planlens.document — what a reviewer's LLM gets to read.

Every coordinate is in the displayed-page frame (see :mod:`planlens.document.frame`):
PDF points, origin top-left, y down, /Rotate applied. Every item carries a
``source`` saying which extractor produced it, so a caller can always tell a
text-layer string from hidden CAD text, an OCR read or an Azure read.

Serialization is deliberately compact — ``to_dict`` rounds coordinates to 0.1 pt
and omits empty fields — because these payloads are read by a language model on
a token budget.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Sequence, Tuple

if TYPE_CHECKING:  # imported for typing only — scale.py must not import this
    from planlens.document.scale import MarkupMeasure, Viewport

BBox = Tuple[float, float, float, float]
Point = Tuple[float, float]


def _r(v: Optional[float], n: int = 1) -> Optional[float]:
    if v is None:
        return None
    out = round(float(v), n)
    return 0.0 if out == 0 else out


def _rb(b: Optional[Sequence[float]]) -> Optional[List[float]]:
    return None if b is None else [_r(v) for v in b]


def _rp(pts: Optional[Sequence[Sequence[float]]]) -> Optional[List[List[float]]]:
    return None if pts is None else [[_r(p[0]), _r(p[1])] for p in pts]


def _compact(d: Dict[str, Any]) -> Dict[str, Any]:
    """Drop None, empty containers and False flags."""
    return {k: v for k, v in d.items()
            if v is not None and v is not False and v != [] and v != {}}


# ---------------------------------------------------------------------------
# Text
# ---------------------------------------------------------------------------

#: Values of ``TextLine.source``.
SOURCE_PDF_TEXT = "pdf_text"            # the PDF's own text layer
SOURCE_CAD_HIDDEN = "cad_hidden_text"   # AutoCAD "SHX Text" annotations
SOURCE_OCR = "ocr"                      # planlens.ocr (RapidOCR)
SOURCE_AZURE_DI = "azure_di"            # Azure Document Intelligence layout


@dataclass
class TextLine:
    """One line of text: a run of characters sharing a baseline and direction.

    ``rotation`` is degrees counter-clockwise AS DISPLAYED (0 = ordinary text,
    90 = reads bottom-to-top). ``None`` means the extractor cannot know it —
    hidden CAD text records only a box, never a direction.
    """
    id: str
    page: int
    text: str
    bbox: BBox
    rotation: Optional[float] = 0.0
    size: Optional[float] = None
    font: Optional[str] = None
    bold: bool = False
    italic: bool = False
    color: Optional[str] = None
    block: Optional[str] = None
    source: str = SOURCE_PDF_TEXT
    confidence: float = 1.0
    words: Optional[List[Tuple[str, BBox]]] = None

    def to_dict(self, words: bool = False) -> Dict[str, Any]:
        d = {
            "id": self.id,
            "text": self.text,
            "bbox": _rb(self.bbox),
            "rotation": _r(self.rotation) if self.rotation else None,
            "size": _r(self.size),
            "font": self.font,
            "bold": self.bold,
            "italic": self.italic,
            "color": self.color if self.color not in (None, "#000000") else None,
            "block": self.block,
            "source": self.source if self.source != SOURCE_PDF_TEXT else None,
            "confidence": (_r(self.confidence, 3)
                           if self.confidence < 1.0 else None),
        }
        if self.rotation is None:
            d["rotation"] = "unknown"
        if words and self.words:
            d["words"] = [[w, _rb(b)] for w, b in self.words]
        return _compact(d)


@dataclass
class TextBlock:
    """A group of lines the extractor considers one unit (usually a paragraph).

    ``role`` is set only when a backend reports it (Azure DI: title,
    sectionHeading, pageHeader, pageFooter, pageNumber, footnote) — the PDF
    text layer carries no roles, and none are guessed.
    """
    id: str
    page: int
    bbox: BBox
    line_ids: List[str] = field(default_factory=list)
    text: str = ""
    role: Optional[str] = None
    source: str = SOURCE_PDF_TEXT

    def to_dict(self) -> Dict[str, Any]:
        return _compact({
            "id": self.id,
            "bbox": _rb(self.bbox),
            "role": self.role,
            "text": self.text,
            "line_ids": self.line_ids,
            "source": self.source if self.source != SOURCE_PDF_TEXT else None,
        })


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------

@dataclass
class Table:
    """A detected table. ``rows`` excludes the header row when one was found.

    ``None`` cells are cells a merged neighbour covers; they are kept rather
    than collapsed to "" so the grid shape stays true to the page.
    """
    id: str
    page: int
    bbox: BBox
    n_rows: int
    n_cols: int
    rows: List[List[Optional[str]]] = field(default_factory=list)
    header: Optional[List[Optional[str]]] = None
    source: str = "pymupdf_find_tables"
    notes: List[str] = field(default_factory=list)
    #: Cell counts of the grid AS DETECTED, before empty columns were dropped —
    #: how much of a ruled form the reading actually filled.
    n_cells: int = 0
    n_empty_cells: int = 0

    @property
    def empty_fraction(self) -> float:
        return self.n_empty_cells / self.n_cells if self.n_cells else 0.0

    def to_dict(self) -> Dict[str, Any]:
        return _compact({
            "id": self.id,
            "bbox": _rb(self.bbox),
            "n_rows": self.n_rows,
            "n_cols": self.n_cols,
            "empty_fraction": (round(self.empty_fraction, 2)
                               if self.n_cells else None),
            "header": self.header,
            "rows": self.rows,
            "source": self.source,
            "notes": self.notes,
        })

    def to_markdown(self) -> str:
        def cell(v):
            return "" if v is None else str(v).replace("\n", " ").replace("|", "\\|")
        grid = ([self.header] if self.header else []) + self.rows
        if not grid:
            return ""
        width = max(len(r) for r in grid)
        lines = []
        for i, r in enumerate(grid):
            r = list(r) + [None] * (width - len(r))
            lines.append("| " + " | ".join(cell(v) for v in r) + " |")
            if i == 0:
                lines.append("|" + "---|" * width)
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Markups (review annotations)
# ---------------------------------------------------------------------------

@dataclass
class Markup:
    """A review markup: a comment, cloud, arrow, stamp or shape a person placed.

    ``points_at`` is where the markup directs attention when the PDF says so
    explicitly — the tip of a callout leader or the arrowhead end of an arrow.
    It is ``None`` when the annotation carries no such geometry; it is never
    inferred from proximity. ``points_to_markup`` names the markup whose box
    contains that tip (a reply callout aimed at a reviewer's comment), among
    the markups drawn BEFORE this one: a box added round the target later is
    never what an earlier callout was aimed at.
    ``in_reply_to`` comes only from the PDF's own reply link (/IRT) —
    Bluebeam also uses it to tie a cloud to its comment box; ``replies`` is
    its inverse. ``appearance_text`` is text the markup DRAWS that its comment
    field does not hold — the wording of a stamp, for instance.

    ``measure`` is set only on a measurement markup — a dimension carrying its
    own ``/Measure`` calibration (see :mod:`planlens.document.scale`). It holds
    the scale, the value the markup STATES in its comment, and the length its
    own vertex path DERIVES through that scale, so a reader can see the two
    agree instead of taking one on trust.
    """
    id: str
    page: int
    kind: str
    bbox: BBox
    text: str = ""
    author: Optional[str] = None
    subject: Optional[str] = None
    intent: Optional[str] = None
    created: Optional[str] = None
    modified: Optional[str] = None
    vertices: Optional[List[Point]] = None
    points_at: Optional[Point] = None
    points_to_markup: Optional[str] = None
    appearance_text: Optional[str] = None
    color: Optional[str] = None
    in_reply_to: Optional[str] = None
    replies: List[str] = field(default_factory=list)
    measure: Optional["MarkupMeasure"] = None
    #: An id that survives a re-read and an edit of the file — from the
    #: annotation's own ``/NM`` where it has one (see
    #: :func:`planlens.document.annotations.stable_markup_id`). ``id`` stays
    #: positional; either names the markup to ``reply_to``.
    uid: Optional[str] = None
    source: str = "pdf_annotation"
    #: PDF object number of the annotation (not serialized): lets a caller
    #: reload it with ``page.load_annot(xref)``.
    xref: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return _compact({
            "id": self.id,
            "uid": self.uid,
            "kind": self.kind,
            "intent": self.intent,
            "subject": self.subject,
            "author": self.author,
            "text": self.text,
            "appearance_text": self.appearance_text,
            "created": self.created,
            "modified": self.modified if self.modified != self.created else None,
            "bbox": _rb(self.bbox),
            "points_at": (None if self.points_at is None
                          else [_r(self.points_at[0]), _r(self.points_at[1])]),
            "points_to_markup": self.points_to_markup,
            "vertices": _rp(self.vertices),
            "color": self.color,
            "in_reply_to": self.in_reply_to,
            "replies": self.replies,
            "measure": self.measure.to_dict() if self.measure else None,
        })


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

#: Values of ``PageSummary.kind`` — coarse on purpose, with evidence attached.
PAGE_KINDS = ("text", "drawing_sheet", "form", "figure", "scanned", "blank",
              "mixed")

#: How many layer names a page-map row may carry. A real submittal sheet can
#: use dozens, and one page must not crowd out the rest of the map; the total
#: is reported alongside whenever the list is cut.
LAYER_NAMES_ON_ROW = 12


@dataclass
class PageSummary:
    """One row of a document's page map: cheap to compute for every page.

    Beyond the kind: how much text (``n_words``, ``text_density`` in words per
    square inch), how ruled (``ruling_h`` / ``ruling_v`` axis-aligned lines —
    forms and tables), what the page prints about itself (``header``,
    ``footer``, ``printed_page`` / ``printed_of``, ``sheet``, ``scales``),
    whether it is a divider (``divider_title``) or a repeat
    (``duplicate_of``, with ``duplicate_rule`` naming the evidence: the same
    text, or the same picture), and which constituent document it belongs to
    (``segment``, from :func:`planlens.document.structure.segments`).

    ``scales`` is what the page's TEXT says about its scale (a title-block
    note); ``viewports`` is what the PDF itself STORES — the calibration a
    drafter saved into the file (:mod:`planlens.document.scale`). The second
    is the drafter's own statement, the first is a reading of a printed label,
    and they are deliberately kept apart.

    ``layers`` names the optional-content groups the page's line-work sits in
    — a plotted CAD sheet's layer names, which survive into the PDF. They are
    worth the row because they are the drafter's OWN words for what the
    geometry is ("EXISTING" vs "PROPOSED", a hatch layer, a title block), and
    a reader can then ask this package's geometry queries for one of them by
    name.
    """
    page: int
    width: float
    height: float
    rotation: int = 0
    label: Optional[str] = None
    kind: str = "mixed"
    evidence: Dict[str, Any] = field(default_factory=dict)
    heading: Optional[str] = None
    n_text_chars: int = 0
    n_markups: int = 0
    n_cad_text: int = 0
    n_words: int = 0
    text_density: float = 0.0
    n_images: int = 0
    ruling_h: int = 0
    ruling_v: int = 0
    layers: List[str] = field(default_factory=list)
    rotated_text_fraction: float = 0.0
    header: Optional[str] = None
    footer: Optional[str] = None
    printed_page: Optional[int] = None
    printed_of: Optional[int] = None
    #: A printed page number that is not a whole number ("5-12", "A-3",
    #: "iv"), in sequence with a neighbouring page's (app BACKLOG PL-46 (2)).
    printed_label: Optional[str] = None
    sheet: Optional[str] = None
    scales: List[str] = field(default_factory=list)
    viewports: List["Viewport"] = field(default_factory=list)
    divider_title: Optional[str] = None
    #: Whether the page's text layer is worth reading. False when too many of
    #: its characters came back unmapped (see
    #: :data:`planlens.document.pdf_text.MAX_UNMAPPED_FRACTION`): the page HAS
    #: a text layer, but the font carries no usable Unicode map and the string
    #: is not what the page says. Such a page is offered to OCR alongside the
    #: pages that have no text layer at all, and the advice tells the model to
    #: look at it.
    text_reliable: bool = True
    #: Unmapped characters as a fraction of the page's characters; 0.0 when
    #: the page has no text. The number behind ``text_reliable``.
    unmapped_fraction: float = 0.0
    duplicate_of: Optional[int] = None
    #: Which rule found the duplicate: ``"text"`` (same kind, words and path
    #: count as an earlier page, with enough words of its own to say so) or
    #: ``"image"`` (the same picture, for pages whose text cannot decide).
    #: Either way the two pages render the same: see
    #: :mod:`planlens.document.imagehash`. A reader weighs the two
    #: differently, so the map says which one fired.
    duplicate_rule: Optional[str] = None
    #: The page's picture hash, when one was computed (see
    #: :func:`planlens.document.imagehash.wants_image_hash`). Not serialized:
    #: 64 hex characters mean nothing to a reader, and the rule that uses them
    #: reports its verdict instead.
    image_hash: Optional[str] = None
    segment: Optional[int] = None

    @property
    def stored_scale(self) -> Optional[str]:
        """The calibration stored in the FILE, one short line, or None.

        ``"1 in = 20 ft [viewport]"``. The source is part of it because a
        stored scale and a scale note read off the title block are different
        kinds of evidence and a reader must be able to tell them apart.
        """
        if not self.viewports:
            return None
        return "; ".join(f"{v.label} [{v.source}]" for v in self.viewports)

    def to_dict(self, detail: bool = True) -> Dict[str, Any]:
        d = _compact({
            "page": self.page,
            "label": self.label,
            "kind": self.kind,
            "segment": self.segment,
            "size_in": [_r(self.width / 72.0), _r(self.height / 72.0)],
            "rotation": self.rotation,
            "heading": self.heading,
            "divider_title": self.divider_title,
            "words": self.n_words,
            "printed_page": self.printed_page,
            "printed_of": self.printed_of,
            "printed_label": self.printed_label,
            "sheet": self.sheet,
            "scales": self.scales,
            "scale": self.stored_scale,
            "layers": self.layers[:LAYER_NAMES_ON_ROW],
            "n_markups": self.n_markups,
            "n_cad_text": self.n_cad_text,
            "duplicate_of": self.duplicate_of,
            # Which rule fired, in one word, and only on the rows that have a
            # duplicate at all — a reader trusts "same text" and "same
            # picture" differently.
            "duplicate_rule": (self.duplicate_rule
                               if self.duplicate_of is not None else None),
        })
        d["page"] = self.page   # page 0 must survive _compact
        if not self.text_reliable:
            # Said as the WARNING rather than as the flag, so it survives
            # _compact and so a reader cannot mistake its absence for a
            # claim: a row that says nothing is a row with ordinary text.
            d["text_unreliable"] = True
            d["unmapped_fraction"] = _r(self.unmapped_fraction, 2)
        if len(self.layers) > LAYER_NAMES_ON_ROW:
            d["n_layers"] = len(self.layers)
        if self.segment is not None:
            d["segment"] = self.segment
        if detail:
            d["evidence"] = _compact({
                **self.evidence,
                "text_density": _r(self.text_density),
                "n_images": self.n_images,
                "ruling_lines": ([self.ruling_h, self.ruling_v]
                                 if (self.ruling_h or self.ruling_v) else None),
                "rotated_text_fraction": (_r(self.rotated_text_fraction, 2)
                                          if self.rotated_text_fraction else None),
                "header": self.header,
                "footer": self.footer,
            })
        return d


@dataclass
class PageContent:
    """Everything extracted from one page, in the displayed frame."""
    page: int
    width: float
    height: float
    rotation: int = 0
    label: Optional[str] = None
    kind: Optional[str] = None
    lines: List[TextLine] = field(default_factory=list)
    blocks: List[TextBlock] = field(default_factory=list)
    tables: List[Table] = field(default_factory=list)
    markups: List[Markup] = field(default_factory=list)
    text_sources: List[str] = field(default_factory=list)
    stats: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)

    def line(self, line_id: str) -> Optional[TextLine]:
        for ln in self.lines:
            if ln.id == line_id:
                return ln
        return None

    def text(self, include_hidden_cad_text: bool = True) -> str:
        """The page's text in extraction order, one line per line."""
        return "\n".join(
            ln.text for ln in self.lines
            if include_hidden_cad_text or ln.source != SOURCE_CAD_HIDDEN)

    def to_dict(self, lines: bool = True, blocks: bool = False,
                tables: bool = True, markups: bool = True,
                words: bool = False) -> Dict[str, Any]:
        d: Dict[str, Any] = {
            "page": self.page,
            "frame": "displayed_pt_top_left",
            "size_pt": [_r(self.width), _r(self.height)],
            "rotation": self.rotation,
        }
        if self.label:
            d["label"] = self.label
        if self.kind:
            d["kind"] = self.kind
        if self.text_sources:
            d["text_sources"] = self.text_sources
        if self.stats:
            d["stats"] = self.stats
        if lines:
            d["lines"] = [ln.to_dict(words=words) for ln in self.lines]
        if blocks:
            d["blocks"] = [b.to_dict() for b in self.blocks]
        if tables and self.tables:
            d["tables"] = [t.to_dict() for t in self.tables]
        if markups and self.markups:
            d["markups"] = [m.to_dict() for m in self.markups]
        if self.warnings:
            d["warnings"] = self.warnings
        return d
