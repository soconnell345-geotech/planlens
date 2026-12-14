"""ReviewToolkit — planlens as LLM tools, independent of any agent framework.

A host (a chat app, an agent framework, a notebook) gives the model these tools
by publishing :meth:`ReviewToolkit.specs` and routing each tool call to
:meth:`ReviewToolkit.call_json`. Everything else — opening documents once,
remembering them by handle, keeping every result inside the host's size limit,
turning mistakes into instructions the model can act on — happens here.

Tools
-----
``open_document``      open a PDF or image; returns a handle and a document map
``document_page_map``  one row per page: kind, label, heading, counts
``read_document``      text (optionally with locations), tables and markups
``search_document``    find text, hidden CAD text and markup comments,
                       exactly or approximately (``fuzzy``)
``find_quantities``    every number WITH A UNIT the document states, located
``document_markups``   the review record: every markup, with its threads
``annotate_document``  write review comments onto a COPY of the PDF, as
                       ordinary annotations a reviewer opens in Bluebeam
``document_structure`` the constituent documents: segments with their
                       running headers/footers and printed page numbers
``document_roles``     what each page IS — narrative, boring log, lab sheet,
                       calculation printout, appended report — the work items
                       those pages make, and on request the report's own
                       outline or one ledger line per page
``render_page``        a page as an image, for the model to look at
``render_region``      a zoomed region (with optional numbered marks) as an
                       image — located by a page box, or by a box on an
                       earlier image
``render_page_thumbnails``  contact sheets of every page, like a viewer's
                       page panel, to take a long document in at a glance
``find_like``          every copy of one mark (tag, code, symbol) on every
                       page, from a box round one copy — callout / legend /
                       unanchored — with numbered contact sheets to confirm
``measure``            a position read through the page's own scale (depth
                       ruler, plot axes, profile, plan bar or stored scale):
                       snaps to the drawn line, marker or curve near a rough
                       box and returns the value +/- its uncertainty; with
                       no box, the page's scales

Text first, eyes second — and the tools say when. Every result that touches a
page the text cannot represent (a scan, a figure, a drawing sheet, a ruled form
read as a sparse grid) carries a ``! look:`` line saying so, followed by the
host's :attr:`ReviewToolkit.vision_hint` — its own instructions for how the
model views a page or region. A host whose model can see images gets them from
:meth:`ReviewToolkit.render` (bytes) or the two render tools (image files),
sized to the model's image budget when the host names one.

Conventions the model is told: pages are 0-based; coordinates are PDF points in
the displayed page frame (top-left origin, y down), the frame a rendered page
image uses; long results continue through a returned cursor.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import os
import re
import tempfile
import threading
from collections import OrderedDict
from contextvars import ContextVar
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

from planlens.document import (
    DEFAULT_FUZZY_MIN_SCORE, SOURCE_CAD_HIDDEN, Document,
    fuzzy_search_available, page_advice, parse_pages,
)
from planlens.document.quantities import KINDS as QUANTITY_KINDS
from planlens.document.sheets import BAND_BOTTOM, BAND_RIGHT, SHEET_MIN_AREA
from planlens.tools.formatting import (
    compact_ranges, fit_items, json_len, render_markup, render_page,
    render_quantity,
)

Source = Union[bytes, str]

#: The host's look: ``(image, question, kind) -> the model's text``. ``image``
#: is PNG or JPEG bytes, ``question`` what the model is asked about it and
#: ``kind`` a short word saying what the look is for (``"check"`` for a
#: markup check, ``"find"`` for a ``find_like`` contact sheet), so a host can
#: log or budget looks by kind. planlens never calls a model itself: a tool
#: that needs to look at an image asks the host through this.
Look = Callable[[bytes, str, str], str]

#: Default ceiling on every serialized result, below the reference host's
#: 8,000-character truncation with room for its wrapper.
DEFAULT_MAX_CHARS = 7500

#: Documents kept open at once; the least recently used is closed first.
DEFAULT_MAX_OPEN = 8

#: Rendered images whose page and clip are remembered, so a box read off one
#: can be zoomed on; the oldest is forgotten first.
MAX_REMEMBERED_RENDERS = 256

#: Lettering shorter than this many pixels in an image is not read reliably
#: by a vision model: 5 pt CAD lettering at ~5 px made "#8" and "1'-0\""
#: smear (measured 2026-09-24 on a half-size bridge sheet seen by GPT-5.1),
#: while ~16 px read cleanly. Below it, a render's note says so.
LEGIBLE_TEXT_PX = 12.0

#: The lettering height a suggested zoom window aims for.
TARGET_TEXT_PX = 16.0

#: How the model views a page when no host instruction is configured: with
#: this toolkit's own render tools.
DEFAULT_VISION_HINT = ("to view it: render_page(handle, page) for a page, "
                       "render_region(handle, page, bbox) for a spot; then "
                       "look at the image")

#: Page kinds whose content is mostly not in the text.
VIEW_KINDS = ("scanned", "figure", "drawing_sheet", "form")

#: Fewer text characters than this on a page with content is no usable text
#: layer: a scan, lettering drawn as strokes, or a drawing whose text layer is
#: a handful of labels (a few hidden CAD strings do not change that). The
#: page classifier's image-only test uses the same number
#: (``classify.classify_page``, which counts hidden CAD text in and applies
#: it only to a page mostly covered by an image).
NO_TEXT_LAYER_CHARS = 50
#: A page with fewer text characters than that, but no picture and fewer
#: drawn paths than this, has nothing else to read: its few words (a cover,
#: a divider) are all it prints, and a search reads them (audit 2026-11-18,
#: app BACKLOG PL-46 (5)). Lettering drawn as strokes is many paths.
SPARSE_TEXT_MAX_PATHS = 20

#: A drawing whose own text layer holds fewer characters than this outside
#: its title block has its lettering elsewhere: drawn as strokes, with only
#: the title block set in a font (PL-39 review). Measured on made-up sets: a
#: sheet whose only text is its title block has none there, and the
#: sparsest sheet of the review suite's coordination sets (an elevation with
#: grid bubbles and a view title) has 17. A limit: one short real-text label
#: in the field (a key plan's name) is enough for the page to count as
#: searchable.
FIELD_TEXT_MIN_CHARS = 10


def to_view(summary: Any) -> bool:
    """Whether a page is one to read by viewing it (PL-39).

    A scan, figure, form or drawing sheet by its content, and every page
    that is drawing size (11 x 17 in or larger) whatever its text — the
    sheet index's own yardstick (``sheets.SHEET_MIN_AREA``). A titled sheet
    whose drawing has little linework, or whose notes are long, is classed
    ``text`` or ``mixed`` by content, and listing only the kinds left 22 of
    a 40-sheet set, every callout destination among them, off the list a
    model took as the set of sheets (brief 7, F-6). ``open_document``'s
    ``pages_to_view`` and ``document_page_map``'s ``look`` both use this.
    """
    if summary.kind in VIEW_KINDS:
        return True
    return (summary.kind != "blank" and
            float(summary.width) * float(summary.height) >= SHEET_MIN_AREA)


def title_block_text_only(doc: Any, summary: Any) -> bool:
    """Whether a drawing's text layer is its title block and nothing else
    (PL-39 review): fewer than ``FIELD_TEXT_MIN_CHARS`` characters of the
    page's own text (hidden CAD text not counted) outside the bands a title
    block sits in, the sheet index's own (``sheets.BAND_RIGHT``,
    ``sheets.BAND_BOTTOM``). Only a drawing sheet or a drawing-size page
    has a title block; any other page is never one."""
    if not (summary.kind == "drawing_sheet" or
            float(summary.width) * float(summary.height) >= SHEET_MIN_AREA):
        return False
    content = doc.page(summary.page, tables=False)
    right = BAND_RIGHT * float(content.width)
    bottom = BAND_BOTTOM * float(content.height)
    n = 0
    for line in content.lines:
        if line.source == SOURCE_CAD_HIDDEN:
            continue
        x0, y0, x1, y1 = line.bbox
        if (x0 + x1) / 2.0 < right and (y0 + y1) / 2.0 < bottom:
            n += len(line.text.strip())
            if n >= FIELD_TEXT_MIN_CHARS:
                return False
    return True


def no_text_layer(summary: Any, doc: Any = None) -> bool:
    """Whether a page has no usable text layer, so a text search cannot
    read it (PL-39): a page sent to OCR (no text layer, or one that does not
    say what the page says), a page with content and next to no text, or,
    given its ``doc``, a drawing whose only text is its title block (its
    notes and callouts drawn as strokes; ``title_block_text_only``). A
    drawing with a full text layer is searchable, and is not one."""
    if summary.kind == "blank":
        return False
    if summary.evidence.get("needs_ocr") or not summary.text_reliable:
        return True
    if summary.n_text_chars < NO_TEXT_LAYER_CHARS:
        ev = summary.evidence
        return not (summary.n_text_chars > 0
                    and not ev.get("image_coverage")
                    and ev.get("vector_paths", SPARSE_TEXT_MAX_PATHS)
                    < SPARSE_TEXT_MAX_PATHS)
    return doc is not None and title_block_text_only(doc, summary)

#: How the model views a PNG this toolkit wrote, when the host has no other
#: way to say it.
DEFAULT_IMAGE_VIEW_HINT = "open the image file at image_path and look at it"

#: The size limit of the call in progress (set by call_json; a ContextVar so
#: concurrent calls with different limits cannot see each other's).
_CALL_LIMIT: ContextVar[Optional[int]] = ContextVar("planlens_call_limit",
                                                    default=None)

#: Whether ``open_document`` adds the sheet index and the schedule-marks
#: check to its result, for the call in progress: ``None`` follows the
#: toolkit's ``sheet_tools``. A host layer whose toolkit is shared by hosts
#: that did and did not ask for the sheet tools sets it on each call
#: (:func:`sheets_at_open`).
_SHEETS_AT_OPEN: ContextVar[Optional[bool]] = ContextVar(
    "planlens_sheets_at_open", default=None)


class sheets_at_open:
    """``with sheets_at_open(True):`` makes the calls inside it add the
    sheet index and the schedule-marks check to ``open_document``'s result
    and take sheet numbers where they take pages (``sheets`` / ``sheet``,
    :mod:`planlens.tools.sheet_addresses`); ``False``: neither, whatever
    the toolkit's ``sheet_tools``."""

    def __init__(self, on: Optional[bool]):
        self.on = None if on is None else bool(on)
        self._token = None

    def __enter__(self):
        self._token = _SHEETS_AT_OPEN.set(self.on)
        return self

    def __exit__(self, *exc):
        _SHEETS_AT_OPEN.reset(self._token)
        return False


#: The page argument of the call in progress as the caller gave it, where a
#: host layer turned another argument into it: ``{"pages": ("pdf_pages",
#: "3-4")}``. A refusal that names the argument then names the one given,
#: with the number given (PL-37: 1-based ``pdf_pages`` beside ``sheets``).
_PAGES_AS_GIVEN: ContextVar[Optional[Dict[str, Tuple[str, Any]]]] = \
    ContextVar("planlens_pages_as_given", default=None)


class pages_as_given:
    """``with pages_as_given({"pages": ("pdf_pages", "3-4")}):`` tells the
    calls inside it which argument, and what value, the caller gave for a
    page argument a host layer rewrote, so a refusal words it that way."""

    def __init__(self, given: Optional[Dict[str, Tuple[str, Any]]]):
        self.given = dict(given) if given else None
        self._token = None

    def __enter__(self):
        self._token = _PAGES_AS_GIVEN.set(self.given)
        return self

    def __exit__(self, *exc):
        _PAGES_AS_GIVEN.reset(self._token)
        return False


class ToolError(Exception):
    """A mistake the model can fix; its message is returned, not raised."""

    def __init__(self, message: str, hint: Optional[str] = None):
        super().__init__(message)
        self.hint = hint


def _floats(value: Any, n: int) -> Tuple[float, ...]:
    """``value`` as exactly ``n`` numbers, or a ToolError saying so."""
    try:
        out = tuple(float(v) for v in value)
    except (TypeError, ValueError):
        out = ()
    if len(out) != n:
        raise ToolError(f"expected {n} numbers, got {value!r}")
    return out


def _compact_choices(out: Dict[str, Any], room: int) -> Dict[str, Any]:
    """``out`` with its ``choices`` cut to choice + value (and then the
    frame note dropped) when it would not fit ``room`` characters."""
    def size(d):
        return len(json.dumps(d, ensure_ascii=False, separators=(",", ":")))
    if size(out) <= room:
        return out
    out = dict(out)
    out["choices"] = [{"choice": c["choice"], "value": c["value"]}
                      for c in out.get("choices", [])]
    if size(out) > room:
        out.pop("frame", None)
    return out


#: Most drawn styles ``plan_symbols`` lists one by one.
PLAN_STYLE_ROWS = 24


def _cut_styles(out: Dict[str, Any]) -> Dict[str, Any]:
    """``plan_symbols``' ``styles`` cut to :data:`PLAN_STYLE_ROWS`, taken in
    turn from each shape (each shape's commonest sizes first), with the
    symbols per shape said for the rest. A site plan's arrowheads and
    hatching are small closed shapes too: the field session's sheet drew 390
    styles, nearly all of them filled triangles (2,290 of them), beside its
    53 boring symbols in four sizes, and a list by count alone was nothing
    but triangles (and, uncut, over the result limit)."""
    styles = out.get("styles") or {}
    if len(styles) <= PLAN_STYLE_ROWS:
        return out
    by_shape: Dict[str, List[Tuple[str, int]]] = {}
    for style, n in styles.items():          # commonest first already
        by_shape.setdefault(style.rsplit(" ", 2)[0], []).append((style, n))
    order = sorted(by_shape, key=lambda k: -sum(n for _s, n in by_shape[k]))
    kept: List[Tuple[str, int]] = []
    rank = 0
    while len(kept) < PLAN_STYLE_ROWS:
        row = [by_shape[k][rank] for k in order if rank < len(by_shape[k])]
        if not row:
            break
        kept.extend(row[:PLAN_STYLE_ROWS - len(kept)])
        rank += 1
    out = dict(out)
    out["styles"] = dict(sorted(kept, key=lambda kv: -kv[1]))
    out["styles_cut"] = (
        f"{len(styles) - len(kept)} more styles. Symbols per shape: "
        + ", ".join(f"{k} {sum(n for _s, n in by_shape[k])}" for k in order)
        + ". Narrow with shapes or bbox")
    return out


#: What the user can do about a file that does not open, by what is wrong
#: with it (review 2026-11-10: a file that asks for a password came back as
#: MuPDF's "document closed or encrypted", an empty one as its
#: EmptyFileError, and a PDF with no pages opened as a document of none).
OPEN_HINTS = {
    "password": ("these tools cannot enter a password. Ask the user to open "
                 "the file with its password, save or print it as a new PDF "
                 "without one, and give you that copy"),
    "empty": ("nothing was received for this file: the upload or download "
              "probably did not finish. Ask the user to send it again"),
    "no_pages": ("the file is incomplete or damaged. Ask the user to check "
                 "that it opens in a PDF viewer, and to export or send it "
                 "again"),
    "unreadable": ("ask the user to check that the file opens in a PDF "
                   "viewer, and to send it again, or to save it as a PDF if "
                   "it is another kind of file"),
}


def _cannot_open(source: str, exc: BaseException) -> ToolError:
    """The refusal for a file the document layer could not open: in plain
    words when MuPDF or the layer says the bytes are not a document (their
    own messages, "Failed to open stream", tell a reader nothing), else the
    error as it came."""
    if type(exc).__name__ in ("FileDataError", "EmptyFileError") \
            or isinstance(exc, ValueError):
        return ToolError(
            f"could not open '{source}' as a PDF or image: the file is "
            "damaged, incomplete or of another kind",
            hint=OPEN_HINTS["unreadable"])
    return ToolError(f"could not open '{source}' as a PDF or image: "
                     f"{type(exc).__name__}: {exc}")


def _default_resolver(source: str) -> Source:
    if os.path.isfile(source):
        return source
    raise ToolError(f"'{source}' is not a readable file path",
                    hint="pass the path of a PDF the host can read")


#: The reading options a host can ask a toolkit for, each off by default
#: (BACKLOG PL-09).
READING_OPTIONS: Tuple[str, ...] = (
    "column_warning", "continued_tables", "captions_on_every_page")
#: Those that are ``Document``'s own: a document opened with one on is
#: another document than the same file opened without it. (The captions
#: are the outline's option, asked at each ``document_roles`` call.)
_DOCUMENT_OPTIONS = READING_OPTIONS[:2]


class _Entry:
    #: The ``Document`` options the document was opened with.
    reading: Dict[str, bool] = dict.fromkeys(_DOCUMENT_OPTIONS, False)

    def __init__(self, handle: str, name: str, doc: Document,
                 path: Optional[str] = None):
        self.handle = handle
        self.name = name
        self.doc = doc
        #: The file this document was opened FROM, when it came from a file
        #: rather than from bytes — what a tool that WRITES must not write to.
        self.path = path
        self.lock = threading.RLock()


class ReviewToolkit:
    """LLM tools over planlens.document.

    Parameters
    ----------
    resolve_source : callable, optional
        Maps the ``source`` string the model passes to either PDF bytes or a
        readable file path. Hosts use it to resolve upload keys; the default
        accepts file paths only.
    look : callable, optional
        The host's look (:data:`Look`): ``(image, question, kind) -> str``,
        the model's text about the image. planlens makes no model call; a
        tool that needs to see an image (the host layer's ``find_like``,
        which reads every candidate, and its markup check,
        :mod:`planlens.review`) asks the host through this. ``None`` (the
        default): the tools that need it are not offered
        (:attr:`LOOK_TOOLS`, and :func:`planlens.review.specs.host_tool_names`
        for the host layer).
    max_chars : int
        Ceiling on every result :meth:`call_json` returns.
    max_open : int
        Documents kept open before the least recently used is closed.
    text_source_for : callable, optional
        ``(name, content_key) -> text_source or None``, to attach e.g. an
        :class:`~planlens.document.AzureLayout` when a document is opened.
    vision_hint : str, optional
        The host's instruction for how the model views a page or region —
        appended to every ``! look:`` line. Name the host's own vision tools
        here (for example a whole-page vision tool and a zoom tool that take
        the same ``source`` and displayed-frame box). Defaults to this
        toolkit's ``render_page`` / ``render_region``.
    output_dir : str, optional
        Where the render tools write PNG files, and where ``annotate_document``
        puts a marked-up copy whose ``output_path`` is relative. Defaults to a
        temporary directory created on first use.
    output_root : str, optional
        Confines every file a tool WRITES to one directory tree: a relative
        ``output_path`` resolves against it and anything escaping it is
        refused. A host that confines what may be read (the MCP server's
        ``--root``) sets this too, so the confinement covers both directions.
    image_view_hint : str, optional
        How the model views a PNG file the render tools wrote (a host with an
        image-analysis tool names it here, e.g. "analyze_image(path)").
    author : str, optional
        Who ``annotate_document`` attributes a comment to when the call names
        nobody — the app's own AI identity, so a reader can always tell a
        drafted comment from a person's.
    image_budget : str or ImageBudget, optional
        The vision model's image budget (a name in
        :data:`planlens.document.budget.BUDGETS`, e.g. ``"openai-original"``).
        Set, every render is the largest image that model looks at without
        shrinking it, and a zoom fills it; the result then tells the model
        the box convention its family reads locations in. ``None`` keeps the
        fixed sizes (about 2000 px a page, 200 dpi a region).
    image_format : str
        ``"png"`` (default), ``"jpeg"`` or ``"auto"`` (the smaller of the
        two: PNG for a vector drawing, JPEG for a scan) for the images the
        render tools make — ``auto`` keeps a conversation full of zooms
        inside request limits without blurring line art.
    sheet_tools : bool
        ``True`` also offers ``sheet_index``, ``check_cross_references``
        and ``check_schedule_marks`` (:data:`OPT_IN_TOOLS`): a drawing set's
        sheets from their title blocks, its callouts checked against them,
        and the marks on its sheets checked against its schedules; and
        ``open_document`` then returns the sheet index and the schedule
        check with the document map (:func:`sheets_at_open`), and every
        tool that takes ``pages`` / ``page`` also takes printed sheet
        numbers as ``sheets`` / ``sheet``
        (:mod:`planlens.tools.sheet_addresses`). Off by default, so a
        host's tool list and results are what they were until the host
        asks.
    drawing_tools : bool
        ``True`` also offers ``drawing_geometry`` (:data:`DRAWING_TOOLS`;
        BACKLOG DR-44): one page's dimensions, leaders, callouts, revision
        clouds and title block read from its drawn geometry, a fallback for
        a CAD sheet the text and the look have not settled. Off by default.
    dxf_plots : bool
        ``True`` opens a DXF (by its extension) as a one-page PDF plot of
        its model space (:func:`planlens.dxf.plot.dxf_to_pdf`; BACKLOG
        DR-19), so the page tools can look at it; ``open_document`` then
        says what the plot is (``plot``). Off by default: a DXF is refused
        as before. A callable is asked at each open (a host layer whose
        toolkit is shared by hosts that did and did not ask gives one that
        answers for the calling host).
    column_warning, continued_tables, captions_on_every_page : bool
        ``Document``'s reading options (:data:`READING_OPTIONS`; BACKLOG
        PL-09), each off by default: a warning on a page whose columns are
        drawn row by row (``read_document``), a note on a table that runs on
        to the next page (``read_document`` with tables), and captions read
        on every page for ``document_roles``' outline. A document opened
        with one of the first two on has its own handle, and a handle is
        answered only with the options of the call. A callable is asked at
        each call, as for ``dxf_plots``.
    """

    def __init__(self, resolve_source: Optional[Callable[[str], Source]] = None,
                 max_chars: int = DEFAULT_MAX_CHARS,
                 max_open: int = DEFAULT_MAX_OPEN,
                 text_source_for: Optional[Callable[[str, str], Any]] = None,
                 vision_hint: Optional[str] = None,
                 output_dir: Optional[str] = None,
                 image_view_hint: Optional[str] = None,
                 output_root: Optional[str] = None,
                 author: Optional[str] = None,
                 image_budget: Any = None,
                 image_format: str = "png",
                 look: Optional[Look] = None,
                 sheet_tools: bool = False,
                 drawing_tools: bool = False,
                 dxf_plots: Any = False,
                 column_warning: Any = False,
                 continued_tables: Any = False,
                 captions_on_every_page: Any = False,
                 plan_marks: bool = False):
        from planlens.document.budget import resolve_budget
        if max_chars < 1000:
            raise ValueError("max_chars below 1000 cannot hold a useful result")
        if image_format not in ("png", "jpeg", "auto"):
            raise ValueError("image_format must be 'png', 'jpeg' or 'auto'")
        self.image_budget = resolve_budget(image_budget)
        self.image_format = image_format
        #: What each image the render tools wrote shows, by its path — so a
        #: box the model reads off an image maps back onto the page.
        self._renders: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
        self.resolve_source = resolve_source or _default_resolver
        if look is not None and not callable(look):
            raise TypeError("look must be callable: (image, question, kind) "
                            "-> str")
        #: The host's look (:data:`Look`), or ``None``.
        self.look = look
        #: Whether the sheet tools are offered (:data:`OPT_IN_TOOLS`).
        self.sheet_tools = bool(sheet_tools)
        #: Whether the drawing tools are offered (:data:`DRAWING_TOOLS`).
        self.drawing_tools = bool(drawing_tools)
        #: Whether annotate_document is shown with the plan markups
        #: (:data:`planlens.tools.specs.PLAN_MARK_ANNOTATE_SPEC`); they are
        #: written either way.
        self.plan_marks = bool(plan_marks)
        #: Whether a DXF opens as a PDF plot of its model space.
        self.dxf_plots = (dxf_plots if callable(dxf_plots)
                          else bool(dxf_plots))
        #: The reading options asked for (:data:`READING_OPTIONS`): a bool,
        #: or a callable asked at each call.
        self._reading_options: Dict[str, Any] = dict(
            column_warning=column_warning, continued_tables=continued_tables,
            captions_on_every_page=captions_on_every_page)
        #: Pages read for their drawn geometry, by (handle, page): the
        #: document they were read from and its DrawingIR (a few, newest
        #: last), so a second question about a page does not read it again.
        self._drawn: "OrderedDict[Tuple[str, int], Tuple[Any, Any]]" = \
            OrderedDict()
        self.max_chars = int(max_chars)
        self.max_open = int(max_open)
        self.text_source_for = text_source_for
        self.vision_hint = (vision_hint if vision_hint is not None
                            else DEFAULT_VISION_HINT)
        self._output_dir = output_dir
        self._output_root = output_root
        self.author = author
        self.image_view_hint = (image_view_hint if image_view_hint is not None
                                else DEFAULT_IMAGE_VIEW_HINT)
        self._entries: "OrderedDict[str, _Entry]" = OrderedDict()
        self._by_key: Dict[str, str] = {}
        self._guard = threading.Lock()

    #: This toolkit's own tools that need the host's :attr:`look`, left out
    #: of :meth:`specs` and :attr:`tool_names` without one. None of the
    #: toolkit's own tools looks today (``find_like`` here is the image
    #: match alone); the tools that do are the host layer's
    #: (:data:`planlens.review.specs.LOOK_TOOLS`), served over this toolkit.
    LOOK_TOOLS: Tuple[str, ...] = ()

    #: Tools offered only by a toolkit built with ``sheet_tools=True``
    #: (:data:`planlens.tools.specs.SHEET_TOOL_SPECS`).
    OPT_IN_TOOLS: Tuple[str, ...] = ("sheet_index", "check_cross_references",
                                     "check_schedule_marks")

    #: Tools offered only by a toolkit built with ``drawing_tools=True``
    #: (:data:`planlens.tools.specs.DRAWING_TOOL_SPECS`).
    DRAWING_TOOLS: Tuple[str, ...] = ("drawing_geometry",)

    def _offered(self, name: str) -> bool:
        if name in self.OPT_IN_TOOLS:
            return self.sheet_tools
        if name in self.DRAWING_TOOLS:
            return self.drawing_tools
        return self.look is not None or name not in self.LOOK_TOOLS

    @staticmethod
    def _all_specs() -> List[Dict[str, Any]]:
        from planlens.tools.specs import (DRAWING_TOOL_SPECS,
                                          SHEET_TOOL_SPECS, TOOL_SPECS)
        return (list(TOOL_SPECS) + list(SHEET_TOOL_SPECS)
                + list(DRAWING_TOOL_SPECS))

    # -- publication ----------------------------------------------------------
    def specs(self, style: str = "anthropic") -> List[Dict[str, Any]]:
        """Tool definitions: ``anthropic`` (input_schema), ``openai``
        (type=function) or ``plain`` (name/description/parameters)."""
        from planlens.tools.sheet_addresses import with_sheet_args
        out = []
        for spec in self._all_specs():
            if not self._offered(spec["name"]):
                continue
            if self.plan_marks and spec["name"] == "annotate_document":
                from planlens.tools.specs import PLAN_MARK_ANNOTATE_SPEC
                spec = PLAN_MARK_ANNOTATE_SPEC
            if self.sheet_tools:
                spec = with_sheet_args(spec)
            if style == "anthropic":
                out.append({"name": spec["name"],
                            "description": spec["description"],
                            "input_schema": spec["parameters"]})
            elif style == "openai":
                out.append({"type": "function", "function": dict(spec)})
            elif style == "plain":
                out.append(dict(spec))
            else:
                raise ValueError("style must be anthropic, openai or plain")
        return out

    @property
    def tool_names(self) -> List[str]:
        return [s["name"] for s in self._all_specs()
                if self._offered(s["name"])]

    # -- dispatch ---------------------------------------------------------------
    def call(self, name: str, arguments: Optional[Dict[str, Any]] = None
             ) -> Dict[str, Any]:
        """Run one tool. Mistakes come back as ``{"error", "hint"}``."""
        arguments = dict(arguments or {})
        handler = getattr(self, f"_tool_{name}", None)
        if handler is None or name not in self.tool_names:
            return {"error": f"unknown tool '{name}'",
                    "hint": f"available tools: {self.tool_names}"}
        sheet_pages = None
        if self._sheets_on():
            arguments, sheet_pages, refused = self._sheet_addresses(
                handler, arguments)
            if refused is not None:
                return refused
        try:
            inspect.signature(handler).bind(**arguments)
        except TypeError as exc:
            return {"error": f"bad arguments for {name}: {exc}",
                    "hint": "check parameter names against the tool schema"}
        try:
            return self._with_sheet_pages(handler(**arguments), sheet_pages)
        except ToolError as exc:
            out = {"error": str(exc)}
            if exc.hint:
                out["hint"] = exc.hint
            return out
        except (IndexError, ValueError) as exc:   # page specs, int parsing
            return {"error": str(exc)}

    def call_json(self, name: str, arguments: Optional[Dict[str, Any]] = None,
                  max_chars: Optional[int] = None) -> str:
        """:meth:`call`, serialized, never longer than the limit.

        ``max_chars`` overrides the toolkit's limit for this call — a host
        that gives text-reading tools a larger budget than the rest passes it
        here.
        """
        limit = int(max_chars) if max_chars is not None else self.max_chars
        if limit < 1000:
            raise ValueError("max_chars below 1000 cannot hold a useful result")
        token = _CALL_LIMIT.set(limit)
        try:
            text = json.dumps(self.call(name, arguments), ensure_ascii=False,
                              separators=(",", ":"))
        finally:
            _CALL_LIMIT.reset(token)
        if len(text) <= limit:
            return text
        # Every tool budgets its own payload; reaching here is a defect, and
        # the model must get valid JSON saying what to do rather than a cut.
        return json.dumps({
            "error": f"{name} produced {len(text)} characters, over the "
                     f"{limit} limit",
            "hint": "narrow the request (fewer pages, a page range, a "
                    "pattern) and retry"})

    # -- sheet numbers as addresses (BACKLOG PL-37) ----------------------------
    def _sheets_on(self) -> bool:
        """Whether the call in progress serves the sheet tools: as the host
        layer set it for the call (:class:`sheets_at_open`), else
        :attr:`sheet_tools`."""
        on = _SHEETS_AT_OPEN.get()
        return self.sheet_tools if on is None else on

    def _sheet_addresses(self, handler: Callable[..., Any],
                         arguments: Dict[str, Any]):
        """``(arguments, sheet_pages, refusal)``: ``sheets`` / ``sheet``
        turned into the ``pages`` / ``page`` the document's sheet index reads
        them on (:func:`planlens.tools.sheet_addresses.resolve`), with the
        rows saying which (``[{"sheet", "page"}]``, with ``from`` where the
        number is the PDF's page label and no reading of the sheet; ``None`` when none was
        given); or a refusal (``{"error", "hint"}``) for a number the index
        does not hold, holds on more than one page, or that names other
        pages than a ``pages`` / ``page`` given beside it. A tool that takes
        no page keeps the argument, and is refused it as an unknown
        argument, as before."""
        from planlens.tools import sheet_addresses as sa
        takes = inspect.signature(handler).parameters
        arguments = dict(arguments)
        # one name for the other where the tool takes only the other's page
        # argument: the same sheet numbers, nothing guessed
        for one, other, page_arg in (("sheet", "sheets", "pages"),
                                     ("sheets", "sheet", "page")):
            if one in arguments and other not in arguments \
                    and page_arg in takes and len(set(sa.SHEET_ARGS)
                                                  & set(takes)) == 1:
                arguments[other] = arguments.pop(one)
        rows: List[Dict[str, Any]] = []
        for page_arg, sheet_arg in sa.SHEET_ARGS.items():
            if sheet_arg not in arguments or page_arg not in takes:
                continue
            value = arguments.pop(sheet_arg)
            if not sa.given(value):
                continue
            numbers, problem = sa.split_sheets(value)
            if problem is None and page_arg == "page" and len(numbers) > 1:
                problem = (f"it names one sheet, not {len(numbers)}"
                           + ("; give sheets for several"
                              if "pages" in takes else ""))
            if problem is None and not arguments.get("handle"):
                problem = "it needs handle, the document whose sheet it is"
            if problem is not None:
                return arguments, None, {"error": f"{sheet_arg}: {problem}",
                                         "hint": sa.OTHER_WAYS}
            try:
                entry = self._entry(arguments["handle"])
                with entry.lock:
                    index = entry.doc.sheet_index()
                    n_pages = entry.doc.n_pages
            except ToolError as exc:
                refusal = {"error": str(exc)}
                if exc.hint:
                    refusal["hint"] = exc.hint
                return arguments, None, refusal
            except Exception as exc:  # noqa: BLE001 - said, never raised
                return arguments, None, {
                    "error": (f"the sheet index could not be read: "
                              f"{type(exc).__name__}: {exc}")[:300],
                    "hint": "give pages (0-based) or pdf_pages (1-based) "
                            "instead"}
            found, refusal = sa.resolve(index, numbers, sheet_arg)
            if refusal is not None:
                return arguments, None, refusal
            pages = sorted({page for _number, page in found})
            beside = arguments.get(page_arg)
            if beside not in (None, "", [], ()):
                try:
                    named = (sorted(set(parse_pages(beside, n_pages)))
                             if page_arg == "pages" else [int(beside)])
                except (TypeError, ValueError, IndexError):
                    named = None
                if named != pages:
                    # as the caller gave it: pdf_pages, 1-based, where a
                    # host layer turned that into pages
                    said_arg, said = (_PAGES_AS_GIVEN.get() or {}).get(
                        page_arg, (page_arg, beside))
                    return arguments, None, {
                        "error": (f"{said_arg} {said!r} and {sheet_arg} "
                                  f"{', '.join(numbers)} name different "
                                  f"pages (the sheet index reads "
                                  f"{', '.join(numbers)} on "
                                  f"{sa.pages_text(pages)})"),
                        "hint": f"give one of them, {said_arg} or "
                                f"{sheet_arg}"}
            arguments[page_arg] = (",".join(str(p) for p in pages)
                                   if page_arg == "pages" else pages[0])
            # a number the index took from the PDF's page label is not a
            # reading of the sheet (a scan), and the file's labels can name
            # another page: said, in the words of the index's own rows
            label, _short, words = self.SHEET_FROM[0]
            labelled = {r.page for r in index.indexed
                        if (r.how or "").startswith(label)}
            rows.extend(dict({"sheet": number, "page": page},
                             **({"from": words} if page in labelled
                                else {}))
                        for number, page in found)
        return arguments, (rows or None), None

    def _with_sheet_pages(self, out: Any,
                          rows: Optional[List[Dict[str, Any]]]) -> Any:
        """``out`` with ``sheet_pages`` (the page each sheet number given is
        read on) when the call gave sheet numbers, ``out`` is no error, and
        the rows still fit the call's size limit; ``out`` as it is
        otherwise."""
        if not rows or not isinstance(out, dict) or "error" in out:
            return out
        added = dict(out)
        added["sheet_pages"] = rows
        try:
            size = len(json.dumps(added, ensure_ascii=False,
                                  separators=(",", ":")))
        except (TypeError, ValueError):
            return out
        limit = _CALL_LIMIT.get() or self.max_chars
        # room for the viewer's page number a host layer adds to each row
        return added if size + 16 * len(rows) <= limit else out

    # -- documents --------------------------------------------------------------
    def _content_key(self, resolved: Source) -> str:
        if isinstance(resolved, (bytes, bytearray)):
            return "sha1:" + hashlib.sha1(resolved).hexdigest()
        st = os.stat(resolved)
        return f"path:{os.path.abspath(resolved)}:{st.st_mtime_ns}:{st.st_size}"

    def _reading(self) -> Dict[str, bool]:
        """The reading options of the call in progress."""
        return {name: bool(on() if callable(on) else on)
                for name, on in self._reading_options.items()}

    def _document_options(self) -> Dict[str, bool]:
        reading = self._reading()
        return {name: reading[name] for name in _DOCUMENT_OPTIONS}

    def open(self, source: str) -> _Entry:
        resolved = self.resolve_source(source)
        key = self._content_key(resolved)
        asked = self._document_options()
        # read with an option on, it is another document: an open that did
        # not ask never finds it (nothing is added with every option off)
        key += "".join(f":{name}" for name in _DOCUMENT_OPTIONS
                       if asked[name])
        in_memory = isinstance(resolved, (bytes, bytearray))
        from planlens.dxf.plot import is_dxf
        plots = (self.dxf_plots() if callable(self.dxf_plots)
                 else self.dxf_plots)
        plotted = bool(plots) and (
            is_dxf(source) or (not in_memory and is_dxf(resolved)))
        if plotted:
            # a plot is another document than the file it was made from:
            # an open that does not plot never finds it
            key += ":dxf-plot"
        #: The DXF file a plot is made from (``None`` for one given as bytes).
        plotted_path = (os.path.abspath(str(resolved))
                        if plotted and not in_memory else None)
        with self._guard:
            handle = self._by_key.get(key)
            if handle and handle in self._entries:
                self._entries.move_to_end(handle)
                return self._entries[handle]
            name = os.path.basename(source) or source
            text_source = (self.text_source_for(name, key)
                           if self.text_source_for else None)
            if not (len(resolved) if in_memory
                    else os.path.getsize(resolved)):
                raise ToolError(
                    f"could not open '{source}': the file is empty (0 bytes)",
                    hint=OPEN_HINTS["empty"])
            if plotted:
                resolved = self._dxf_plot(source, resolved, in_memory)
                in_memory = True
            try:
                if in_memory:
                    doc = Document(content=bytes(resolved), name=name,
                                   text_source=text_source, **asked)
                else:
                    doc = Document(filepath=resolved, name=name,
                                   text_source=text_source, **asked)
            except Exception as exc:
                raise _cannot_open(source, exc)
            # A document that opens but cannot be read is refused here, with
            # what is wrong, before it gets a handle that answers nothing.
            wrong = ("password" if doc.needs_password
                     else "no_pages" if doc.n_pages < 1 else None)
            if wrong:
                doc.close()
                raise ToolError(
                    f"could not open '{source}': "
                    + ("the file is protected with a password"
                       if wrong == "password" else "the PDF has no pages"),
                    hint=OPEN_HINTS[wrong])
            handle = "doc_" + hashlib.sha1(key.encode()).hexdigest()[:10]
            entry = _Entry(handle, name, doc,
                           path=(None if isinstance(resolved, (bytes, bytearray))
                                 else str(resolved)))
            entry.source = source
            entry.reading = asked
            #: What the document was made from, when it is not the file
            #: itself (``"dxf"``: a plot of its model space).
            entry.plotted_from = "dxf" if plotted else None
            #: The file that plot was made from: the document's own pages
            #: are the plot's, held in memory, so ``path`` is ``None``, and
            #: this is what a tool that WRITES must not write to instead.
            entry.plotted_path = plotted_path
            self._entries[handle] = entry
            self._by_key[key] = handle
            while len(self._entries) > self.max_open:
                _, old = self._entries.popitem(last=False)
                self._by_key = {k: h for k, h in self._by_key.items()
                                if h != old.handle}
                with old.lock:
                    old.doc.close()
            return entry

    @staticmethod
    def _dxf_plot(source: str, resolved: Source, in_memory: bool) -> bytes:
        """The PDF plot of the DXF ``resolved`` (bytes or a path), or a
        ToolError saying in plain words why there is none."""
        from planlens.dxf.plot import dxf_to_pdf
        try:
            if in_memory:
                return dxf_to_pdf(content=bytes(resolved))
            return dxf_to_pdf(filepath=str(resolved))
        except ValueError as exc:
            raise ToolError(f"could not plot '{source}': {exc}")
        except Exception as exc:  # noqa: BLE001 - ezdxf's own errors
            raise ToolError(
                f"could not plot '{source}': it is not a DXF ezdxf can read "
                f"({type(exc).__name__})",
                hint="ask the user for a PDF plot of the drawing, or read "
                     "its text with read_document")

    def _entry(self, handle: str) -> _Entry:
        with self._guard:
            entry = self._entries.get(handle)
            if entry is None:
                raise ToolError(
                    f"unknown document handle '{handle}'",
                    hint=("call open_document first; open handles: "
                          f"{list(self._entries) or 'none'}"))
            self._entries.move_to_end(handle)
        if entry.reading != self._document_options():
            # opened with other reading options than this call's (a toolkit
            # shared by hosts that did and did not ask): the call is
            # answered from the same source read with its own
            return self.open(getattr(entry, "source", None) or handle)
        return entry

    def document_name(self, handle: str) -> Optional[str]:
        """The file name a handle was opened under, or None if it is not open.

        A host that names an OUTPUT file after the document it is marking up
        has nothing else to get it from: a handle is a hash of the content.
        """
        with self._guard:
            entry = self._entries.get(handle)
            return entry.name if entry is not None else None

    def forget(self, path: str) -> List[str]:
        """Close every open document read from ``path`` and drop its handles.

        A host calls it when it deletes, replaces or rewrites a file the model
        has open (an upload removed, a marked-up copy written over), so the
        file handle is released and the next ``open_document`` reads the file
        as it now is. ``path`` is matched against the file a document was
        opened from (for a DXF opened as a plot, the DXF the plot was made
        from) and against the ``source`` string it was opened under.
        Returns the handles closed (empty when none was open).
        """
        def norm(p: str) -> str:
            # Windows paths compare case-insensitively
            return os.path.normcase(os.path.abspath(p))

        target = norm(path)
        dropped: List[_Entry] = []
        with self._guard:
            for handle, entry in list(self._entries.items()):
                made_from = getattr(entry, "plotted_path", None)
                if ((entry.path and norm(entry.path) == target)
                        or (made_from and norm(made_from) == target)
                        or getattr(entry, "source", None) == path):
                    del self._entries[handle]
                    dropped.append(entry)
            if dropped:
                gone = {e.handle for e in dropped}
                self._by_key = {k: h for k, h in self._by_key.items()
                                if h not in gone}
        # Closed outside the toolkit's guard: a long read on one document
        # holds its lock, and must not stall every other tool meanwhile.
        for entry in dropped:
            with entry.lock:
                entry.doc.close()
        return [e.handle for e in dropped]

    def close(self) -> None:
        with self._guard:
            for entry in self._entries.values():
                with entry.lock:
                    entry.doc.close()
            self._entries.clear()
            self._by_key.clear()
            self._drawn.clear()

    # -- rendering (for hosts that hand images to the model themselves) ---------
    def render(self, handle: str, page: int, bbox=None, dpi=None,
               marks=None, pad_frac: float = 0.1):
        """Image bytes + info for a page or region (see
        :meth:`Document.render`), at this toolkit's image budget and format."""
        entry = self._entry(handle)
        with entry.lock:
            return entry.doc.render(page, bbox=bbox, dpi=dpi, marks=marks,
                                    pad_frac=pad_frac,
                                    budget=self.image_budget,
                                    fmt=self.image_format)

    def _resolve_output(self, output_path: str) -> str:
        """Where a tool that WRITES a document file may put it.

        A relative path goes into :attr:`output_dir`, beside the PNGs the
        render tools write; an absolute path is honoured, because a host that
        names one has already decided where its files belong (the app resolves
        the model's bare filename into the conversation's folder before the
        call reaches here). ``output_root`` overrides both and confines every
        write to one tree.
        """
        path = os.path.expanduser(str(output_path or "").strip())
        if not path:
            raise ToolError("output_path is required",
                            hint="name the file to write, e.g. "
                                 "'<document>_marked.pdf'")
        if self._output_root is not None:
            base = os.path.realpath(self._output_root)
            full = os.path.realpath(os.path.join(base, path))
            if full != base and not full.startswith(base + os.sep):
                raise ToolError(
                    f"'{output_path}' is outside the directory this server may "
                    f"write to", hint=f"pass a path inside {base}")
            return full
        if os.path.isabs(path):
            return path
        if self._output_dir is None:
            self._output_dir = tempfile.mkdtemp(prefix="planlens_")
        os.makedirs(self._output_dir, exist_ok=True)
        return os.path.join(self._output_dir, path)

    def _write_image(self, data: bytes, handle: str,
                     info: Dict[str, Any]) -> str:
        if self._output_dir is None:
            self._output_dir = tempfile.mkdtemp(prefix="planlens_")
        os.makedirs(self._output_dir, exist_ok=True)
        stem = f"{handle}_p{info['page']}_" + "_".join(
            str(int(round(v))) for v in info["clip"])
        ext = ".jpg" if info.get("format") == "jpeg" else ".png"
        path = os.path.join(self._output_dir, stem + ext)
        with open(path, "wb") as fh:
            fh.write(data)
        self._renders[path] = {"handle": handle, "page": info["page"],
                               "clip": list(info["clip"]),
                               "width_px": info["width_px"],
                               "height_px": info["height_px"]}
        self._renders.move_to_end(path)
        while len(self._renders) > MAX_REMEMBERED_RENDERS:
            self._renders.popitem(last=False)
        return path

    def _image_note(self, info: Dict[str, Any]) -> str:
        """How the model reads a location off this image and zooms on it."""
        units = self.image_budget.box_units if self.image_budget else "px"
        how = ("a 0-999 grid over the image" if units == "norm1000"
               else "pixels of this image")
        note = (f"image is {info['width_px']}x{info['height_px']} px, origin "
                f"top-left; to zoom on something seen in it, call "
                f"render_region(image=<this image_path>, image_box=[x0, y0, "
                f"x1, y1], box_units='{units}') with the box in {how}")
        return note + self._legibility_note(info)

    @staticmethod
    def _legibility_note(info: Dict[str, Any]) -> str:
        """A warning when the page's small lettering is too small to read in
        this image — with the two ways round it: the text layer, and a zoom
        window small enough to bring the lettering up to size."""
        text_px = info.get("text_px")
        if text_px is None and info.get("text_chars", 1 << 30) < 40:
            return ("; ! this page's lettering is not in its text layer "
                    "(drawn as lines by CAD, or scanned): text search cannot "
                    "see it. To read small lettering, zoom with "
                    "render_region. Never conclude something is absent from "
                    "a whole-sheet view")
        if not text_px or text_px >= LEGIBLE_TEXT_PX:
            return ""
        x0, y0, x1, y1 = info["clip"]
        window = min(x1 - x0, y1 - y0) * float(text_px) / TARGET_TEXT_PX
        return (f"; ! the page's small lettering is only ~{text_px:g} px tall "
                f"in this image — too small to read reliably: read the words "
                f"with read_document(handle, page={info['page']}) (the text "
                f"layer is exact), and to SEE a detail zoom with "
                f"render_region on a window about {max(20, round(window)):g} "
                f"pt across. Do not report it as unreadable before zooming")

    # -- tools --------------------------------------------------------------------
    def _budget(self, reserve: int = 600) -> int:
        limit = _CALL_LIMIT.get()
        return (limit if limit is not None else self.max_chars) - reserve

    def _look(self, statements) -> List[str]:
        """Advice statements with the host's how-to-view instruction."""
        out = list(statements)
        if out and self.vision_hint:
            out[-1] = out[-1] + " — " + self.vision_hint
        return out

    def _tool_open_document(self, source: str) -> Dict[str, Any]:
        entry = self.open(source)
        doc = entry.doc
        with entry.lock:
            summaries = doc.page_map()
            markups = doc.markups()
            toc = doc.toc()
            meta = doc.metadata
        by_kind: Dict[str, List[int]] = {}
        for s in summaries:
            by_kind.setdefault(s.kind, []).append(s.page)
        authors: Dict[str, int] = {}
        for m in markups:
            authors[m.author or "(no author)"] = authors.get(
                m.author or "(no author)", 0) + 1
        out: Dict[str, Any] = {
            "handle": entry.handle,
            # The name the CALLER used this time, not the one the cached
            # document was first opened under: a host resolves it against
            # this conversation's uploads, and the same bytes can arrive under
            # different names in different conversations.
            "source": source,
            "name": entry.name,
            "kind": doc.source_kind,
            "n_pages": doc.n_pages,
            "pages_by_kind": {k: compact_ranges(v) for k, v in by_kind.items()},
        }
        if getattr(entry, "plotted_from", None) == "dxf":
            from planlens.dxf.plot import PLOT_NOTE
            out["plot"] = PLOT_NOTE
        # This dict IS the JSON the host receives, so measure everything
        # against the whole limit rather than reserving a flat guess for the
        # parts still to come: the look line below carries the HOST's own
        # vision instruction and can be any length, and the row blocks are as
        # long as the document's segments, bookmarks and sheet labels happen
        # to be. A flat reserve is how this result quietly grew past the limit
        # and came back to the model as "over the limit" with no handle in it.
        ceiling = self._budget(0)
        if json_len(out) > ceiling:
            # Not even the map fits. The handle is the one thing the caller
            # cannot continue without, so keep it and name the tools that
            # report the rest in pages.
            return {"handle": entry.handle, "n_pages": doc.n_pages,
                    "truncated": ("the document map does not fit this size "
                                  "limit; call document_page_map and "
                                  "document_structure for it")}

        def add(key: str, value: Any) -> None:
            # Optional facts, in priority order: each is kept only if the
            # result still fits, so a tight limit trims the tail, never the
            # handle and the map.
            if value in (None, "", [], {}):
                return
            trial = dict(out)
            trial[key] = value
            if json_len(trial) <= ceiling:
                out[key] = value

        def add_rows(key: str, items: List[Any], room: int,
                     to_payload: Callable[[Any], Any] = lambda x: x,
                     more: Optional[Callable[[int], str]] = None) -> None:
            """Rows under ``key`` — only rows that fit, and the count dropped.

            ``fit_items`` returns one payload even when it is larger than the
            budget, so a caller paging through a cursor can never stall. There
            is no cursor here (``next`` names the tool that pages), so an
            oversized row must be dropped rather than sent past the host's
            limit. Each candidate list is measured as the whole result,
            truncation note included, and shortened until it fits.
            """
            if not items:
                return
            rows, _ = fit_items(items, max(0, room), to_payload=to_payload)
            while rows:
                trial = dict(out)
                trial[key] = rows
                if len(rows) < len(items) and more is not None:
                    trial[key + "_truncated"] = more(len(items) - len(rows))
                if json_len(trial) <= ceiling:
                    out.update(trial)
                    return
                rows = rows[:-1]

        view = [s.page for s in summaries if to_view(s)]
        add("pages_to_view", compact_ranges(view))
        if markups:
            add("markups", {"n": len(markups),
                            "pages": compact_ranges(m.page for m in markups),
                            "by_author": authors})
        dups = [s.page for s in summaries if s.duplicate_of is not None]
        add("duplicate_pages", compact_ranges(dups))
        # Two different failures, kept apart because the answer differs: one
        # page has nothing to read, the other has something that is not what
        # the page says. Both are offered to OCR; only the second can mislead
        # a model that reads it without looking.
        add("pages_without_text_layer", compact_ranges(
            s.page for s in summaries
            if s.evidence.get("needs_ocr") and s.text_reliable))
        add("pages_with_unreliable_text", compact_ranges(
            s.page for s in summaries if not s.text_reliable))
        add("pages_with_hidden_cad_text", compact_ranges(
            s.page for s in summaries if s.n_cad_text))
        add("coordinates", "PDF points, displayed page frame: top-left "
                           "origin, y down; pages are 0-based")
        add("next", "document_structure for the constituent documents and "
                    "their printed page numbers; document_page_map for "
                    "per-page detail; search_document to find a topic; "
                    "read_document to read pages; document_markups for the "
                    "review record; render_page_thumbnails to see the whole "
                    "document at a glance")
        if view:
            add("pages_to_view_note", self._look([
                "these pages are drawings, scans, figures or forms, and "
                "every page 11 x 17 in or larger is among them whatever its "
                "text: a drawing's content is in its picture, so view them; "
                "read_document also returns whatever text layer a page has. "
                "pages_by_kind classes a page by its content, so a titled "
                "sheet can be classed text or mixed; a smaller page left off "
                "this list can still hold a drawing"])[0])
        on = _SHEETS_AT_OPEN.get()
        if on if on is not None else self.sheet_tools:
            # the sheet tools asked for: the sheet index and the schedule
            # check come with the map, so the agent holds both sides of
            # every schedule without choosing to call a tool
            try:
                block = self._sheets_at_open(
                    entry, (ceiling - json_len(out)) * 3 // 4)
            except Exception as exc:          # noqa: BLE001 - never the open
                block = {"sheet_index": {
                    "error": f"the sheet index could not be read: "
                             f"{type(exc).__name__}: {exc}"[:300]}}
            for key, value in block.items():
                add(key, value)
        add("metadata", {k: meta[k] for k in
                         ("title", "author", "subject", "creator", "producer")
                         if meta.get(k)})
        with entry.lock:
            segs = doc.segments()
        if segs:
            brief = [{"id": g["id"], "pages": g["pages"], "title": g["title"]}
                     for g in segs]
            # Half the room left, so bookmarks and sheet labels below still
            # have some; add_rows enforces the ceiling either way.
            add_rows("segments", brief, (ceiling - json_len(out)) // 2,
                     more=lambda n: f"{n} more; see document_structure")
        if toc:
            add_rows("toc", list(toc), (ceiling - json_len(out)) // 2,
                     more=lambda n: f"{n} more entries")
        sheets = [s for s in summaries if s.kind == "drawing_sheet" and s.label]
        if sheets:
            add_rows("drawing_sheets", sheets, ceiling - json_len(out) - 60,
                     to_payload=lambda s: {"page": s.page, "label": s.label},
                     more=lambda n: f"{n} more; see document_page_map")
        return out

    def _tool_document_page_map(self, handle: str, pages: Any = None,
                                kind: Optional[str] = None,
                                with_evidence: bool = False) -> Dict[str, Any]:
        entry = self._entry(handle)
        with entry.lock:
            wanted = parse_pages(pages, entry.doc.n_pages)
            summaries = entry.doc.page_map(wanted)
        if kind:
            summaries = [s for s in summaries if s.kind == kind]

        def row(s):
            d = s.to_dict(detail=with_evidence)
            if not with_evidence and s.evidence.get("needs_ocr"):
                d["needs_ocr"] = True
            # The sheet's place in the set ("3 of 24"), kept apart from its
            # number ("sheet"): a count is never a sheet number (PL-37).
            count = s.evidence.get("sheet_count")
            if count:
                d["sheet_count"] = count
                if with_evidence:
                    d["evidence"].pop("sheet_count", None)
            if to_view(s):
                d["look"] = True
            return d

        rows, nxt = fit_items(summaries, self._budget(300), to_payload=row)
        out: Dict[str, Any] = {"handle": handle, "rows": rows}
        if any(r.get("look") for r in rows):
            out["look"] = self._look(["pages marked look are drawings, "
                                      "scans, figures, forms or pages 11 x "
                                      "17 in or larger: view them"])[0]
        if nxt is not None:
            out["next_pages"] = compact_ranges(s.page for s in summaries[nxt:])
        return out

    def _tool_read_document(self, handle: str, pages: Any = None,
                            start_line: int = 0, with_locations: bool = False,
                            include_tables: bool = True,
                            include_markups: bool = True) -> Dict[str, Any]:
        entry = self._entry(handle)
        budget = self._budget()
        out_rows: List[str] = []
        used = 0
        content_rows = 0         # rows other than page headers/markers
        returned: List[int] = []
        cursor: Optional[Dict[str, Any]] = None
        with entry.lock:
            wanted = parse_pages(pages, entry.doc.n_pages)
            for n, index in enumerate(wanted):
                pc = entry.doc.page(index, tables=include_tables)
                summary = entry.doc.summary(index)
                rows = render_page(pc, summary,
                                   include_tables=include_tables,
                                   include_markups=include_markups,
                                   with_locations=with_locations,
                                   advice=self._look(page_advice(summary, pc)))
                first = start_line if n == 0 else 0
                if first >= len(rows):
                    raise ToolError(
                        f"start_line {first} is past the end of page {index} "
                        f"({len(rows)} lines)")
                if first:
                    out_rows.append(f"=== page {index} continued from line "
                                    f"{first} ===")
                for i in range(first, len(rows)):
                    row = rows[i]
                    # Serialized size: quotes and escapes count, and the
                    # joining newline becomes the two characters "\n".
                    size = json_len(row)
                    if used + size > budget:
                        if content_rows == 0 and i > 0:
                            # Nothing but a page header or continuation
                            # marker is out yet, so this line cannot fit in
                            # ANY call: cut it to the room left and mark the
                            # cut, instead of handing back a cursor that
                            # points at the same line forever.
                            room = budget - used
                            keep = max(0, room - 60)
                            while True:
                                row = (rows[i][:keep] + " ...[line cut: "
                                       "longer than the limit]")
                                if json_len(row) <= room or keep == 0:
                                    break
                                keep = int(keep * 0.9)
                            size = json_len(row)
                        elif out_rows:
                            cursor = {"pages": compact_ranges(wanted[n:]),
                                      "start_line": i}
                            break
                    out_rows.append(row)
                    used += size
                    if i > 0:
                        content_rows += 1
                if cursor:
                    if i > first:
                        returned.append(index)
                    break
                returned.append(index)
        out: Dict[str, Any] = {"handle": handle,
                               "pages_returned": compact_ranges(returned),
                               "text": "\n".join(out_rows)}
        if cursor:
            out["next"] = cursor
            out["note"] = ("output reached the size limit; call read_document "
                           "again with the 'next' pages and start_line")
        return out

    def _tool_search_document(self, handle: str, pattern: str,
                              pages: Any = None, regex: bool = False,
                              case_sensitive: bool = False,
                              include_markups: bool = True,
                              max_hits: int = 100, fuzzy: bool = False,
                              min_score: int = DEFAULT_FUZZY_MIN_SCORE
                              ) -> Dict[str, Any]:
        if not pattern:
            raise ToolError("pattern is empty")
        entry = self._entry(handle)
        try:
            with entry.lock:
                res = entry.doc.search(pattern, pages=pages, regex=regex,
                                       case_sensitive=case_sensitive,
                                       include_markups=include_markups,
                                       max_hits=max(1, min(int(max_hits), 500)),
                                       fuzzy=bool(fuzzy),
                                       min_score=int(min_score))
        except re.error as exc:
            raise ToolError(f"invalid regular expression: {exc}",
                            hint="pass regex=false for a literal search")
        except ImportError as exc:
            raise ToolError(str(exc),
                            hint="retry without fuzzy for an exact search")
        hits = res["hits"]
        out = {"handle": handle, "pattern": pattern, "n_hits": res["n_hits"],
               "pages_with_hits": {str(k): v for k, v in
                                   res["pages_with_hits"].items()},
               "hits": hits}
        if res.get("fuzzy"):
            out["fuzzy"] = True
            out["min_score"] = res["min_score"]
            out["note"] = ("approximate matches, best score first; a hit's "
                           "score is 0-100 and its source says which "
                           "extractor read the text")
        # Text search cannot read a page without a usable text layer: say
        # which pages in the searched range those are, so a miss there is not
        # taken as absence. Only those (PL-39): a drawing sheet with a full
        # text layer was searched, and a page this search found hits on was
        # plainly read; listing either told a model the opposite. A drawing
        # whose only text is its title block stays listed: its lettering is
        # strokes the search never saw (PL-39 review).
        hit_pages = {int(k) for k in res["pages_with_hits"]}
        with entry.lock:
            unread = [s.page for s in entry.doc.page_map(pages)
                      if s.page not in hit_pages
                      and no_text_layer(s, entry.doc)]
        if unread:
            out["pages_not_searchable_as_text"] = compact_ranges(unread)
            if not hits:
                out["hint"] = self._look([
                    "no text hit; the pages listed have no usable text "
                    "layer (a scan, or lettering drawn as strokes), so the "
                    "term may be on one of them"])[0]
        # A literal pattern holding "|" is matched as that character: say
        # that regex=true reads it as "or" (PL-39), before any other tip.
        if "|" in pattern and not regex and not fuzzy:
            bar = ('the pattern holds "|", which this search matched as '
                   'that character; to find either term, search again with '
                   'regex=true, which reads "|" as "or"')
            out["hint"] = (bar + " — " + out["hint"] if out.get("hint")
                           else bar)
        # An exact miss has two explanations, and the model should hear both:
        # the text is not there, or the text is there with a letter wrong.
        # Only offered when rapidfuzz is actually installed — advice that
        # would raise is worse than none.
        if not fuzzy and not hits and fuzzy_search_available():
            tip = ("retry with fuzzy=true if the term may be spelled "
                   "differently or was read with a wrong letter (optical or "
                   "stroke-plotted text); for a word under 8 letters also "
                   "pass min_score=75")
            out["hint"] = (out["hint"] + " — " + tip if out.get("hint")
                           else tip)
        if not hits and not regex and len(pattern.split()) >= 3:
            # each page is searched on its own (PL-46 (3))
            tip = ("a phrase that runs across a page break is not found, as "
                   "each page is searched on its own: search for its first "
                   "or last few words")
            out["hint"] = (out["hint"] + " — " + tip if out.get("hint")
                           else tip)
        if res["truncated"]:
            out["max_hits_reached"] = True
        return self._fit_hits(out)

    def _fit_hits(self, out: Dict[str, Any]) -> Dict[str, Any]:
        """A search result inside the size limit: as it is when it fits,
        else the first hits that do, with how many were left out and how to
        see them.

        Measured as the whole result, the way ``open_document``'s is. The
        hits used to be fitted into the limit less a flat 500 characters
        for everything else, and a search with hits on many pages (their
        per-page counts alone ran past that) came back as "over the limit"
        with no hit in it (review 2026-11-10).
        """
        ceiling = self._budget(0)
        if json_len(out) <= ceiling or not out["hits"]:
            return out
        hits, per_page = out["hits"], out["pages_with_hits"]
        # The statement that the list was cut goes before the list.
        cut: Dict[str, Any] = {k: out[k] for k in ("handle", "pattern",
                                                   "n_hits")}
        cut["hits_omitted_for_size"] = len(hits)
        cut["hint"] = ""
        cut["pages_with_hits"] = per_page
        if json_len(per_page) > ceiling // 4:
            # Counts for the first pages that fit a quarter of the limit; the
            # other pages with hits as ranges, which is what narrows a search.
            listed: Dict[str, int] = {}
            for page, n in per_page.items():
                if json_len(listed) + len(page) + len(str(n)) + 4 \
                        > ceiling // 4:
                    break
                listed[page] = n
            rest = compact_ranges(int(p) for p in per_page if p not in listed)
            if len(rest) > ceiling // 6:
                rest = rest[:ceiling // 6].rsplit(",", 1)[0] + ",..."
            cut["pages_with_hits"] = listed
            cut["pages_with_hits_not_listed"] = rest
        cut.update((k, v) for k, v in out.items()
                   if k not in cut and k != "hits")
        cut["hits"] = []

        def said(shown: int) -> str:
            return (f"the hit list was cut to fit the result size limit: it "
                    f"holds the first {shown} of {len(hits)} hits. To see "
                    f"the others, search again with pages= set to the pages "
                    f"you need (pages_with_hits counts the hits on each "
                    f"page), or with a longer pattern")

        cut["hint"] = said(len(hits))            # as long as it can be
        room = ceiling - json_len(cut)
        rows, _ = fit_items(hits, room)
        if rows and json_len(rows) > room:
            # fit_items returns one item whatever its size: a regular
            # expression can match a whole block.
            rows = [self._cut_hit(rows[0], room - 2)]
        cut["hits"] = rows
        if len(rows) < len(hits):
            cut["hits_omitted_for_size"] = len(hits) - len(rows)
            cut["hint"] = said(len(rows))
        else:                    # every hit is in it: the list was not cut
            del cut["hits_omitted_for_size"], cut["hint"]
        return cut

    @staticmethod
    def _cut_hit(hit: Dict[str, Any], room: int) -> Dict[str, Any]:
        """``hit`` with its match and snippet cut until it fits ``room``
        characters, each cut marked."""
        hit = dict(hit)
        keep = max(40, room // 3)
        while json_len(hit) > room and keep >= 20:
            for key in ("snippet", "match"):
                text = str(hit.get(key) or "")
                if len(text) > keep:
                    hit[key] = text[:keep] + " ...[cut: longer than the limit]"
            keep //= 2
        return hit

    def _tool_find_quantities(self, handle: str, pages: Any = None,
                              kinds: Any = None, units: Any = None,
                              include_markups: bool = True,
                              offset: int = 0) -> Dict[str, Any]:
        entry = self._entry(handle)
        kind_list = [kinds] if isinstance(kinds, str) else kinds
        unit_list = [units] if isinstance(units, str) else units
        bad = [k for k in (kind_list or []) if k not in QUANTITY_KINDS]
        if bad:
            raise ToolError(f"unknown quantity kind(s) {bad}",
                            hint=f"kinds are: {list(QUANTITY_KINDS)}")
        with entry.lock:
            mentions = entry.doc.quantities(
                pages=pages, kinds=kind_list, units=unit_list,
                include_markups=include_markups)
        if offset < 0 or (mentions and offset >= len(mentions)):
            raise ToolError(f"offset {offset} is outside 0-{len(mentions) - 1}")
        # A quantity printed inside a drawing, a scan or a figure is ink, not
        # text, so this tool cannot see it — the same caveat search carries.
        with entry.lock:
            unread = [s.page for s in entry.doc.page_map(pages)
                      if s.kind in VIEW_KINDS]
        trailer: Dict[str, Any] = {
            "note": ("no stated quantity on these pages; a number without a "
                     "unit is not reported") if not mentions else
                    ("each row is: page, value (and 'to' value for a range), "
                     "kind, qualifier, the raw wording, and where it is; "
                     "units are as the page wrote them and nothing was "
                     "converted")}
        if unread:
            trailer["pages_not_searchable_as_text"] = compact_ranges(unread)
            trailer["look"] = self._look([
                "the pages listed are scans, figures or drawing sheets: the "
                "numbers printed on them are ink, not text, so a value "
                "missing here may still be on one of them"])[0]
        # Measure the fixed parts instead of reserving a flat guess for them:
        # the look line carries the HOST's own vision instruction and can be
        # any length, so a constant reserve is how a result quietly grows past
        # the limit the host set.
        head = {"handle": handle, "n_mentions": len(mentions)}
        fixed = json_len(head) + json_len(trailer) + 40
        room = self._budget(0) - fixed
        if room < 200 and "note" in trailer:
            del trailer["note"]             # the rows matter more than the gloss
            room = self._budget(0) - json_len(head) - json_len(trailer) - 40
        rows, nxt = fit_items(mentions, max(0, room),
                              to_payload=render_quantity, start=offset)
        out: Dict[str, Any] = dict(head)
        out["quantities"] = rows
        if nxt is not None:
            out["next_offset"] = nxt
        out.update(trailer)
        return out

    def _tool_document_markups(self, handle: str, pages: Any = None,
                               author: Optional[str] = None,
                               offset: int = 0) -> Dict[str, Any]:
        entry = self._entry(handle)
        with entry.lock:
            markups = entry.doc.markups(pages=pages, author=author)
            labels = {m.page: entry.doc.label(m.page) for m in markups}
        if offset < 0 or (markups and offset >= len(markups)):
            raise ToolError(f"offset {offset} is outside 0-{len(markups) - 1}")

        def row(m):
            lab = labels.get(m.page)
            return f"p{m.page}" + (f" ({lab})" if lab else "") + " " + \
                render_markup(m)

        rows, nxt = fit_items(markups, self._budget(300), to_payload=row,
                              start=offset)
        out: Dict[str, Any] = {"handle": handle, "n_markups": len(markups),
                               "markups": rows}
        if nxt is not None:
            out["next_offset"] = nxt
        if not markups:
            out["note"] = "no review markups on these pages"
        elif any(m.points_at is not None for m in markups):
            out["look"] = self._look([
                "a markup's 'points at' / 'box' is where to view to see what "
                "is being commented on"])[0]
        return out

    def _tool_annotate_document(self, handle: str, output_path: str,
                                markups: Any = None,
                                author: Optional[str] = None,
                                append: bool = True, frames: Any = None,
                                check_images: bool = True,
                                preview: bool = False
                                ) -> Dict[str, Any]:
        from planlens.document.markup_writer import (
            DEFAULT_AUTHOR, _same_file, write_markups,
        )

        entry = self._entry(handle)
        if isinstance(markups, dict):
            markups = [markups]
        if not markups:
            raise ToolError(
                "markups is empty: nothing would be written",
                hint="each markup is {kind, page, comment} plus ONE anchor: "
                     "quote, bbox, point or reply_to")
        out_path = self._resolve_output(output_path)
        if entry.path and _same_file(entry.path, out_path):
            raise ToolError(
                "output_path is the document itself; a marked-up copy is a "
                "NEW file", hint="use a name like '<document>_marked.pdf'")
        preview_path: Optional[str] = None
        preview_images: Optional[List[Dict[str, Any]]] = None
        made_from = getattr(entry, "plotted_path", None)
        if made_from and _same_file(made_from, out_path):
            # the marks go on a copy of the PLOT, a PDF: written here it
            # would replace the drawing the plot was made from
            raise ToolError(
                "output_path is the DXF this plot was made from; a marked-up "
                "copy is a NEW file, a PDF",
                hint="use a name like '<drawing>_marked.pdf'")
        try:
            with entry.lock:
                # The bytes come off the OPEN document rather than from
                # resolving its source again: one document can be reached by
                # several names, and the one it was first opened under may not
                # even resolve for this caller. They are the bytes it was
                # opened from where it was opened from bytes, not another
                # copy (PL-38); and when the marks go onto an existing copy
                # (append) the document is not read at all, so its file
                # stands in for it.
                adding = bool(append) and os.path.isfile(out_path)
                target = out_path
                if preview:
                    # drawn on a throwaway copy, pictured, then deleted
                    # (BACKLOG PL-51)
                    import shutil
                    import uuid
                    preview_path = target = (
                        f"{os.path.splitext(out_path)[0]}_preview_"
                        f"{uuid.uuid4().hex[:6]}.pdf")
                    if adding:
                        shutil.copyfile(out_path, target)
                report = write_markups(
                    entry.path if adding and entry.path
                    else entry.doc.pdf_bytes(), target, markups,
                    author=author or self.author or DEFAULT_AUTHOR,
                    append=bool(append), frames=frames,
                    check_images=bool(check_images) and not preview)
                if preview:
                    from planlens.document.plan_marks import render_checks
                    preview_images = render_checks(
                        target, sorted({r.page for r in report.written}))
        except ValueError as exc:
            raise ToolError(str(exc),
                            hint="fix that markup and call again; the ones "
                                 "before it were not written either")
        finally:
            if preview_path and os.path.exists(preview_path):
                try:
                    os.remove(preview_path)
                except OSError:
                    pass
        out: Dict[str, Any] = {
            "handle": handle,
            "output_path": report.output,
            "author": report.author,
            "appended_to_existing": report.appended,
            "n_written": report.n_written,
            "n_skipped": report.n_skipped,
            "note": ("a NEW file: the document you opened is unchanged. Each "
                     "written row gives the box the reader will see (a "
                     "highlight's and a callout's are wider than what was "
                     "asked for — the leader and the appearance margin are "
                     "inside them). READ the skipped rows: those comments are "
                     "NOT on the page. open_document on output_path to check "
                     "the result"),
        }
        ceiling = self._budget(0)
        rows, nxt = fit_items([w.to_dict() for w in report.written],
                              max((ceiling - json_len(out)) // 2, 400))
        out["written"] = rows
        if nxt is not None:
            out["written_truncated_after"] = nxt
        if report.adjusted:
            out["adjusted"] = report.adjusted[:20]
        if report.frames:
            out["frames"] = report.frames
            if any(f.get("status") != "fitted" for f in report.frames):
                out["frames_note"] = (
                    "a refused frame placed nothing: its marks are in the "
                    "skipped rows. Its reason says which control point to "
                    "check; zoom on it, read its place again, and call again")
        if report.check_images:
            out["check_images"] = report.check_images
            out["check_images_note"] = (
                "a picture of each page the plan markups went on: LOOK at "
                "it (labels on each other, a symbol in the wrong place, the "
                "legend over the drawing) and fix what is wrong before you "
                "report the copy")
        if preview:
            out.pop("output_path", None)
            out.pop("appended_to_existing", None)
            out["preview"] = True
            out["note"] = (
                "a PREVIEW: nothing was written. check_images shows how the "
                "marks would land: LOOK at each picture, adjust what is "
                "wrong, then call again without preview to write the copy")
            if preview_images:
                out["check_images"] = preview_images
                out["check_images_note"] = (
                    "a picture of each page as it would be marked: nothing "
                    "is written yet")
        if report.duplicates:
            out["duplicates"] = report.duplicates[:20]
            out["duplicates_note"] = (
                "each of these marks repeats an earlier one of the same kind "
                "saying the same thing over the same place: one thing marked "
                "twice. If you meant these marks for that many different "
                "things, a repeat usually means one of them is still "
                "UNMARKED (two marks placed from the same find): check the "
                "things you set out to mark, find the one with no mark and "
                "mark it in place of the repeat. Unless they really are two "
                "things, write the copy again with append=false without the "
                "repeats, and count each thing once")
        if report.skipped:
            rows, nxt = fit_items(report.skipped,
                                  max(ceiling - json_len(out) - 40, 300))
            out["skipped"] = rows
            if nxt is not None:
                out["skipped_truncated_after"] = nxt
        return out

    def _tool_document_structure(self, handle: str,
                                 offset: int = 0) -> Dict[str, Any]:
        entry = self._entry(handle)
        with entry.lock:
            segs = entry.doc.segments()
        if offset < 0 or (segs and offset >= len(segs)):
            raise ToolError(f"offset {offset} is outside 0-{len(segs) - 1}")
        rows, nxt = fit_items(segs, self._budget(400), start=offset)
        out: Dict[str, Any] = {
            "handle": handle, "n_segments": len(segs), "segments": rows,
            "note": ("segments are runs of pages sharing a running header/"
                     "footer and printed numbering, split at dividers, page-"
                     "size changes, drawing sheets and where printed numbering "
                     "restarts; printed_pages are the numbers printed ON the "
                     "pages (cite those to the reader) and 'pages' are the "
                     "0-based PDF pages these tools take")}
        if nxt is not None:
            out["next_offset"] = nxt
        return out

    #: How a sheet's number was found: the start of the index row's
    #: ``how``, the short words a tool row carries (``from``), and what they
    #: mean. A number read from the title-block slot carries none.
    SHEET_FROM = (
        ("PDF page label", "page label",
         "the PDF's page label, the title block not read"),
        ("label", "label", "beside a SHEET NO. label"),
        ("largest lettering", "large lettering",
         "the largest number in the title block's corner"),
        ("slot of a second", "second title block",
         "where a second title-block layout in the set prints its number"))

    def _tool_sheet_index(self, handle: str,
                          offset: int = 0) -> Dict[str, Any]:
        from planlens.document.crossrefs import _compact
        from planlens.document.sheets import normalize_number
        entry = self._entry(handle)
        with entry.lock:
            index = entry.doc.sheet_index()
            refs = entry.doc.cross_references()
        rows = index.indexed
        if offset < 0 or (rows and offset >= len(rows)):
            raise ToolError(f"offset {offset} is outside 0-{len(rows) - 1}")
        doubled = index.duplicates()

        def read_from(r) -> Optional[str]:
            how = r.how or ""
            for start, words, _meaning in self.SHEET_FROM:
                if how.startswith(start):
                    return words
            return None

        def row(r):
            shown = {"page": r.page, "sheet": r.number}
            if r.title:
                shown["title"] = r.title
            if r.revision:
                shown["rev"] = r.revision
            if r.scale:
                shown["scale"] = r.scale
                shown["scale_from"] = r.scale_how
            views = refs.views.get(r.number)
            if views:
                shown["views"] = _compact(views)
            words = read_from(r)
            if words:
                shown["from"] = words
            if normalize_number(r.number) in doubled:
                shown["duplicate"] = True
            return shown

        out: Dict[str, Any] = {
            "handle": handle, "n_pages": index.n_pages,
            "n_sheets": len(index.rows), "n_indexed": len(rows)}
        budget = self._budget(300)
        # what was not indexed and the notes count against the room, each
        # kept to a share of it so the rows always have some
        share = max(120, budget // 4)
        missing = index.not_indexed
        if missing:
            by_reason: Dict[str, List[int]] = {}
            for r in missing:
                by_reason.setdefault(r.reason or "not indexed",
                                     []).append(r.page)
            groups = []
            for reason, pages in by_reason.items():
                group: Dict[str, Any] = {"pages": compact_ranges(pages),
                                         "reason": reason}
                if len(group["pages"]) > 120:
                    # scattered pages: the first ranges, and how many more
                    shown_pages = pages[:]
                    while len(compact_ranges(shown_pages)) > 120:
                        shown_pages = shown_pages[:max(1, len(shown_pages)
                                                       * 3 // 4)]
                    group["pages"] = compact_ranges(shown_pages)
                    group["more_sheets"] = len(pages) - len(shown_pages)
                groups.append(group)
            kept, cut = fit_items(groups, share)
            out["not_indexed"] = kept
            if cut is not None:
                out["not_indexed_left_out"] = {
                    "reasons": len(groups) - cut,
                    "sheets": sum(len(by_reason[g["reason"]])
                                  for g in groups[cut:])}
            out["look"] = self._look([
                "a sheet under not_indexed has no number here: read its "
                "title block by viewing it"])[0]
        if index.notes:
            kept, cut = fit_items(index.notes, share)
            out["notes"] = kept
            if cut is not None:
                out["notes_left_out"] = len(index.notes) - cut
        note = (
            "page is the 0-based PDF page these tools take; sheet, title "
            "and rev are as the sheet's own title block prints them; views "
            "are the view marks recognised on the sheet")
        used = {read_from(r) for r in rows} - {None}
        marks = []
        if used:
            marks.append(
                "from: the number was not read from the place every title "
                "block of the set prints it, and is trusted less (" + "; ".join(
                    f"{words}: {meaning}" for _start, words, meaning
                    in self.SHEET_FROM if words in used) + ")")
        if any(r.scale for r in rows):
            marks.append(
                "scale: the scale the sheet's own title block prints, as "
                "printed, never a view's (scale_from: where in the title "
                "block it was read)")
        if doubled:
            marks.append("duplicate: the number is read on another page too")
        out["note"] = "; ".join([note] + marks)

        def with_rows() -> Dict[str, Any]:
            shown, nxt = fit_items(rows, budget - json_len(out),
                                   to_payload=row, start=offset)
            whole = dict(out, sheets=shown)
            if nxt is not None:
                whole["next_offset"] = nxt
            return whole

        # under a small limit what the rows are read with gives way, never
        # the rows: the notes, then what was not indexed, each to a count,
        # then the long note
        whole = with_rows()
        for step in ("notes", "not_indexed", "note"):
            if json_len(whole) <= budget + 280:
                break
            if step == "notes" and "notes" in out:
                out["notes_left_out"] = len(index.notes)
                del out["notes"]
            elif step == "not_indexed" and "not_indexed" in out:
                del out["not_indexed"]
                out["not_indexed_left_out"] = {
                    "reasons": len(groups),
                    "sheets": len(missing)}
            elif step == "note":
                out["note"] = note
            whole = with_rows()
        return whole

    def _tool_check_cross_references(self, handle: str, pages: Any = None,
                                     status: Optional[str] = None,
                                     offset: int = 0) -> Dict[str, Any]:
        from planlens.document.crossrefs import (
            NOT_IN_DOCUMENT, RESOLVED, STATUSES)
        entry = self._entry(handle)
        with entry.lock:
            index = entry.doc.sheet_index()
            refs = entry.doc.cross_references()
            n_pages = entry.doc.n_pages
        wanted = (None if pages in (None, "", [], ())
                  else set(parse_pages(pages, n_pages)))
        status = (status or "").strip().lower() or None
        order = {s: i for i, s in enumerate(STATUSES)}
        if status is not None and status not in order:
            raise ToolError(
                f"status must be one of {list(STATUSES)}, not {status!r}")
        on_pages = [c for c in refs.callouts
                    if wanted is None or c.page in wanted]
        rows = sorted((c for c in on_pages
                       if status is None or c.status == status),
                      key=lambda c: (order[c.status], c.page, c.bbox[1],
                                     c.bbox[0]))
        if offset < 0 or (rows and offset >= len(rows)):
            raise ToolError(f"offset {offset} is outside 0-{len(rows) - 1}")
        counts = {"callouts": len(on_pages)}
        counts.update((s, 0) for s in STATUSES)
        for c in on_pages:
            counts[c.status] += 1
        out: Dict[str, Any] = {"handle": handle, "counts": counts}
        blind = len(index.unread)
        if blind:
            out["n_sheets_without_text"] = blind
        if refs.notes:
            out["notes"] = list(refs.notes)
        out["note"] = (
            "a callout is view/sheet; page is the 0-based PDF page it is "
            "drawn on and bbox its place there (PDF points, top-left "
            "origin); target is the sheet it names, where that is in this "
            "document; why says what was and was not found")
        if any(c.status == NOT_IN_DOCUMENT for c in rows):
            out["note"] += (
                "; not_in_document is a finding only if this file is the "
                "whole set (compare the drawing index on the cover sheet); "
                "in a file that is part of a set it is expected")
        if any(c.status != RESOLVED for c in rows):
            out["look"] = self._look([
                "view a flagged callout at its bbox, and the sheet it names, "
                "before you comment on it"])[0]
        shown, nxt = fit_items(rows, self._budget(300) - json_len(out),
                               to_payload=lambda c: c.to_dict(),
                               start=offset)
        out["callouts"] = shown
        if nxt is not None:
            out["next_offset"] = nxt
        return out

    #: What ``check_schedule_marks`` says of its fields.
    SCHEDULE_MARKS_NOTE = (
        "an item is one fact about this file: side mark is a mark drawn on "
        "a sheet, side row a schedule's row; sheet, page (0-based PDF "
        "page) and pdf_page (1-based, as a viewer shows) are where the "
        "mark is drawn or the row is printed, bbox its place there (PDF "
        "points, top-left origin); schedule names the schedule by its "
        "title and sheets; why says what was and was not found; "
        "rows_found counts the rows whose mark is drawn on some sheet")

    @staticmethod
    def _unread_groups(unread) -> List[Dict[str, Any]]:
        """The sheets with no usable text, grouped by reason, with their
        pages and, where a page label gave one, their numbers."""
        by_reason: Dict[str, list] = {}
        for r in unread:
            by_reason.setdefault(r.reason or "no usable text layer",
                                 []).append(r)
        groups = []
        for reason, rows in by_reason.items():
            group: Dict[str, Any] = {
                "pages": compact_ranges(r.page for r in rows),
                "reason": reason}
            numbers = [r.number for r in rows if r.number]
            if numbers:
                group["sheets"] = numbers[:12]
                if len(numbers) > 12:
                    group["more_sheets"] = len(numbers) - 12
            groups.append(group)
        return groups

    def _tool_check_schedule_marks(self, handle: str, pages: Any = None,
                                   status: Optional[str] = None,
                                   offset: int = 0) -> Dict[str, Any]:
        from planlens.document.schedules import STATUSES
        entry = self._entry(handle)
        with entry.lock:
            result = entry.doc.schedule_marks()
            n_pages = entry.doc.n_pages
        wanted = (None if pages in (None, "", [], ())
                  else set(parse_pages(pages, n_pages)))
        status = (status or "").strip().lower() or None
        if status is not None and status not in STATUSES:
            raise ToolError(
                f"status must be one of {list(STATUSES)}, not {status!r}")
        on_pages = [i for i in result.items
                    if wanted is None or i.page in wanted]
        rows = [i for i in on_pages if status is None or i.status == status]
        if offset < 0 or (rows and offset >= len(rows)):
            raise ToolError(f"offset {offset} is outside 0-{len(rows) - 1}")
        whole = result.counts()
        counts = {k: whole[k] for k in ("schedules", "rows", "rows_found")}
        counts.update((s, 0) for s in STATUSES)
        for item in on_pages:
            counts[item.status] += 1
        out: Dict[str, Any] = {"handle": handle, "counts": counts}
        budget = self._budget(300)
        # the schedules, the unread sheets and the notes each get a share of
        # the room, so the items always have some
        share = max(160, budget // 5)
        schedules = [s.to_dict() for s in result.schedules]
        groups = self._unread_groups(result.unread)
        for key, values in (("schedules", schedules),
                            ("unread_sheets", groups),
                            ("notes", list(result.notes))):
            if not values:
                continue
            kept, cut = fit_items(values, share)
            out[key] = kept
            if cut is not None:
                out[key + "_left_out"] = len(values) - cut
        out["note"] = self.SCHEDULE_MARKS_NOTE
        if rows:
            out["look"] = self._look([
                "view an item at its bbox, and the schedule's row, before "
                "you comment on it"])[0]
        names = result.names()

        def with_items() -> Dict[str, Any]:
            shown, nxt = fit_items(rows, budget - json_len(out),
                                   to_payload=lambda i: i.to_dict(names),
                                   start=offset)
            done = dict(out, items=shown)
            if nxt is not None:
                done["next_offset"] = nxt
            return done

        # under a small limit what the items are read with gives way, never
        # the items: the notes, the unread sheets' detail, the schedules'
        done = with_items()
        for key in ("notes", "unread_sheets", "schedules", "note"):
            if json_len(done) <= budget + 280:
                break
            if key == "note":
                out["note"] = "see the tool's description"
            elif key in out:
                out[key + "_left_out"] = len(out.pop(key)) + out.pop(
                    key + "_left_out", 0)
            done = with_items()
        return done

    #: The schedule check's items ``open_document`` shows at most.
    OPEN_SCHEDULE_ITEMS = 12

    def _sheets_at_open(self, entry: "_Entry", room: int) -> Dict[str, Any]:
        """The sheet index and the schedule-marks check for ``open_document``,
        compact, in ``room`` characters: the index's page, number and title
        per sheet; the check's counts, schedules and first items. Empty for
        a document with no drawing sheets."""
        with entry.lock:
            index = entry.doc.sheet_index()
            marks = entry.doc.schedule_marks() if index.rows else None
        if marks is None or room < 300:
            return {}
        out: Dict[str, Any] = {}
        idx: Dict[str, Any] = {"n_sheets": len(index.rows),
                               "n_indexed": len(index.indexed)}
        if index.not_indexed:
            idx["pages_not_indexed"] = compact_ranges(
                r.page for r in index.not_indexed)

        def sheet_row(r) -> Dict[str, Any]:
            # pdf_page here, so the host adding it cannot push the result
            # past its limit
            shown: Dict[str, Any] = {"page": r.page, "pdf_page": r.page + 1,
                                     "sheet": r.number}
            if r.title:
                shown["title"] = r.title
            return shown

        more = ("sheet_index for each sheet's revision, view marks and how "
                "its number was read")
        half = room * 11 // 20
        rows = index.indexed
        shown, _nxt = fit_items(rows, max(0, half - json_len(idx) - 160),
                                to_payload=sheet_row)
        while shown and json_len(dict(idx, sheets=shown, more=more)) > half:
            shown = shown[:-1]
        idx["sheets"] = shown
        if len(shown) < len(rows):
            idx["sheets_left_out"] = len(rows) - len(shown)
        idx["more"] = more
        out["sheet_index"] = idx

        sm: Dict[str, Any] = {"counts": marks.counts()}
        names = marks.names()
        if names:
            kept, cut = fit_items(names, max(120, room // 6))
            sm["schedules"] = kept
            if cut is not None:
                sm["schedules_left_out"] = len(names) - cut
        if marks.unread:
            sm["pages_unread"] = compact_ranges(r.page for r in marks.unread)
        if not names:
            sm["note"] = "; ".join(marks.notes)
        else:
            sm["note"] = (
                "no_row: a mark drawn on a sheet with no row in the schedule "
                "of its form; no_mark: a row whose mark is drawn on no sheet; "
                "may_be_on_unread_sheet: either, where sheets could not be "
                "read; cannot_tell: the text does not settle it (why says "
                "what was seen); view an item before you comment on it")
        sm["more"] = ("check_schedule_marks for every item with its box, "
                      "and filters by status or pages")

        def compact(item) -> Dict[str, Any]:
            shown = item.to_dict(names)
            shown.pop("bbox", None)
            return shown

        items = marks.items[:self.OPEN_SCHEDULE_ITEMS]
        rest = room - json_len(out) - json_len(sm) - 40
        kept, _nxt = fit_items(items, max(0, rest), to_payload=compact)
        while kept and json_len(dict(out, schedule_marks=dict(
                sm, items=kept))) > room:
            kept = kept[:-1]
        if kept:
            sm["items"] = kept
        if len(kept) < len(marks.items):
            sm["items_left_out"] = len(marks.items) - len(kept)
        if json_len(dict(out, schedule_marks=sm)) <= room:
            out["schedule_marks"] = sm
        return out

    def _tool_document_roles(self, handle: str, items_only: bool = False,
                             outline: bool = False, ledger: bool = False,
                             offset: int = 0) -> Dict[str, Any]:
        from planlens.document.roles import (
            SOURCE_AZURE_DI, assign, build_items, facts_from_document,
            ledger_from, outline_from,
        )

        entry = self._entry(handle)
        with entry.lock:
            facts = facts_from_document(entry.doc)
            roles = assign(facts)
            items = build_items(facts, roles)
            outline_dict = None
            ledger_lines = None
            if outline:
                def lines_of(index: int):
                    return [ln.text
                            for ln in entry.doc.page(index, tables=False).lines
                            if (ln.text or "").strip()]

                outline_dict = outline_from(
                    facts, roles, lines_of,
                    captions_on_every_page=self._reading()[
                        "captions_on_every_page"]).to_dict()
            if ledger:
                di = [s.page for s in entry.doc.page_map()
                      if s.evidence.get("text_source") == SOURCE_AZURE_DI]
                ledger_lines = ledger_from(facts, roles, di)
        counts: Dict[str, int] = {}
        for r in roles:
            counts[r.role] = counts.get(r.role, 0) + 1
        item_rows = [i.to_dict() for i in items]
        out: Dict[str, Any] = {
            "handle": handle, "n_pages": len(roles),
            "roles": dict(sorted(counts.items(), key=lambda kv: -kv[1])),
            "note": ("a role per page and the work items those pages make: "
                     "one item per boring / test pit / CPT / DCP log with its "
                     "continuation sheets folded in, one per laboratory sheet "
                     "or multi-page test, one per calculation printout, one "
                     "for the narrative, one per report bound inside this "
                     "one. Read an item's pages together. Pages are 0-based; "
                     "roles read from the pages' own titles, their appendix "
                     "tabs and their shape, with the evidence on each row")}
        out["n_items"] = len(item_rows)

        if outline_dict is not None:
            # The outline is the report's own account of itself and is what a
            # reviewer reads first, so it is fitted before anything else and
            # its entries are paged rather than dropped.
            out["outline"] = {k: v for k, v in outline_dict.items()
                              if k in ("n_entries", "n_entries_placed")}
            room = self._budget(200) - json_len(out)
            for part in ("entries", "dividers", "captions", "headings"):
                rows, nxt = fit_items(outline_dict[part], max(room // 4, 400))
                out["outline"][part] = rows
                if nxt is not None:
                    out["outline"][f"{part}_truncated_after"] = nxt

        if ledger_lines is not None:
            out["ledger_note"] = ("one line per page: page, kind, role, "
                                  "confidence, [the rule that fired], "
                                  "heading, running header, printed page, "
                                  "segment, text characters, whether the "
                                  "text layer is reliable, whether Azure "
                                  "Document Intelligence supplied it, and "
                                  "the work item")
            out["ledger"] = []
            room = self._budget(200) - json_len(out)
            rows, nxt = fit_items(ledger_lines, max(room, 500), start=offset)
            out["ledger"] = rows
            if nxt is not None:
                out["next_offset"] = nxt
                out["hint"] = "call again with offset for the rest of the pages"
            return out

        if items_only:
            out["items"] = []
            budget = self._budget(150) - json_len(out)
            rows, nxt = fit_items(item_rows, max(budget, 500), start=offset)
            out["items"] = rows
            if nxt is not None:
                out["next_offset"] = nxt
            return out
        payload = [r.to_dict() for r in roles]
        out["items"] = []
        out["pages"] = []
        item_budget = self._budget(150) - json_len(out)
        out["items"], item_next = fit_items(item_rows,
                                            max(item_budget // 2, 500))
        if item_next is not None:
            out["hint"] = ("more work items than fit: call again with "
                           "items_only=true and offset to page through them")
        # What is left once the items and the wrapper are counted: the items
        # are the answer a reader acts on, so they are never the part cut.
        budget = self._budget(200) - json_len(out)
        rows, nxt = fit_items(payload, max(budget, 500), start=offset)
        out["pages"] = rows
        if nxt is not None:
            out["next_pages_offset"] = nxt
            out.setdefault("hint", "call again with offset for more pages")
        return out

    def _tool_log_grid(self, handle: str, pages: Any = None,
                       rows: bool = True, offset: int = 0,
                       values: Any = None,
                       row_detail: str = "compact") -> Dict[str, Any]:
        from planlens.document.loggrid import log_grid

        if values is not None and not isinstance(values, (dict, list)):
            raise ToolError("values is {page: [label values, ...]}",
                            hint="one value per label box listed under "
                                 "needs_values, in that order, null for one "
                                 "that cannot be read")
        detail = str(row_detail or "compact").strip().lower()
        if detail not in ("compact", "full"):
            raise ToolError("row_detail is 'compact' or 'full'",
                            hint="compact (the default): each row as [depth, "
                                 "column, text], grouped by page; full: each "
                                 "row with its box, numbers and confidence")
        entry = self._entry(handle)
        with entry.lock:
            grid = log_grid(entry.doc, pages, values=values)
        payload = grid.to_dict(rows=False)
        unit = payload["depth_unit"] or ""
        head: Dict[str, Any] = {
            "handle": handle,
            "pages": payload["pages"],
            "depth_unit": payload["depth_unit"],
            "n_columns": payload["n_columns"],
            "n_layers": len(payload["layers"]),
            "n_samples": len(payload["samples"]),
            "n_rows": payload["n_rows"],
        }
        body: Dict[str, Any] = {
            "note": ("columns and depths read off the page's own ruling "
                     "lines, column headers and depth ruler. Values are as "
                     "printed and not parsed: a blow record stays "
                     "\"5-9-12\". Depths are in depth_unit; a depth read "
                     "off the log's own drawn scale is read from the log, "
                     "as a printed number is. Anything the geometry could "
                     "not settle is in warnings"),
        }
        if payload.get("needs_values"):
            # A scan with no text: the depth labels were found in the pixels
            # and their values are the caller's to read (planlens calls no
            # model). Said first, because until then nothing carries a depth.
            head["needs_values"] = payload["needs_values"]
            head["needs_values_note"] = (
                "the depth labels of these pages were found in the pixels "
                "but have no text: read each label box and call again with "
                "values={page: [value, ...]} (one per box, in the order "
                "listed, null for one that cannot be read; the label as "
                "printed, e.g. \"1.0\", keeps its resolution)")
        if grid.warnings:
            body["warnings"] = payload["warnings"]
            body["look"] = self._look([
                f"page {p} of this log" for p in grid.pages[:3]])
        if payload["fields"]:
            body["fields"] = payload["fields"]
        ceiling = self._budget(300)
        reserve_rows = 900 if rows else 0

        # The per-log record comes first and is never the part cut for rows:
        # every layer and every sample of the whole log, so a long log paged
        # through its rows still shows its lower half here.
        room = ceiling - json_len(head) - json_len(body) - 400 - reserve_rows
        body["layers"], nxt = fit_items(payload["layers"], max(room, 400))
        if nxt is not None:
            body["layers_truncated_after"] = nxt
            body["hint"] = ("more layers than fit: call again with a shorter "
                            "page range and rows=false to read the rest")
        samples = payload["samples"]
        if samples:
            common = {k: samples[0].get(k) for k in ("read", "confidence")}
            if all(s.get(k) == v for s in samples for k, v in common.items()):
                samples = [{k: v for k, v in s.items() if k not in common}
                           for s in samples]
                pms = [s["plus_minus"] for s in payload["samples"]
                       if s.get("plus_minus") is not None]
                body["samples_note"] = (
                    "each sample's top and bottom are the lines the log "
                    "draws across its sample columns, read through the "
                    f"log's own depth scale ({common['read']}"
                    + (f", +/-{max(pms):g} {unit}".rstrip() if pms else "")
                    + f"; confidence {common['confidence']}): read from "
                    "the log, as a printed depth is. id and cells are what "
                    "the sample columns print inside each box")
            room = ceiling - json_len(head) - json_len(body) - reserve_rows
            body["samples"], nxt = fit_items(samples, max(room, 400))
            if nxt is not None:
                body["samples_truncated_after"] = nxt
                body.setdefault("hint", "more samples than fit: call again "
                                        "with a shorter page range")

        # The ruler on every sheet of one log is the same ruler shifted down
        # the hole, so on a long log the evidence is said once and not
        # twelve times.
        rulers = payload["rulers"]
        if len(rulers) > 3:
            rulers = [{k: v for k, v in r.items() if k != "evidence"}
                      for r in rulers]
        room = ceiling - json_len(head) - json_len(body) - reserve_rows
        body["rulers"], nxt = fit_items(rulers, max(min(ceiling // 6, room),
                                                    300))
        if nxt is not None:
            body["rulers_truncated_after"] = nxt

        columns = payload["columns"]
        if detail == "compact":
            columns = [{k: v for k, v in c.items()
                        if k not in ("confidence", "evidence")}
                       for c in columns]
        room = ceiling - json_len(head) - json_len(body) - reserve_rows
        body["columns"], nxt = fit_items(columns, max(room // 2, 400))
        if nxt is not None:
            body["columns_truncated_after"] = nxt

        if not rows:
            head["rows_note"] = (f"rows left out (rows=false): the log has "
                                 f"{payload['n_rows']} placed rows; call "
                                 f"again with rows=true for them")
            return {**head, **body}

        if detail == "compact":
            kept, left = grid.compact_rows()
            spans = {}
            for s in grid.samples:
                for p in s.pages:
                    spans.setdefault(p, []).append((s.top, s.bottom))
            from planlens.document.loggrid import SAMPLE_TEXT_COLUMNS
            text_cols = {c.id for c in grid.columns
                         if set(SAMPLE_TEXT_COLUMNS) & set(c.names)
                         and not {"description", "graphic"} & set(c.names)}
            items: List[List[Any]] = []
            left["in_samples"] = 0
            for c in kept:
                if (c.column_id in text_cols and c.depth is not None
                        and any(a < c.depth < b
                                for a, b in spans.get(c.page, ()))):
                    left["in_samples"] += 1
                    continue
                items.append([c.page, None if c.depth is None
                              else round(c.depth, 2), c.column, c.text])
            said = [f"{n} {what}" for n, what in (
                (left["description_column"],
                 "description-column lines (in layers)"),
                (left["scale_labels"], "scale labels (in rulers)"),
                (left["in_samples"], "sample-column lines inside a "
                                     "sample's box (in samples)")) if n]
            omitted = ("; not listed again: " + ", ".join(said)) if said else ""
        else:
            items = [[c.page, c.to_dict()] for c in grid.rows]
            omitted = ""
        total = len(items)
        # what is left after the record, less room for rows_note and the
        # page groups the rows are set in
        room = ceiling - json_len(head) - json_len(body) - 600
        placed, nxt = fit_items(items, max(room, 500), start=offset)

        def depth_of(item: List[Any]) -> Optional[float]:
            return item[1] if detail == "compact" else item[1].get("depth")

        groups: List[Dict[str, Any]] = []
        if detail == "compact":
            body["cell_fields"] = ["depth", "column", "text"]
            shown = {it[0] for it in placed}
            # With every row returned, every page of the log is listed, even
            # one whose only lines are in its layers.
            for p in (grid.pages if nxt is None and offset == 0 else []):
                if p not in shown:
                    placed.append([p, None, None, None])
            placed.sort(key=lambda it: grid.pages.index(it[0])
                        if it[0] in grid.pages else 0)
            for it in placed:
                if not groups or groups[-1]["page"] != it[0]:
                    groups.append({"page": it[0], "cells": []})
                if it[2] is not None:
                    groups[-1]["cells"].append(it[1:])
            body["rows"] = groups
        else:
            body["rows"] = [it[1] for it in placed]

        real = [it for it in placed if detail != "compact" or it[2] is not None]
        end = offset + len(real)
        if nxt is None and offset == 0:
            head["rows_note"] = ((f"all {total} rows of this log are here"
                                  if total else "no rows beyond the layers, "
                                                "samples and rulers")
                                 + omitted)
        elif nxt is None:
            head["rows_note"] = (f"rows {offset + 1}-{end} of {total} are "
                                 f"here, the last of this log's rows")
        else:
            rest = items[nxt:]
            depths = [d for d in (depth_of(it) for it in rest)
                      if d is not None]
            last = [d for d in (depth_of(it) for it in real) if d is not None]
            where = (f", down to {max(last):g} {unit}".rstrip()
                     if last else "")
            span = (f", {min(depths):g}-{max(depths):g} {unit}".rstrip()
                    if depths else "")
            head["rows_note"] = (
                f"rows {offset + 1}-{end} of {total} are here{where}. NOT "
                f"here: {len(rest)} more rows{span} on pages "
                f"{compact_ranges(it[0] for it in rest)} - call log_grid "
                f"again with the same pages and offset={nxt} for them (the "
                f"samples and layers above are the whole log)" + omitted)
            head["next_offset"] = nxt
        return {**head, **body}

    def _tool_render_page_thumbnails(self, handle: str, pages: Any = None,
                                     columns: int = 6) -> Dict[str, Any]:
        entry = self._entry(handle)
        with entry.lock:
            sheets = entry.doc.render_thumbnails(pages, columns=columns)
        out_sheets = []
        for n, (png, info) in enumerate(sheets):
            pages_txt = compact_ranges(info["pages"])
            first, last = info["pages"][0], info["pages"][-1]
            if self._output_dir is None:
                self._output_dir = tempfile.mkdtemp(prefix="planlens_")
            os.makedirs(self._output_dir, exist_ok=True)
            path = os.path.join(self._output_dir,
                                f"{handle}_thumbs_{first}-{last}.png")
            with open(path, "wb") as fh:
                fh.write(png)
            out_sheets.append({"image_path": path, "pages": pages_txt,
                               "n_pages": len(info["pages"]),
                               "width_px": info["width_px"],
                               "height_px": info["height_px"]})
        return {"handle": handle, "sheets": out_sheets,
                "legend": sheets[0][1]["legend"] if sheets else "",
                "note": f"reading order is left to right, top to bottom; "
                        f"{self.image_view_hint}"}

    def _tool_render_page(self, handle: str, page: int,
                          dpi: Optional[float] = None) -> Dict[str, Any]:
        entry = self._entry(handle)
        with entry.lock:
            data, info = entry.doc.render(page, dpi=dpi,
                                          budget=self.image_budget,
                                          fmt=self.image_format)
        path = self._write_image(data, handle, info)
        info.update({"handle": handle, "image_path": path,
                     "note": f"{self.image_view_hint}; the image is the "
                             f"displayed page, so boxes from read_document / "
                             f"markups map onto it directly; "
                             f"{self._image_note(info)}"})
        return info

    def _box_from_image(self, image: str, image_box: Any,
                        box_units: Optional[str]) -> Tuple[Dict[str, Any], List[float]]:
        """The render ``image`` names, and ``image_box`` on its page in points."""
        from planlens.document.budget import BOX_UNITS, image_box_to_page
        rec = self._renders.get(str(image))
        if rec is None:
            want = os.path.normcase(os.path.realpath(str(image)))
            rec = next((r for p, r in self._renders.items()
                        if os.path.normcase(os.path.realpath(p)) == want), None)
        if rec is None:
            raise ToolError(f"'{image}' is not an image this session rendered",
                            hint="pass the image_path of a render_page or "
                                 "render_region result, or a bbox in points")
        units = box_units or (self.image_budget.box_units
                              if self.image_budget else "px")
        if units not in BOX_UNITS:
            raise ToolError(f"box_units must be one of {list(BOX_UNITS)}")
        try:
            box = [float(v) for v in image_box]
            if len(box) != 4:
                raise ValueError
        except (TypeError, ValueError):
            raise ToolError("image_box must be [x0, y0, x1, y1] on the image "
                            "(top-left origin)")
        page_box = image_box_to_page(box, rec["clip"], rec["width_px"],
                                     rec["height_px"], units)
        return rec, [round(v, 2) for v in page_box]

    def _tool_find_like(self, handle: Optional[str] = None,
                        page: Optional[int] = None, bbox: Any = None,
                        image: Optional[str] = None, image_box: Any = None,
                        box_units: Optional[str] = None, pages: Any = None,
                        threshold: Optional[float] = None,
                        include_legend: bool = False) -> Dict[str, Any]:
        from planlens.document.findlike import DEFAULT_THRESHOLD
        if image is not None or image_box is not None:
            if image is None or image_box is None:
                raise ToolError("image and image_box go together")
            rec, box = self._box_from_image(image, image_box, box_units)
            handle, page = rec["handle"], rec["page"]
        else:
            if handle is None or page is None or bbox is None:
                raise ToolError("find_like needs handle, page and bbox (the "
                                "box round ONE copy of the mark) — or image + "
                                "image_box")
            try:
                box = [float(v) for v in bbox]
                if len(box) != 4:
                    raise ValueError
            except (TypeError, ValueError):
                raise ToolError("bbox must be [x0, y0, x1, y1] in PDF points")
        entry = self._entry(handle)
        with entry.lock:
            try:
                res = entry.doc.find_like(
                    page, box, pages,
                    threshold=threshold or DEFAULT_THRESHOLD)
            except ValueError as exc:
                raise ToolError(str(exc), hint="box just the mark's lettering, "
                                "tight, with no leader or table rule inside")
            hits = res["hits"]
            shown = [h for h in hits
                     if include_legend or h.context != "legend"]
            sheets = entry.doc.like_sheets(shown) if shown else []
        out_sheets = []
        for n, (png, ids) in enumerate(sheets):
            if self._output_dir is None:
                self._output_dir = tempfile.mkdtemp(prefix="planlens_")
            os.makedirs(self._output_dir, exist_ok=True)
            path = os.path.join(self._output_dir,
                                f"{handle}_like_p{res['example']['page']}_{n + 1}.png")
            with open(path, "wb") as fh:
                fh.write(png)
            out_sheets.append({"image_path": path,
                               "ids": compact_ranges(ids)})
        items = []
        for i, h in enumerate(shown, start=1):
            d = h.to_dict()
            d.pop("evidence", None)
            d["id"] = i
            items.append(d)
        legend = [h for h in hits if h.context == "legend"]
        placed, nxt = fit_items(items, self._budget(1400))
        out = {"handle": handle, "example": res["example"],
               "pages_searched": compact_ranges(res["pages"]),
               "counts": res["counts"], "candidates": placed,
               "sheets": out_sheets,
               "legend_hits": {"n": len(legend),
                               "pages": compact_ranges(
                                   sorted({h.page for h in legend}))},
               "note": ("CANDIDATES, not answers: image matching finds every "
                        "copy of the example but cannot tell look-alikes "
                        "apart (GCE vs GCG vs QCE). Read the numbered "
                        "contact sheets — " + self.image_view_hint + " — "
                        "and keep only the ids that read EXACTLY as the "
                        "example. context: callout = a leader is drawn from "
                        "it (points_to = where it points); unanchored = on "
                        "the plan, no leader found; legend = a ruled "
                        "legend/schedule row or the same place on most "
                        "sheets (left out unless include_legend).")}
        if nxt is not None:
            out["candidates_truncated_after"] = nxt
        if res["warnings"]:
            out["warnings"] = res["warnings"]
        return out

    def _tool_plan_symbols(self, handle: str, page: int,
                           label_pattern: Optional[str] = None,
                           shapes: Any = None,
                           min_size: Optional[float] = None,
                           max_size: Optional[float] = None,
                           max_label_gap: Optional[float] = None,
                           bbox: Any = None) -> Dict[str, Any]:
        from planlens.document.planlocation import find_plan_symbols
        entry = self._entry(handle)
        page = int(page)
        with entry.lock:
            if not 0 <= page < entry.doc.n_pages:
                raise ToolError(f"page {page} is out of range",
                                hint=f"pages run 0-{entry.doc.n_pages - 1}")
            try:
                found = find_plan_symbols(
                    entry.doc, page, label_pattern=label_pattern,
                    shapes=([shapes] if isinstance(shapes, str) else shapes),
                    min_size=min_size, max_size=max_size,
                    max_label_gap=max_label_gap,
                    region=(_floats(bbox, 4) if bbox is not None else None))
            except re.error as exc:
                raise ToolError(f"label_pattern is not a valid regular "
                                f"expression: {exc}")
        out = found.to_dict()
        # Keep the result inside the limit: symbols are compact, but a plan
        # sheet can carry hundreds of them.
        if len(out.get("unmatched_labels", [])) > 50:
            out["unmatched_labels"] = out["unmatched_labels"][:50]
        out = _cut_styles(out)
        out = _compact_choices(dict(out, symbols=[]), self._budget(400)) | {
            "symbols": out["symbols"]}
        rest = dict(out, symbols=[], truncated="x" * 80)
        room = self._budget(reserve=len(json.dumps(
            rest, ensure_ascii=False, separators=(",", ":"))) + 50)
        rows, used = [], 0
        for row in out["symbols"]:
            size = len(json.dumps(row, separators=(",", ":"))) + 1
            if used + size > room:
                break
            rows.append(row)
            used += size
        if len(rows) < len(out["symbols"]):
            out["truncated"] = (f"{len(out['symbols']) - len(rows)} more "
                                "symbols: narrow with bbox or shapes")
            out["symbols"] = rows
        return out

    def _tool_plan_grid(self, controls: Any = None,
                        north: Any = None, scale: Optional[float] = None,
                        origin: Any = None, points: Any = None,
                        on_mirror: Optional[str] = None,
                        units: Optional[str] = None,
                        handle: Optional[str] = None,
                        page: Optional[int] = None) -> Dict[str, Any]:
        from planlens.document.planlocation import (
            PlanGridError, check_plan_points, find_plan_symbols,
            fit_plan_grid, grid_from_north)
        try:
            if controls:
                grid = fit_plan_grid(controls, on_mirror=on_mirror,
                                     scale=scale, units=units)
            elif north is not None and scale is not None and origin:
                n = _floats(north, 4)
                if isinstance(origin, dict):
                    o_page = _floats(origin.get("page"), 2)
                    o_local = _floats(origin.get("local", [0, 0]), 2)
                else:
                    o_page, o_local = _floats(origin, 2), (0.0, 0.0)
                grid = grid_from_north((n[0], n[1]), (n[2], n[3]),
                                       float(scale), o_page, o_local,
                                       units=units)
            else:
                raise ToolError(
                    "give controls (two or more), or north + scale + origin",
                    hint="controls: [{name, page: [x, y], local: [E, N]}]; "
                         "north: [x_tail, y_tail, x_head, y_head] in page "
                         "points")
        except PlanGridError as exc:
            out: Dict[str, Any] = {"error": str(exc)}
            if exc.details:
                d = exc.details
                out["right_handed_rms"] = round(d["right_handed_rms"], 4)
                out["mirror_rms"] = round(d["mirror_rms"], 4)
                out["right_handed_residuals"] = {
                    k: round(v, 4)
                    for k, v in d["right_handed_residuals"].items()}
            return out
        out = grid.to_dict()
        if points:
            rows = []
            for i, p in enumerate(points):
                if not isinstance(p, dict) or p.get("page") is None:
                    raise ToolError("each point is {name, page: [x, y]}")
                x, y = _floats(p["page"], 2)
                e, nn = grid.to_local(x, y)
                rows.append({"name": p.get("name", f"p{i}"),
                             "page": [round(x, 2), round(y, 2)],
                             "easting": round(e, 3), "northing": round(nn, 3)})
            out["points"] = rows
            if handle is not None and page is not None:
                entry = self._entry(handle)
                page = int(page)
                with entry.lock:
                    if not 0 <= page < entry.doc.n_pages:
                        raise ToolError(
                            f"page {page} is out of range",
                            hint=f"pages run 0-{entry.doc.n_pages - 1}")
                    found = find_plan_symbols(entry.doc, page)
                flags = check_plan_points(points, found)
                if flags:
                    out["point_flags"] = flags
        out = _compact_choices(out, self._budget(100))
        # A plan can carry a hundred explorations: keep whole rows, flags
        # first, and say how many more to convert in a second call.
        base = dict(out, point_flags=[], points=[], truncated="x" * 90)
        room = self._budget(reserve=len(json.dumps(
            base, ensure_ascii=False, separators=(",", ":"))) + 50)
        cut = {}
        for key in ("point_flags", "points"):
            rows = out.get(key) or []
            kept = []
            for row in rows:
                size = len(json.dumps(row, ensure_ascii=False,
                                      separators=(",", ":"))) + 1
                if size > room:
                    break
                kept.append(row)
                room -= size
            if len(kept) < len(rows):
                cut[key] = len(rows) - len(kept)
                out[key] = kept
        if cut:
            out["truncated"] = "; ".join(
                f"{n} more {k.replace('_', ' ')}" for k, n in cut.items()
            ) + ": convert the rest in another call"
        return out

    #: Pages a toolkit keeps read for their drawn geometry.
    DRAWN_PAGES_KEPT = 4

    def _drawn_ir(self, entry: "_Entry", page: int):
        """``entry``'s page ``page`` read for its drawn geometry, kept for
        the next question about it (:attr:`_drawn`)."""
        from planlens.document.drawing_geometry import page_ir
        key = (entry.handle, page)
        with self._guard:
            hit = self._drawn.get(key)
            if hit is not None and hit[0] is entry.doc:
                self._drawn.move_to_end(key)
                return hit[1]
        ir = page_ir(entry.doc, page)
        with self._guard:
            self._drawn[key] = (entry.doc, ir)
            self._drawn.move_to_end(key)
            while len(self._drawn) > self.DRAWN_PAGES_KEPT:
                self._drawn.popitem(last=False)
        return ir

    def _tool_drawing_geometry(self, handle: str, page: int,
                               find: Any = None,
                               bbox: Any = None) -> Dict[str, Any]:
        from planlens.document.drawing_geometry import (
            KINDS, NoDrawnGeometry, drawing_geometry, kinds_asked)
        entry = self._entry(handle)
        page = int(page)
        kinds = kinds_asked(find)
        region = _floats(bbox, 4) if bbox is not None else None
        with entry.lock:
            if not 0 <= page < entry.doc.n_pages:
                raise ToolError(f"page {page} is out of range",
                                hint=f"pages run 0-{entry.doc.n_pages - 1}")
            try:
                out = drawing_geometry(entry.doc, page, kinds, region,
                                       ir=self._drawn_ir(entry, page))
            except NoDrawnGeometry as exc:
                raise ToolError(str(exc), hint=exc.hint)
        out = {"handle": handle, **out}
        budget = self._budget(400)
        if json_len(out) <= budget:
            return out
        # Too long (a dense sheet): each list keeps its likeliest items
        # (they come most confident first), in an equal share of the room.
        listed = [k for k in KINDS if out.get(k)]
        room = max(150, (budget - json_len(
            {**out, **{k: [] for k in listed}})) // max(1, len(listed)))
        for kind in listed:
            items, nxt = fit_items(out[kind], room)
            if nxt is not None:
                out[kind] = items
                out[f"{kind}_truncated"] = (
                    f"{out['counts'][kind] - len(items)} more: narrow with "
                    "bbox or find")
        return out

    def _tool_measure(self, handle: str, page: int, bbox: Any = None,
                      image: Optional[str] = None, image_box: Any = None,
                      box_units: Optional[str] = None,
                      kind: str = "line", at: Any = None, to: Any = None,
                      scale: Optional[str] = None, values: Any = None,
                      pad: Optional[float] = None,
                      side: str = "top") -> Dict[str, Any]:
        from planlens.document.measuring import KINDS, measure
        if kind not in KINDS:
            raise ToolError(f"kind must be one of {list(KINDS)}")
        where = None
        to_box = None
        if image is not None or image_box is not None:
            if image is None or image_box is None:
                raise ToolError("image and image_box go together",
                                hint="image = the image_path of an earlier "
                                     "render; image_box = the box on it")
            rec, where = self._box_from_image(image, image_box, box_units)
            if rec["handle"] != handle or rec["page"] != int(page):
                raise ToolError("that image shows another page or document",
                                hint=f"it shows handle {rec['handle']!r} "
                                     f"page {rec['page']}")
            if to is not None:
                _rec, to_box = self._box_from_image(image, to, box_units)
            if pad is None:
                # A box read off an image is as good as the image is fine:
                # about 0.8 % of the view's longer side (measured: 1-6 pt
                # off a whole sheet, about 1 pt in a zoom), at least 2 pt.
                clip = rec["clip"]
                side_pt = max(clip[2] - clip[0], clip[3] - clip[1])
                pad = max(2.0, 0.008 * side_pt)
        elif bbox is not None:
            try:
                where = [float(v) for v in bbox]
                if len(where) != 4:
                    raise ValueError
            except (TypeError, ValueError):
                raise ToolError("bbox must be [x0, y0, x1, y1] in PDF points")
            if to is not None:
                try:
                    to_box = [float(v) for v in to]
                    if len(to_box) != 4:
                        raise ValueError
                except (TypeError, ValueError):
                    raise ToolError("to must be [x0, y0, x1, y1]")
        if kind == "distance" and where is not None and to_box is None:
            raise ToolError("distance needs to= (the second box)")
        if kind == "curve" and where is not None and not isinstance(at, dict):
            raise ToolError("curve needs at={axis: value}",
                            hint="e.g. at={'x': 0.3}: read the curve where "
                                 "the x axis reads 0.3")
        entry = self._entry(handle)
        with entry.lock:
            try:
                res = measure(entry.doc, int(page), where=where, kind=kind,
                              at=at, to=to_box, scale=scale, values=values,
                              pad=pad, side=side)
            except ValueError as exc:
                raise ToolError(str(exc))
        res["handle"] = handle
        budget = self._budget(400)
        if json_len(res) <= budget:
            return res
        # Too long: first the scale summaries go down to what identifies
        # them (the listing call gives the rest), then the echoes of the call.
        def brief(sc):
            if not isinstance(sc, dict):
                return sc
            return {k: sc[k] for k in ("id", "quantity", "unit", "confidence")
                    if k in sc}
        if isinstance(res.get("scale"), dict):
            res["scale"] = brief(res["scale"])
        if isinstance(res.get("scales"), list):
            res["scales"] = [brief(x) for x in res["scales"]]
        for key in ("where", "region", "pad_pt"):
            if json_len(res) > budget:
                res.pop(key, None)
        if json_len(res) <= budget:
            return res
        # Long listings (every line in a tall box, every candidate in a wide
        # window) keep each item's value, its +/- and where it is, and are
        # cut to fit, with how many there were.
        def compact(item):
            if not isinstance(item, dict):
                return item
            out = {k: item[k] for k in ("bbox", "at_pt", "moved_pt", "dashed")
                   if k in item}
            v = item.get("value") or item.get("values")
            if isinstance(v, dict):
                out["value"] = {k: x for k, x in v.items()
                                if k not in ("display", "plus_minus_pt",
                                             "warnings", "confidence")}
            return out
        for key in ("lines", "alternatives"):
            if key in res and isinstance(res[key], list):
                res[key] = [compact(x) for x in res[key]]
                room = max(150, budget - json_len({**res, key: []}))
                items, nxt = fit_items(res[key], room)
                res[key] = items
                if nxt is not None:
                    res[f"{key}_truncated_after"] = nxt
        listing = res.get("scales")
        if isinstance(listing, dict) and json_len(res) > budget:
            keep = ("id", "quantity", "unit", "axis", "transform",
                    "per_point", "decade_pt", "residual_pt", "plus_minus_pt",
                    "anchor_rule", "confidence", "needs_values",
                    "labels_to_read")
            for fr in listing.get("frames", []):
                fr.pop("found_by", None)
                fr.pop("warnings", None)
                fr["scales"] = [{k: sc[k] for k in keep if k in sc}
                                for sc in fr.get("scales", [])]
            listing.pop("warnings", None)
        if isinstance(listing, dict) and json_len(res) > budget:
            for fr in listing.get("frames", []):
                for sc in fr.get("scales", []):
                    sc.pop("anchor_rule", None)
                    if "labels_to_read" in sc:
                        sc["labels_to_read"] = len(sc["labels_to_read"])
            if json_len(res) > budget:
                listing.pop("needs_values", None)
                res["hint"] = ("the listing was cut to fit; measure with a "
                               "box, or raise the size limit, for the label "
                               "boxes")
        if isinstance(listing, dict) and json_len(res) > budget:
            frames = listing.get("frames", [])
            room = max(150, budget - json_len({**res, "scales": {}}))
            items, nxt = fit_items(frames, room)
            listing["frames"] = items
            if nxt is not None:
                listing["frames_truncated_after"] = nxt
        if json_len(res) > budget:
            res.pop("warnings", None)
            res["note"] = "cut to fit the size limit; narrow the box"
        return res

    def _tool_render_region(self, handle: Optional[str] = None,
                            page: Optional[int] = None, bbox: Any = None,
                            marks: Any = None, dpi: Optional[float] = None,
                            pad_frac: float = 0.1, image: Optional[str] = None,
                            image_box: Any = None,
                            box_units: Optional[str] = None) -> Dict[str, Any]:
        if image is not None or image_box is not None:
            if bbox is not None:
                raise ToolError("pass bbox OR image + image_box, not both")
            if image is None or image_box is None:
                raise ToolError("image and image_box go together",
                                hint="image = the image_path of an earlier "
                                     "render; image_box = the box on it")
            rec, box = self._box_from_image(image, image_box, box_units)
            for name, given, known in (("handle", handle, rec["handle"]),
                                       ("page", page, rec["page"])):
                if given is not None and given != known:
                    raise ToolError(f"{name} {given!r} is not the {name} of "
                                    f"that image ({known!r})",
                                    hint=f"omit {name}; the image names it")
            handle, page = rec["handle"], rec["page"]
        else:
            if handle is None or page is None:
                raise ToolError("render_region needs handle, page and bbox — "
                                "or image + image_box")
            try:
                box = [float(v) for v in bbox]
                if len(box) != 4:
                    raise ValueError
            except (TypeError, ValueError):
                raise ToolError("bbox must be [x0, y0, x1, y1] in PDF points "
                                "(displayed page, top-left origin)")
        mk = None
        if marks:
            try:
                mk = [(float(m[0]), float(m[1]),
                       str(m[2]) if len(m) > 2 else str(i + 1))
                      for i, m in enumerate(marks)]
            except (TypeError, ValueError, IndexError):
                raise ToolError("marks must be [[x, y, label], ...]")
        entry = self._entry(handle)
        with entry.lock:
            data, info = entry.doc.render(page, bbox=box, dpi=dpi, marks=mk,
                                          pad_frac=pad_frac,
                                          budget=self.image_budget,
                                          fmt=self.image_format)
        path = self._write_image(data, handle, info)
        info.update({"handle": handle, "image_path": path, "bbox": box,
                     "note": f"{self.image_view_hint}; "
                             f"{self._image_note(info)}"})
        if mk:
            info["marks"] = [[x, y, lab] for x, y, lab in mk]
        return info
