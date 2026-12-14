# planlens.document — design notes

## Why this exists

planlens began as a drawing-sheet reader: lines, arrows, leaders, dimensions.
The goal it serves is broader — an LLM harness helping an engineer **review any
architecture / engineering / construction document**. A real design submittal
runs from a transmittal letter through drawing sheets, calculations, boring logs
and program printouts, and carries the review itself as PDF markups. An LLM
cannot review that from a single sheet's geometry, and it cannot reliably read
geometry from pixels. This subpackage turns the whole document into located,
attributed data; `planlens.ir` stays the geometry layer for drawing sheets.

## What it is

```
document/
  frame.py        the one coordinate contract + conversions to the IR frame
  model.py        TextLine / TextBlock / Table / Markup / PageSummary / PageContent
  pdf_text.py     the PDF text layer (default text source)
  annotations.py  review markups + hidden CAD text
  markup_writer.py  the other direction: review comments ONTO a copy
  tables.py       find_tables wrapper
  continued_tables.py  a table that runs on to the next page (host's switch)
  reading_order.py  columns of prose, and an order that runs across them
                  (the page's warning is a host's switch)
  email_file.py   an email (.eml; Outlook .msg through olefile) as its
                  fields, body text and attachments (0.20.0, PL-52)
  scale.py        the measurement calibration the PDF itself stores (/VP, /Measure)
  scales.py       the Scale primitive: a fitted map from a position on the page
                  to a quantity, with its +/-
  scalefinder.py  find_scales: every scale a page carries, from text, paths or
                  pixels
  measuring.py    measure: snap a rough box to the drawn thing, read it through
                  the page's scale
  views.py        the views of a drawing sheet, so a written scale is tied to
                  the view it labels (PL-47 (1))
  raster.py       page pixels as geometry (skew, ruled lines, blobs, markers);
                  numpy + PyMuPDF, no OpenCV
  quantities.py   the numbers the text STATES, with their units
  classify.py     coarse page kinds with evidence
  imagehash.py    a page's picture in 256 bits, for duplicates on scans, and
                  the finer render every nominated repeat must match
  structure.py    headers/footers, printed page numbers, dividers, duplicates,
                  segments (the constituent documents)
  roles.py        what each page IS (eighteen roles), the work items its pages
                  make, the document's printed outline and per-page ledger
  loggrid.py      log_grid: a boring or test-pit log read as a coordinate system
                  (ruler, columns, layers, samples, fields)
  planlocation.py exploration symbols off a vector plan, and a right-handed
                  page-to-local grid
  findlike.py     find_like: every copy of one example mark (OpenCV or numpy
                  matcher), contact sheets of the hits
  budget.py       image budgets: the size of picture a vision model really sees
  advice.py       when text is not enough: "! look:" statements
  document.py     Document: page_map, segments, page, search (exact or
                  fuzzy), quantities, markups, text, render,
                  render_thumbnails
  azure_di.py     Azure Document Intelligence result -> text source (optional)
```

The host layer built over `planlens.tools` (one toolkit per conversation,
markups written onto a copy and checked through the host's look,
`find_like` with every candidate read) is `planlens.review`; its notes are
`planlens/review/DESIGN.md`.

Beside the package, `planlens/opencv.py` test-loads OpenCV in a child process
so a FIPS host hides the OpenCV paths instead of aborting, and
`planlens/pymupdf_settings.py` holds the process-wide lock and the settings
guard every PyMuPDF text and table read goes through.

## The frame contract

Every coordinate is **PDF points in the page's displayed orientation**: origin
top-left, y down, `/Rotate` applied — what a viewer shows, what
`page.get_pixmap()` renders, and what `planlens.ir.render.render_region(frame="page")`
expects. A box from this package can be rendered and shown to a vision model
with no conversion.

PyMuPDF's ordinary `get_text`, `annot.rect` and `annot.vertices` are in the
UNROTATED page space (verified: identical numbers on /Rotate 0/90/270 while
`page.rect` swaps). Annotation geometry is converted with `page.rotation_matrix`
(`frame.to_display_*`). Text is read through a display list instead, which MuPDF
runs in the displayed orientation — verified on /Rotate 0/90/180/270 and an
offset crop box: boxes identical to rotating ordinary output, rendered ink inside
every box. **Never apply the rotation matrix to display-list text**; doing so
double-rotates (a regression caught by the tests on the rotated fixture sheet).

`DrawingIR` uses a different frame (unrotated geometry y-flipped with the
rotated height). `frame.to_ir_point` / `from_ir_point` convert, and are pinned
against `ir_to_page_point` on a rotated page.

## Text

- **Lines** carry text, box, reading direction (degrees CCW as displayed),
  font, size, bold/italic, colour and block. Directions within 0.5 deg of a
  cardinal snap to it (CAD plots write near-horizontal text at 359.9).
- **Annotations are excluded from the text layer.** Ordinary `get_text` reads
  the text drawn by annotation appearances, so a reviewer's FreeText comment
  comes back as drawing text — verified on a real submittal, where deleting a
  callout removed its words from `get_text()`. Markup text reaches the reader
  only as attributed `Markup` objects.
- Characters from fonts with no Unicode map (U+FFFD) are counted, and when
  there are enough of them the page is marked **`text_reliable = False`** —
  see "An unreliable text layer" below.
- Order is content-stream order: reading order for word-processor output,
  drafting order for CAD plots. No reading-order reconstruction by default.
- **A page whose order runs across its columns says so, for a host that
  asks (PL-09).** Some writers draw a page set in columns row by row: left
  line 1, right line 1, left line 2. With `Document(...,
  column_warning=True)` `reading_order.order_runs_across_columns` is run
  on each page read, and such a page carries the warning "reading order
  not reconstructed: the text is set in N columns and the file draws its
  lines across them ..."; the lines are unchanged. Off by default: unset,
  the check is not run and a page is what it was before the check
  existed. It is an option because the check cannot be made certain (see
  the end of this item) and has not been run over real pages or put in
  front of a model; a warning that is sometimes wrong is not put on every
  host's pages. The toolkit and the review host open their documents
  without it unless asked: `ReviewToolkit(column_warning=True)`, or
  `ReviewHost(toolkit_options={"column_warning": True})` in the host
  layer, passes it through, as `continued_tables` and
  `captions_on_every_page` are passed (`planlens/review/DESIGN.md`, "The
  reading options"). Columns are measured on lines of prose only (20
  characters and four words, horizontal; a word has a letter, so a row of
  dot leaders is not prose): a gap at least 0.6 of a line
  height wide that no more than a fifth of them cross, four lines a side,
  the sides beside each other (half the shorter height overlapping), each
  column's lines sharing a left or a right edge (three fifths of them,
  within 3 pt). The order runs across when consecutive prose lines sit in
  different columns ON THE SAME ROW at least four times and for a quarter
  of the column lines; a page drawn column by column changes column only
  at the foot of one, never on a row. And every column must read as
  running text: three fifths of its lines at least three quarters as wide
  as its widest (text wraps when the line is full), and a third of its
  lines that have a small letter opening with one (a wrapped line opens
  mid-sentence; a cell, a label or a list entry opens with a capital or a
  number; a line with no small letter at all, such as one set in
  capitals, is left out of that count). So a table read row by row (short cells, or cells of text with
  no rules), a form, an index with dot leaders, a list set in two columns,
  side headings beside their paragraphs and notes scattered over a drawing
  (no shared edge) carry no warning. Not certain: a table whose cells are
  all about as long as each other and open with small letters still warns.
  `reading_order.column_order(lines)` is the new reading, for a host that
  asks: the same lines (ids unchanged), each column top to bottom, a line
  over the columns a break between the runs above and below it. Nothing
  calls it by default.

## Markups

A `Markup` is what a person placed: kind (FreeText, Polygon, Line, Stamp…),
Bluebeam/Acrobat intent and subject, author, ISO dates, comment text, box,
vertices, colour. Relationships come only from explicit PDF data:

| field | source |
|---|---|
| `points_at` | FreeText callout: the start of `/CL` (PDF spec: the end at the target). Line/PolyLine: the end with a line ending, when exactly one end has one. Verified by rendering real Bluebeam markups: callout starts sit on the commented text, the arrowhead end on its target. Never inferred from proximity. |
| `points_to_markup` | the smallest other markup whose box CONTAINS `points_at`, skipping the markup's own /IRT companions (Bluebeam ties the cloud a responder draws around the original comment to the response by /IRT; the tip lands inside that cloud too) and every markup drawn AFTER it (by creation date, else by its place in the page's annotation list): a callout aims at what was there when it was drawn, never at a box added round its target later. On the real submittal this links contractor replies to reviewer comments. |
| `in_reply_to` / `replies` | the PDF `/IRT` link and its inverse. |
| `uid` | an id that survives a re-read and an edit (PL-06): `p<page>.n<NM>` from the annotation's own `/NM` ("the annotation name, a text string uniquely identifying it among all the annotations on its page" in the PDF reference; Bluebeam, Acrobat and PyMuPDF write it and keep it on save), else `p<page>.h<hash>` of kind, box to the point, creation date, author and comment. Every annotation `write_markups` adds gets its own `/NM` (`planlens-<16 hex>`), because PyMuPDF names a new one with the first free `fitz-A<n>` on the page and a mark written after a deletion took the deleted one's uid. `id` stays positional (`p3.m2`, which moves when an earlier markup is deleted); `reply_to` takes either. |
| `appearance_text` | text the annotation's OWN appearance draws (`annot.get_text`), kept when it differs from the comment field: review-stamp wording, what a snapshot stamp copied. Per-annotation, so overlapping markups cannot swap text (an earlier box-containment version did). Capped at 400 chars. |

## Writing markups (2026-09-21)

A review that only reads is half a review. `markup_writer.write_markups(source,
output, markups)` puts comments back ON the PDF as ordinary annotations — a
sticky `note`, a `highlight` over quoted words, a `box` round a region, a
`callout` with a leader, a `reply` threaded onto an existing comment by `/IRT`
— so the reviewer opens the result in their own viewer and sees them in the
comments list beside a person's. The tool layer exposes it as
`annotate_document`.

**Every markup is anchored, never placed by eye**, and there are exactly four
anchors:

| anchor | what it means |
|---|---|
| `quote` | words on that page. Exact search first, then the same fuzzy fallback `search_document` offers — a comment about a scan or about stroke-plotted lettering still lands on the words. NOT FOUND is REFUSED with a reason, because a comment on the wrong words is worse than one the caller is told did not go on. |
| `bbox` / `point` | the displayed frame, unconverted: a box off `read_document(with_locations=true)`, off a markup, or the region that was rendered. |
| `reply_to` | a `Markup.id` from a prior read; becomes the `/IRT` link `in_reply_to` reads back. |
| `points_at` | a callout only, and an anchor in its own right: the spot the leader lands on IS the thing being commented on, and the box is placed beside it. |

A quote's boxes are narrowed by the line's **own word boxes** — the longest run
of consecutive words the line shares with the quote — because a search hit
names a LINE and a line of a paragraph is the full width of the column, so
highlighting the line to mark three words of it marks the wrong thing. A line
with no word boxes, and a fuzzy hit whose letters differ, keep the whole line.

**What a written markup reports is what the READER will see**, not what was
asked for, because MuPDF sets `/Rect` itself:

- a **Square** is placed 1 pt smaller on each side, which is exactly the
  padding MuPDF adds (measured at /Rotate 0, 90, 180 and 270 and at border
  widths 0, 1 and 2), so the box read back is the box asked for;
- a **Highlight**'s rect keeps its appearance margin — about 1/16 of the line
  height above and below and 0.24 of it left and right — and that is NOT
  compensated for, because the quads are the ink and shrinking them would stop
  the highlight covering the words;
- a **callout**'s rect encloses its leader as well as its text box, which is
  what ISO 32000-1 §12.5.6.6 asks for.

Three things the displayed frame costs, and each was measured rather than
assumed. A text-markup quad is handed to MuPDF in **reading order** (`ul, ur,
ll, lr` as the reader sees them, `frame.from_display_corners`): an
axis-aligned quad on a `/Rotate 90` page describes a line of text running the
wrong way, and MuPDF then inflated the rect by three times the highlight's
width to accommodate it. A **sticky note's** icon is a fixed size MuPDF
chooses, and placing it by its point alone lands it a whole icon away on a
rotated page, so the icon is asked for its size and then given the rect whose
DISPLAYED top-left is the spot named. A **callout** is written with
`rotate=page.rotation`: a FreeText lays its text out in the unrotated box,
which on a rotated sheet is tall and narrow, so the comment came out sideways
and clipped to its first few words — with the rotation set, the rendered
callout is pixel-identical to the same callout on an unrotated page.

**The source is never modified**: it is opened from its bytes, `output` is a
new file, and `output == source` is an error. With `append=True` (the default)
an `output` that already exists becomes the base, so a second pass adds to the
first pass's copy. Writing annotations does not touch the content stream, so
the text layer a highlight sits over stays searchable — which the tests assert
rather than assume.

## Hidden CAD text

AutoCAD plots SHX lettering as strokes (no text layer) and adds an invisible
Square annotation titled `AutoCAD SHX Text` holding the real string. These
become `TextLine`s with `source="cad_hidden_text"` and `rotation=None` (the
annotation records a box, never a direction; the payload says `"unknown"`).
Strings also present in the text layer at an overlapping box are dropped.
Measured: 320 on a real submittal's drawing sheets; 66 on one of the ten
Mecklenburg validation sheets, none on the other nine — so it complements OCR,
it does not replace it.

## Forgiving search (2026-09-16)

An exact search that finds nothing says one of two things, and the tools
cannot tell them apart: the term is not in the document, or the term is there
with a letter wrong. The second is common on exactly the pages a reviewer
cares about — a scan read optically, SHX lettering recovered from strokes, a
callout retyped from a photograph. "Not found" is the one answer a review tool
must never give wrongly, so `Document.search(fuzzy=True)` offers the second
reading.

**What it is.** The SAME candidates the exact search scores — a block's lines
joined, each unblocked line, each hidden CAD string, each markup's comment,
author and subject — compared with `rapidfuzz`'s partial ratio instead of a
regular expression. Every hit carries its `score` (0-100) and its `source`
(text layer, hidden CAD text, OCR, Azure, markup), and hits come back best
score first, then by page. `rapidfuzz` is a core dependency (it was the `text`
extra until 0.4.0), imported at the moment fuzzy matching is asked for rather
than at module import; on an install trimmed by hand the call raises with the
install command in the message, and `fuzzy_search_available()` lets a caller
ask before offering the advice. Exact
mode is untouched: no `score`, no reordering, and it still stops at the first
`max_hits`. Fuzzy mode cannot — ordering by score means there is no such thing
as the first `max_hits` — so it costs a full pass over the requested pages.

**Measured before the default was chosen**, on a real submittal's drawing
sheets (260 pages, 7,261 search candidates): 15 real callout strings off those
sheets, each corrupted three ways — one substituted letter, one dropped
letter, one transposition — and 10 words confirmed absent from the document,
every candidate scored against every query.

| threshold | of 45 corrupted callouts, source line found | unrelated hits per query, median / max | of 10 absent words, any hit |
|---|---|---|---|
| 70 | 45 | 10 / 68 | 0 |
| 75 | 45 | 7 / 44 | 0 |
| **80** | **45** | **5 / 40** | **0** |
| 85 | 45 | 3 / 28 | 0 |
| 88 | 45 | 2 / 28 | 0 |
| 90 | 43 | 1 / 28 | 0 |
| 95 | 21 | 0 / 15 | 0 |

Three findings changed the design.

- **A candidate shorter than the query must be scored whole.** `partial_ratio`
  slides the SHORTER of the two strings over the longer one, whichever that
  is, so a one-character line — a grid bubble, a dimension tick — scores 100
  against any query containing that character. In the first run that alone put
  a median of 120 hits under each of the ten absent words, at EVERY threshold
  up to 95: no threshold could have fixed it, because the mismatch was in the
  part of the query nobody compared. A candidate shorter than the query is now
  scored with the full ratio instead, and the absent words return nothing from
  70 up.
- **The score falls with the query's LENGTH, not its wrongness.** One wrong
  letter in a 20-character callout scores about 95; the same one letter in a
  5-letter word scores 80, and a dropped letter in a 5-letter word scores 75 —
  its ceiling, whatever the threshold. Measured on single words off the same
  sheets: 45/45 recovered at 75, 41/45 at 80, 22/45 at 85. So the default
  serves the phrase and the tool says the rule for the word: `min_score` near
  75 for a query under about 8 letters, which the `search_document` schema and
  its no-hit advice both state.
- **Unrelated hits cost tokens, not the answer.** Whenever the source line
  cleared the threshold it ranked FIRST for 44 of the 45 corrupted callouts
  and in the top five for all 45 (37 of 41 first for single words). That
  asymmetry is what sets the default low rather than high: a threshold too high
  loses the answer outright, while one too low ranks it first and pads the tail.

`DEFAULT_FUZZY_MIN_SCORE` is therefore **80** — every corrupted callout
recovered with 9 points of margin on the worst (88.9), every absent word still
silent with 10 points of margin (nothing scored above 70), and a median of 5
unrelated hits ranked below the answer.

A `min_score` of 0 (outside the 50 to 100 that the toolkit's and the markup's
schemas state; the host's search schema gives only the default) is read as
this default by a markup's quote and by the search of a Word, Excel or DXF
file, as it always was, and each now says so (a markup's `adjustments`, the
search's `min_score_note`; app BACKLOG PL-26). A PDF's own search takes the
score as given and echoes it.

## Quantities (2026-09-16)

A review is a comparison. The report says "borings at approximately 40-foot
centers"; the plan draws borings `planlens.ir` can measure. The calculation
says "171 kN pre-load"; the schedule on the sheet says something else. This
package could already measure the drawing while the narrative stayed an
undifferentiated wall of text, so `Document.quantities()` makes the text's own
numbers addressable — value, unit, kind, the raw wording, any hedge on it, and
the page, line ids and box that locate it.

The rules are `planlens.ir.measure`'s rules. **A bare number is not a
mention**: without a unit there is nothing to compare, and a value that might
be feet or metres is worse than silence. **Nothing is converted**: `6300 mm`
stays 6300 mm, and `7'-6"` becomes 7.5 ft only because the two halves are one
value in one unit. **A range is one mention**, carrying `value_to`, because
"40 to 60 ft" is a single statement and splitting it loses that. The ONE
exception to the first rule is an elevation: "EL. 1684" is a measurement whose
unit the page leaves to its datum, so it is reported with `units=""` and
`units_known=False` rather than given a unit nobody wrote. `kind` adds `slope`
to the obvious list, because "2H:1V" is among the most-compared statements on
a geotechnical sheet and does not belong in `other`.

**A rebar callout is not a quantity (PL-39).** Read case-blind, "10-20M EACH
WAY" was a length of 10 to 20 m. A count, a hyphen and a metric bar size (10M
to 55M, the M a capital against the size) with a rebar word beside it (after
it @, EW, EF, each way, T&B, top, bottom, bars, cont, dowels, vert, horiz,
stirrups, ties, hooks or "x" and a length; before it top, bottom, reinf or
rebar) is now taken out before any reading is kept, so neither the range nor
"20M" alone is reported. Without such a word it stays a range in metres:
on a drawing lettered in capitals "PILE TIP 15-20M BELOW GRADE" is a length
(PL-39 review), as are "10-20 m" and "10-20m". A bare bar size ("15M @ 300")
is still read as 15 m.

### The bake-off: native regex vs quantulum3

Before choosing, both were run over 40 invented geotechnical sentences
covering every claimed form, and 40 real sentences off a submittal's narrative
and calculation pages (2,677 candidates on 236 pages; 20 sampled from prose,
20 from program printout, because the calc package is 245 pages of printout
and an even sample never reaches the narrative). Scored by the rule above: a
united mention whose value is stated is a hit, a united mention of a value
nobody stated is a false positive, and so is a bare number.

| corpus | extractor | TP | FN | FP | precision | recall | crashes |
|---|---|---|---|---|---|---|---|
| A — 40 invented | regex | 37 | 1 | 1 | 0.97 | 0.97 | 0 |
| A — 40 invented | quantulum3 | 23 | 15 | 14 | 0.62 | 0.61 | 9 |
| B — 40 real | regex | 16 | 15 | 0 | 1.00 | 0.52 | 0 |
| B — 40 real | quantulum3 | 11 | 20 | 114 | 0.09 | 0.35 | 2 |

**quantulum3 is not adopted, and the decisive number is not in that table.**
The condition was that it recover mentions the regex misses. Across both
corpora it produced 10 united mentions the regex did not, and **every one of
them was wrong**: 1 volt and 1 volt (the V in `2H:1V` and `1V:3H`), 1 byte
("Task 1B"), 8 atomic mass units ("8 da"), and six range MIDPOINTS — 27.5 ft
for "20 to 35 feet", and five more on real text — which are values that appear
nowhere in the document and would be compared against a drawing as if someone
had written them. It also raises `ImportError` mid-parse on surfaces its
disambiguator cannot resolve without the heavier `[classifier]` extra (9 of
the 40 invented sentences, including a plain `7'-6"`), and it knows none of
the units this domain runs on: psf, pcf, tsf, ksf, cy, sf, kN/m³. It was
installed into the venv for the measurement and uninstalled after.

Two findings from the real corpus changed the native extractor.

- **Scientific notation.** A calculation printout writes `2.540E-07 M`, and
  the first version read that as SEVEN METRES — it found the `07` and the `M`.
  A plausible number seven orders of magnitude wrong, in the right units, is
  precisely the invisible failure `planlens.ir.measure` exists to prevent, so
  the number grammar now carries an exponent.
- **A hedge belongs to the value it touches.** "MAXIMUM" opens the next label
  in `2.540E-07 M MAXIMUM NUMBER OF ITERATIONS 300`, and an earlier window-
  based reading attached it to the tolerance. A qualifier must now be
  adjacent — immediately before the value, or closing the clause after it —
  and a following capitalized word rejects it. A note set entirely in capitals
  loses its trailing hedge that way, which is the intended trade.

**What is not read, measured rather than assumed:** the regex's 15 misses on
the real corpus are all ONE form, `Label (unit): value` — "Axial Capacity Pc
(kip): 437.0" — the unit-first shape of structural-calculation printouts,
concentrated in 3 of the 40 sentences. quantulum3 misses it too (it crashed on
two of those three), so adopting it would not have closed the gap. Reading it
needs the label grammar of those programs and is deliberately left for when
that is measured rather than guessed.

**Since PL-11 (0.15.0) that form is read.** `_RE_LABEL_UNIT` takes a
parenthesis holding exactly one unit from the table, then `:` or `=`, then a
number or a range not followed by `:digit`, `/digit` or `+digit`; the label
is read back from the words before the parenthesis up to a line break (the
document's own, too), a column gap, a previous field's value, a sentence end
or six words, and rides on the mention as `label`. The same characters
written as an equation are the trap: "q_p (tsf) = 0.6 N60" is a formula, and
0.6 is not a pressure. So the value is refused unless its field ends with
it, or goes on with a hedge, the next field's label, a datum or prose
("in", "at", ...); an operator, a second `=`, a comparison, a series or a
symbol after it refuses it. On the reference library's manual text, all 44
matches of the form are formulas: the first version read 37 of them as
values, and this one reads none. A label holding "El."/"Elev."/"Elevation"
gives the elevation kind, by the rule `_RE_ELEVATION` already applies. The
corpus B row above is the measurement from BEFORE that change and has not
been re-run: the 40 real sentences are not in this repository, and
`doc_claims_check.py` does not regenerate the bake-off. It needs a re-run on
the submittal sample before a new recall is quoted, counting new false
positives on the same pages as well as recall.

Prose false positives were also measured rather than assumed. The largest
single source is the preposition "in": "borings were advanced 12 in the
northern block" reads as a 12-inch depth unless the following word is checked
against a stop list, which is why one exists.

## Scale (2026-09-16)

`planlens.ir.measure` refuses to turn page points into feet without a resolved
scale, and reading a scale off a title block or a graphic bar is inference. But
when someone calibrates a sheet in Bluebeam ("Store Scale in Page") or measures
with Acrobat's tools, the calibration is **written into the file** as structured
data (ISO 32000-1 §12.9): the page dictionary's `/VP` array of Viewport
dictionaries, and a `/Measure` dictionary on each measurement markup. That is
the drafter's own statement, and `scale.py` reads it.

**What is read.** From `/VP`: each viewport's `/BBox`, `/Name`, and `/Measure`.
`/Subtype /RL` (rectilinear) gives `/R`, the ratio string, and `/X` / `/Y`,
number formats whose `/C` is the conversion factor and `/U` the unit, plus `/D`
and `/A` for distance and area units. `/Subtype /GEO` is detected and reported
as `kind="geo"` without parsing the geodesy — it is survey control, not a
drawing scale. From a markup: its `/Measure`, its `/IT` (`/LineDimension`,
`/PolyLineDimension`, `/PolygonDimension`, and whatever else a producer writes,
recorded unchanged), and the value its `/Contents` states.

**The frame.** `/BBox` is in unrotated user space and is converted with
`frame.to_display_bbox` like everything else, so a viewport box renders as-is.
Verified on a real `/Rotate 270` sheet: the stored box fits the unrotated
mediabox (612x792) and overflows the displayed rect (792x612). A markup's
derived length is computed on the **unrotated** vertices, because `/X` and `/Y`
are per-axis and a rotation swaps the axes; a length must not change with how
the page is displayed, and the tests assert it across /Rotate 0/90/180/270.

**What `/C` means, and how that was established.** `/C` multiplies, and its
basis is one PDF user-space unit (one point): `x_per_point = C`, in units of
`/U`. The real anchor is the one rectilinear viewport the corpus contains,
which stores `/X [<</C .01389/U( )>>]`. A point is by definition 1/72 inch of
paper, `0.01389 x 72 = 1.00008`, and the unit label is blank — so the file is
stating the untouched 1:1 identity, in inches, per point. Had `/C` meant
"user-space units per `/U` unit" the number would have been 72. No real
CALIBRATED (non-identity) rectilinear page has been run through this code, so
`page_viewports` cross-checks `/R` against `/X` on every file it reads and warns
above a 2% disagreement; that is how a misreading would announce itself on the
first real calibrated sheet, rather than producing a plausible wrong number.

**Measured, before any of this was designed** — a real Bluebeam-marked-up
submittal (260 pages), a ten-sheet public drawing corpus, and every other PDF in
the working tree (162 files):

| finding | number |
|---|---|
| documents with a populated `/VP` | 2 of 162 |
| pages with `/VP` populated / empty (`[]`) on the real submittal | 1 / 7 |
| its one viewport | `/Subtype /GEO` (survey control, no ratio) |
| public sheets with a viewport | 1 of 10, `/Subtype /RL`, the 1:1 identity |
| measurement markups anywhere in the corpus | 0 of 426 annotations |
| whole-page viewport coverage of its page | 0.845 |
| cost of the `/VP` scan over 260 pages | 0.02 s |

Three of those changed the design. **An empty `/VP []` is normal** — seven
consecutive drawing sheets carry one — so it returns no viewports and no
warning. **A viewport is not a scale**: `is_calibrated` is False for a
georeferenced measure, for unreadable factors, and for the 1:1 default, so the
`! look:` advice still tells the model to read the title block. And the scan is
cheap enough that `viewports` sits on `PageSummary` (the page map) rather than
behind a full page read: 0.02 s for all 260 pages on its own, and adding it to
the page map moved the total by less than the run-to-run spread of the map
itself (10.3 s against a 11.8 s baseline on the same document, the difference
being noise). `advice.py` uses it there.

**No real Bluebeam-calibrated page has been run through this module.** The
calibrated path — a populated `/R`, a non-identity `/X`, a dimension markup with
its own `/Measure` — is built to the specification and exercised by
`planlens.testing.scale_fixtures`, which writes the viewport and the markup with
`xref_set_key` in raw PDF syntax at /Rotate 0 and /Rotate 90. When a real
calibrated submittal appears, re-run the probe against it first.

**Reading the raw syntax.** PyMuPDF's `xref_get_key` cannot index into an array,
so `/VP` arrives as a raw PDF string either way. `scale.py` lexes and parses the
small subset of object syntax these structures use and follows indirect
references through `xref_object(xref, compressed=False)` — `/Measure` is
indirect in one real file and inline in the other. It is deliberately tolerant:
anything unreadable becomes a warning and a missing field, never an exception.

**Out to the reader.** `PageSummary.stored_scale` is one line
(`1 in = 20 ft [viewport]`) and reaches the page map as `scale`, kept separate
from `scales`, which is what the page's own text says. A dimension markup
renders with its scale, the value it states, the length its path derives and any
disagreement between them — both, because agreement is the evidence the factors
were read right. `scale.to_quantity` is the bridge to `planlens.ir.measure`:
with a calibrated viewport it returns a `Quantity` in feet or metres at
confidence 1.0 whose `basis` names `pdf_viewport` or `measurement_markup` and
the ratio; without one it returns points with `scale_known=False`.

## Visual scales (0.13.0, 2026-10-09)

`scale.py` (above) reads the scale a PDF STORES. A scan, a plotted chart or a
log carries its scale only as drawing: a ruler, gridlines, a bar. This layer
finds those from the page and converts a drawn position into a value with a
stated uncertainty. Geometry says where, the caller says what: code finds and
measures, a model at most reads the printed label values. Nothing here calls
a model, and it uses numpy and PyMuPDF only (no OpenCV, so it runs on hosts
where OpenCV cannot load).

- **`scales.Scale`** (`scales.py`) — a fitted map from a position along a
  (deskewed) axis to a quantity, linear or log10, valid over its `extent`,
  carrying its anchors, fit residual, the anchor rule that tied labels to the
  drawing, a confidence and a 95 % +/-. `Reading` is a value read through it,
  displayed no finer than the print. Adapters: `scale_from_ruler` (a log's
  `Ruler`), `scale_from_viewport` (the stored `/VP`), `scale_from_stated` (a
  note such as "1:100") and `scale_from_two_points`. `fit_points` and
  `fit_labels` refuse uneven runs, drop one misread label and name it, and
  refuse two.
- **`scalefinder.find_scales(doc, page, values=None)`** — a `PageScales` of
  frames: depth rulers on logs, gridded, dotted and tick-only plots (log axes
  from the decade pattern of the gridlines), profiles (stations and
  elevations as separate scales) and plans (stored viewport, graphic bar,
  stated note, N/E grid, compared with each other and flagged when they
  disagree). Text comes from the text layer, OCR or Azure DI text, or label
  blobs on a scan. A scan with no text comes back `needs_values` with the
  label boxes; the caller reads them and passes `values`, which may be given
  as printed ("1.0", "12+50"). A sketch not drawn to scale is refused.
  A scale note is read in the languages drawings are lettered in
  (`scale.SCALE_WORD`: scale, escala, échelle, Maßstab, scala, skala,
  schaal) and with the short labels written before a ratio ("E= 1:100",
  "ESC. 1:50", "M 1:100"); a bare ratio with no such word is not a scale.
  **A scale per view (PL-47 (1)).** A detail or section sheet writes a scale
  in each view's title. Where a sheet writes two or more different scales,
  each written scale is tied to the view it labels (`views.py`: the sheet
  rendered at 24 dpi, the border's and the title block's long lines taken
  out, the ink grown over 12 pt gaps; each block at least 54 pt each way is
  a view; a note's view is the smallest block it sits in, else the nearest
  within 1.5 in, over or under it). The view is the scale's `view` box in
  the listing. Two notes of different scales on one block get no view, and
  where a scale bar or a stored scale agrees with no written scale (the
  sheet may be re-plotted at another size) no view is tied: the bar or the
  stored scale serves every view, as before.
- **`measuring.measure(doc, page, where, kind, ...)`** — snaps a rough box to
  `line`, `lines`, `point`, `edge`, `curve` (at an axis value), `distance`
  (to a second box) or `text`, and reads it through the scale whose region
  holds it. One candidate is taken; two or more are listed and none chosen.
  A `distance` with both ends in one view of a sheet that writes a scale
  per view is converted with that view's scale and says so (`view`); one
  in no view, or across two, keeps the sheet's first scale and warns; a
  `scale=` named by the caller is used as named.
  For `line`, `point`, `curve` and `distance`, a box that may be 25 pt or
  more off (its `pad`), or a small box in a window over 300 pt across, has
  every candidate listed and none chosen. With no scale the answer is in page
  points and says `scale_known: false`. With no box it lists the page's
  scales. Its arguments are read as given or refused, never quietly read as
  something else (app BACKLOG PL-26): `side` for `edge` is one of top,
  bottom, left, right in any case, top when left out, and another word is
  refused with the four named (it used to be read as top); `at` for `curve`
  holds one axis value, a key given as null is left out, and two values are
  refused (only the first used to be read).
- **`raster.py`** — the pixel layer under the finders: render with a
  megapixel cap, Otsu and a permissive line mask, skew from long rules, solid
  and dashed lines, components, text blobs, markers, column runs.

`log_grid` uses these for scanned logs (its raster leg), and the `measure`
tool and `log_grid`'s `values=` argument are how a host reaches them. The
fixtures that state every answer are `planlens.testing.visual_scale_fixtures`;
the measured figures are in `CHANGELOG.md` 0.13.0 and are not repeated here.

## Tables

`page.find_tables()` on the vector content. Rows are kept whole: PyMuPDF's
in-grid header guess is row 0, which on forms such as boring logs is a title
strip, so a header is reported only when found outside the grid (or marked by
Azure). Columns empty in every row are dropped and counted in `notes`. Cost is
the reason tables are page-level only: 30 s of the 36 s a full measurement pass
took over 260 pages.

The same cells on PyMuPDF 1.x and 2.x (`planlens/pymupdf_settings.py`). 2.0
imports `pymupdf4llm`, which turns the ascender/descender corrections off for
the whole process, so character boxes hug their glyphs ("A-1" read
"A1\n-"), and an ONNX layout model, which `find_tables()` consults by default
(two ruled tables side by side read as one). Tables are read on the ruling
lines alone (`use_layout=False`) with the corrections on for the read, then
the setting found is put back.

**A table that runs on to the next page, for a host that asks (PL-09).**
Read page by page, a table printed over two pages is two tables, the second
with its column titles on the page before. `Document(...,
continued_tables=True)` (off by default) puts a note on each:
"continues on page N as table pN.tbl0" on the earlier, "continues table
pM.tblK from page M: its first row repeats that table's column titles" (or
"the column titles are on that page, not repeated here") on the later.
Rows, ids and boxes are unchanged; only `notes` gains a line.
`continued_tables.table_continuation(earlier, later)` is the rule, on two
pages' contents: the last table of one page and the first of the next have
the same column count and left and right edges (6 pt); nothing of the
body (outside the 8 % bands) is printed below the first or above or
beside the second, except a line saying "continued" or a line printed
outside the first too (its caption); the running header and footer are the
same on both pages, page numbers aside and the tables' own lines in those
bands left out, so two borings' one-page logs on one form are not linked
wherever the page prints the boring's number outside the grid; and the
second repeats the first's first row or says it is continued. Two pages
that share a ruled form AND its column titles, with nothing outside the
grid that differs, are linked: the rule cannot tell them from one table.
Never linked: tables of fewer than two columns, pages of different
widths, and two pages where a line of text has no box (it cannot be
placed above, below or beside a table). The neighbours are read with their tables once and kept
(`Document._unlinked`).

## Page map

`classify.classify_page` from cheap measurements (text chars, CAD-text chars,
vector path count, image coverage, page area, ruling lines): `drawing_sheet`
(larger than tabloid with content), `scanned`, `form` (a ruled grid — at
least 12 long horizontal AND 12 vertical rules on a letter/tabloid page;
measured: boring logs 23-44 x 32-39, prose 0 x 0, program printouts under
10), `figure`, `text`, `blank`, `mixed`. Coarse on purpose; every row carries
the numbers and the rule. `needs_ocr` is separate from kind and is cleared when
the page's text came from an optical source. Measured: 4.5 s for 260 pages.
Headings: an Azure title/sectionHeading block if present, else the largest-font
text-layer line.

Each `PageSummary` also carries (2026-09-14, after the owner asked what else
the map could say): `n_words` and `text_density` (words per square inch —
prose 1.5-6, dividers and drawings 0.1-0.7), `n_images`, `ruling_h/v`,
`rotated_text_fraction`, the `header` and `footer` band text (top and bottom
8 %), the page number PRINTED on the page (`printed_page`, `printed_of`), a
`sheet` number ("S-101"; since PL-37 read in the title-block bands by the
sheet index's rules for one sheet, below; since PL-41 the index's own
number once the index has been made) and, apart from it, the sheet
count ("1 of 7"; `evidence["sheet_count"]`, a page-map row's
`sheet_count`), `scales` on drawing sheets, a
`divider_title` (APPENDIX / ATTACHMENT / ITEM / cover ... on a page under 60
words), `duplicate_of` (same kind, words and path count as an earlier page —
or, where the words are too few to decide, the same picture — and in both
cases the same render: see "Duplicates on scans" and "Distinct sheets are not
repeats", with `duplicate_rule` naming which) and the `segment` it belongs to.

`layers` (2026-09-16) names the optional-content groups the page's line-work
sits in — a plotted sheet's CAD layer names, the drafter's own words for what
the geometry is. They cost nothing: the map already read every path twice, to
count them and to count rules, and those two passes are now one, which made
the whole 260-page map measurably FASTER than before the names were collected
— four paired runs on one machine, a median of 5.4 s after against 8.7 s
before, on a run-to-run spread of 2.5-4 s. A real
submittal sheet can use dozens, so a row carries the first
`LAYER_NAMES_ON_ROW` names and, when it cuts the list, the total as
`n_layers`. `planlens.ir` reads the same names onto each entity, so a reader
who sees a layer on the map can ask the geometry queries for it by name.

### Structure (`structure.py`)

A stapled submittal is several documents, and nobody wrote a contents page
for the staple — but each constituent prints its own running header/footer and
its own page numbers, and those change exactly at the seams. `segments()` cuts
the page list where the running key changes (digits masked, numeric-only
fragments dropped, containment allowed so a package's page stamp matches the
longer footers inside it), at dividers, at page-size changes, between drawing
sheets and everything else (consecutive sheets never split — their bands are
full of labels), and where printed numbering restarts at 1 (a nested
document). A segment reports its pages, title (divider > running header >
footer with numbering stripped > first heading; a drawing set by its sheets),
kinds, `printed_pages`/`printed_of`, header, footer, sheets, first heading.

A tab with no text layer of its own — a scanned divider someone labelled with
a text box or a stamp — is titled by that markup (PL-02): a FreeText or Stamp
of at most 8 words, read through the same divider rules, largest first, on a
page that is not a drawing sheet and has no more than 60 words of its own. The
page's evidence names it (`divider_from_markup`). A sticky note does not count
(its words sit in a pop-up, not on the page), nor a longer comment that
happens to start "Section ...", nor a callout (`/IT /FreeTextCallout`) or a
markup in a reply thread: on a scanned page a reviewer's "Figures need a
scale bar" otherwise titled a segment. A short plain text box that reads like
a title ("Section 3 incomplete") still does; nothing on the page tells it
from a tab's label.

Measured on the real 260-page submittal: 29 segments — transmittal, review
letter, tabs, the seven-sheet drawing set as one segment, the calc package
stamped 1-245 with its Appendices A-E as dividers, the boring logs as one
`form` run, and four calc sheets recognised as nested documents by their own
"Page 1 of 4" numbering. `printed_pages` is what lets the agent turn "see
page 24 of the calcs" into a PDF page, and cite the printed number back.

### Duplicates on scans (2026-09-16)

`duplicate_of` was decided from a page's text and its path count, which is
precisely the evidence a SCANNED page does not have: two scans of one sheet
both carry no text and no linework, so neither was ever a duplicate of
anything. A reviewer with the file open in a viewer can see the repeat at a
glance. `imagehash.py` gives the same evidence in numbers — the page rendered
to a 17x16 grayscale grid in the DISPLAYED orientation, each pixel compared
with its right-hand neighbour: 256 bits, 64 hex characters, numpy and PyMuPDF
only (no `imagehash`, `Pillow` or `scipy`). MuPDF does the resize, by
rendering through a matrix straight to the target grid rather than scaling a
big image here. Annotations are left out of the render: a reviewer's cloud on
one copy must not hide that it is the same sheet. `duplicate_rule` on the
page-map row now names which rule fired, `"text"` or `"image"`; the hash
itself is never printed, because 64 hex characters tell a reader nothing.

**Measured before any threshold was chosen**, on the 9x8 grid the first build
used — a real 260-page submittal and the ten public Mecklenburg sheets. The
figures below are all at 64 bits; the grid is now 17x16, and what that changed
is the section after next.

| | distance (of 64 bits) |
|---|---|
| a page against ITSELF, re-rendered or re-opened | **0** (10 pages, two opens, 0 differ) |
| the closest pair of DIFFERENT pages the rule compares | **4** (two figures drawn off one template) |
| ... the next closest | 11, 15, 15, 17 (drawing sheets of one set) |
| the ten public sheets against each other | min 7, median 27, max 38 |
| consecutive boring-log pages (the text rule covers these) | min 1, median 7 |
| a rescan of ONE page (other dpi, JPEG quality, offset, skew) | 2-8 on a high-contrast sheet; 17-26 on the rest |

Three findings shaped the rule.

- **The claim is "placed twice", not "scanned twice".** A copy re-encoded
  through another resolution and JPEG quality drifts as far from its original
  as two different pages of one template sit from each other — the two classes
  overlap, and a finer grid does not separate them: at 256 bits a true copy of
  one sheet drifts 20-31 bits while two different boring logs sit 21 apart,
  the same overlap one scale up. So the threshold is set for pages that RENDER
  the same, which is how a duplicate actually reaches an assembled submittal:
  an appendix bound in twice, one scan filed under two tabs, a sheet repeated
  in a set. A page placed twice is 0 bits away at any grid size.
- **The picture never overrules the words.** Sheets off one border and title
  block differ by a sheet number and a few labels — most of what a reviewer
  needs and almost none of the ink. The synthetic submittal's two D-size
  sheets are *within* the threshold of each other (0 bits apart at 256 as at
  64), and the first build collapsed the drawing set into its first sheet. So
  when both pages carry enough text for the text rule to have hashed them and
  those hashes differ, no image match is allowed. The picture speaks where the
  text is SILENT.
- **A page with no picture gets no hash.** A near-blank page hashes to
  almost-nothing — and so does the next near-blank page, which made three
  different near-blank pages "the same page" at any threshold.

#### The grid is 17x16 because 9x8 cannot read a FORM (2026-09-16)

The first build hashed to a 9x8 grid, and on a 202-page report that grid
claimed **69 pages of a 73-page laboratory appendix as duplicates of the
first**. Rendered, they are different sheets: sieve and Atterberg results for
different samples, a density table, a moisture table. What they share is one
printed template, one diagonal DRAFT watermark and very little ink — the
numbers that make a sheet itself are a few percent of it. An ingest that
skipped duplicates would have dropped the entire appendix, which is the worst
failure this field can have: it tells a reviewer to skip pages nobody read.

Measured over the 2,628 pairs that appendix makes, and over five real
documents (202, 455, 97, 94 and 260 pages) plus the ten public Mecklenburg
sheets:

| rule | pairs within 2 bits, 73 sheets that are all DIFFERENT | closest pair |
|---|---|---|
| 8x8 = 64 bits | **1,260 of 2,628** | **0** |
| 8x8 on an INK-NORMALISED render | 1,763 of 2,628 | 0 |
| 16x16 = 256 bits | **0 of 2,628** | **5** |
| 24x24 = 576 bits | 0 of 2,628 | 11 |

Thresholding the render first — so the light watermark and the paper tone drop
out and only ink remains — was the obvious fix and is the WRONG one: it is
measurably worse than doing nothing, because the template's own rules and
boxes survive the threshold while the data does not. **Resolution, not
contrast, is what tells two filled-in forms apart.** 16x16 is the first grid
that separates them and 24x24 buys nothing further, so `HASH_SIDE` is 16.

`DUP_HASH_DISTANCE` stays at **2**, re-derived at the new width: a page placed
twice is 0 bits away, and the closest genuinely different pair anywhere in
that measurement set is 5 (two laboratory sheets) — two bits of margin below,
three above. The old figure it replaces was 4, on the 260-page submittal at 64
bits; that pair re-measures at 24 bits of 256.

**The emptiness gate had to change with it.** The old floor was the grey RANGE
of the whole grid (`MIN_GRID_SPREAD`, 32 of 255), and a single printed border
defeats it: an appendix divider is white paper inside a rule, the rule spans
the full range, and the page sails through. At 9x8 that page was withheld for
an unrelated reason — the coarse grid averaged the border away — so the flaw
only surfaced when the grid got finer, and "APPENDIX D" and "APPENDIX E"
became the same picture at a distance of 0. The floor is now
`MIN_CONFIDENT_BITS`: how many of the 256 bits sit between two cells whose
greys differ by more than `INK_CONTRAST` (16 of 255) — bits set by a picture
rather than by rounding. Measured over 198 gated pages of those five documents
and ten sheets, the two populations do not touch:

| | confident bits (of 256) |
|---|---|
| near-blank pages — dividers, cover sheets, a slip-sheet (12 pages) | 0, 1, 2, 2, 2, 2, 2, 2, 3, 4, 4, 9 |
| every page carrying a figure, a form, or a scan of one (186 pages) | **10 and up** (median 25) |

The floor sits in the gap at **8**. Across those five documents the new rule
claims no image duplicate at all: 69 claims become 0 on the report with the
appendix, and the other four claimed none before and none now.

**The gate is a cost decision, measured.** A hash is computed only where the
text cannot decide: `needs_ocr`, kinds `scanned` / `figure` / `drawing_sheet`,
or under 50 text-layer characters — and never on a `blank` page, because every
blank page looks like every other. The finer grid costs nothing: on the
260-page submittal, hashing all 260 pages measures 1.26 s at 9x8 and 1.26 s at
17x16, and the 13 pages the gate admits 0.27-0.29 s either way — the cost is
the render, not the grid. In four paired page-map runs the gated cost sits
inside the run-to-run spread (median 6.1 s with against 5.8 s without, on runs
ranging 3.1-7.3 s). The 260-page document contains no duplicates and the rule
claims none; its 29 segments are unchanged, because segmentation reads
headers, numbering and page size and has never read `duplicate_of` at all — so
an image duplicate behaves in `segments()` exactly as a text duplicate does.

A page a viewer shows sideways or upside down is **not** called a duplicate:
the hash is taken in the displayed orientation like every coordinate here, and
a turned page is one a reviewer still has to look at. /Rotate 90 fails the
page-size guard before the hash is consulted; /Rotate 180 keeps the size and
is rejected on the picture alone (measured 130 bits of 256 apart on a public
sheet).

#### Distinct sheets are not repeats (2026-10-14, BACKLOG PL-07)

The review suite's 24-sheet set, every sheet lettered in strokes (no text
layer) off one border, legend and title block, came back from
`open_document` with `"duplicate_pages": "1-2,4-23"`. The text rule keyed a
page on its kind, its words and its path count, and admitted any page with 30
paths: with no words, kind and path count were the whole key, and the
fixture's sheets all have the same number of paths. The picture hash was not
to blame there (its closest pair of those sheets is 18 bits apart), but it
would have been on the next set: a sheet against its own revision — one
0.06 in tag's letter changed, one tag moved 30 pt, the sheet number changed —
is 0-1 bits apart at 256 bits on 11x17, D and E sheets alike. The hash
records where a page gets lighter and darker, and a small label moves none
of it.

Three changes, each general:

- **Words name a repeat only when there are enough of them.** The text rule
  now needs `TEXT_DUP_MIN_WORDS` (15) words of the page's OWN, outside the
  header and footer bands where every page of a document repeats the same
  running text (`structure.body_word_count`). A page with fewer gets a
  picture hash instead (`wants_image_hash(text_decides=False)`). Every
  non-blank page still has a content key, and two pages whose keys differ —
  different words, or a different path count — are never duplicates.
- **Every nominated repeat is confirmed on a finer render.** Whichever rule
  nominates a page, it stands only if both pages render the same at about
  36 dpi (`imagehash.fine_grid`, at least 1,024 px on the long side, at most
  2,048): no pixel more than 16 grey levels apart (`FINE_TOLERANCE`). A page
  placed twice — `insert_pdf`, `show_pdf_page`, the same scan inserted twice
  — differs by 0; the revisions above by 56-116 at their most different
  pixel; the synthetic submittal's two sheets, which differ by one digit, by
  192. This is also what keeps a stroke-lettered sheet whose only words are
  a typed title block from being called a repeat of its neighbour: the words
  match, the picture does not. A render costs about 2 ms on the tag sheets
  and is made only for a nominated page whose 256-bit hash (taken unguarded)
  is within 2 bits of the other's; the last eight are kept. So a page whose
  words match many others' is drawn fine only against the few that look
  alike: measured on 200-page sets, 200 different sheets sharing a typed
  title block and a path count map in 0.3 s, one sheet bound in 200 times in
  1.4 s, a sheet and its revision alternating 100 times in 1.7 s.
- **`duplicate_of` names the earliest page whatever order the pages are
  read in.** A page read before the one it repeats is marked when that one
  is read.

Measured after: the 24-sheet set, 22 flagged → 0; the same set with one sheet
bound in twice → that sheet only, rule `image`; the submittal's repeated
report page → still a `text` duplicate; the scanned repeats and the
laboratory sheet bound in twice → still `image` duplicates. Over all 24
documents of the app's review suite (1,032 pages) the only other change is in
UFC 3-301-01: its "This Page Intentionally Left Blank" pages 3 and 5 are no
longer duplicates of page 1 — 13 words of their own, too few to name a
repeat, and too little picture to hash — which is the answer a blank page
gets. The page map's time is unchanged within the run-to-run spread (the
538-page UFC 3-260-02: 3.4-3.8 s before and after). Tests:
`document/tests/test_duplicates_distinct_sheets.py` beside
`test_duplicates_image.py`.

### An unreliable text layer (2026-09-16)

A page with no text layer announces itself: `needs_ocr`, kind `scanned`, and
every tool says so. The page that does real damage is the one whose text layer
is THERE and wrong. An analysis-program printout bound into a report carries a
font with no usable Unicode map: the extraction succeeds, returns three
thousand characters, and half of them are U+FFFD. Measured on a 455-page
report, 22 pages are like this — on 14 of them 98% of the characters are
undecodable and the transcript is nothing but replacement characters.

Before this, `unmapped_chars` sat in the page's evidence and **nothing read
it**. The page was not `needs_ocr`, it was not a scan, it did not appear in
`pages_needing_ocr()`, and its transcript went to the model as prose. A model
asked what the calculation assumed answered from noise.

`PageSummary.text_reliable` is the page map saying so, with
`unmapped_fraction` as the number behind it. False means: this page has a text
layer, and it is not what the page says. Then `needs_ocr` becomes true (the
words must be read off the picture, exactly as on a scan), so
`pages_needing_ocr()` offers the page to OCR; `read_document` advice tells the
model the layer is unreliable and not to quote the text tools on it; and
`open_document` reports the pages under **`pages_with_unreliable_text`**,
beside rather than inside `pages_without_text_layer` — two failures whose
answers differ, and only the second can mislead a reader who does not look.

**The threshold is measured, not chosen.** Across five real documents (1,108
pages) only 53 carry any unmapped character at all, and they fall into two
populations with nothing between them:

| | unmapped fraction |
|---|---|
| a stray glyph — a bullet, a degree sign, a logo character (30 pages) | 0.0007 to **0.0064** |
| a broken encoding — program printouts, a laboratory checklist (23 pages) | **0.248**, 0.436-0.469 (8 pages), 0.968-0.994 (14 pages) |

`MAX_UNMAPPED_FRACTION` is **0.10**, in the empty 38x span between them:
fifteen times the worst benign page, two and a half times below the mildest
broken one. The mild "N characters could not be decoded" advice still covers
the benign pages and is REPLACED on an unreliable one, because two statements
about one problem read as two problems.

Tested on built fixtures only (`planlens.testing.build_unmapped_text_pdf`,
which draws character codes the font's own map sends to U+FFFD at a
proportion the caller sets). Deleting a `ToUnicode` entry does not work as a
fixture: MuPDF answers a missing one by substituting a font and guessing, so
the page comes back as confident nonsense rather than as U+FFFD.

### Thumbnails

`Document.render_thumbnails()` composes contact sheets — every page as a small
thumbnail with "pg <page> | PDF <pdf_page> <kind> (<label>)" beneath, 6 x 8 per
sheet, a red frame on pages with review markups — the way a viewer's page panel
shows a document. A model can take in 48 pages in one image and pick out the
plan, the logs, the tables. Cost: 3.2 s for all 260 pages; six 910 x 1322 px
images.

Both page counts are printed and named, and the legend says which is which
(PL-39). The label was a bare page counted from 0, and the tools take `page`
from 0 and `pdf_page` from 1: in brief 7 a model read "3 drawing_sheet" as PDF
page 3, looked at the sheet before the one it meant and reported five false
alarms. The PDF's own page label is dropped before it would push the numbers
past the cell, and the lettering shrinks to no less than 5 pt rather than cut
a number.

## Text sources

`Document(text_source=...)` replaces the PDF text layer on the pages the source
covers. Protocol: `name`, `covers(index)`, `extract(page, index, words)` ->
`(lines, blocks, tables_or_None, stats, warnings)`. Annotations always come
from the PDF.

`AzureLayout` wraps a `prebuilt-layout` result. planlens never calls Azure or
imports an Azure package; the caller runs the analysis (Funhouse SDK, Azure SDK,
REST) and passes the dict, or passes the function to `AzureLayout.analyze`.
`pages_needing_ocr(doc)` picks the pages worth paying for.

- Keys: camelCase or snake_case; polygons flat, pairs or `{x, y}` points (the
  Funhouse SDK's own helper reads camelCase while its integration test asserts
  snake_case — both occur).
- Frame, per page: the Azure page size is matched against the displayed and the
  unrotated PDF page (inches exactly, pixels by aspect); a page matching neither
  is scaled to the displayed page with a warning.
- Page numbers: when a subset was analysed, the result is reconciled against
  the pages sent (document numbering or renumbered from 1); anything else is
  refused rather than placed on the wrong page.
- Line confidence is the minimum of its words' confidences.
- Tables: explicit `columnHeader` cells in row 0 become the header; merged-cell
  positions stay `None`; a table belongs to the page it starts on.

The unit tests use hand-built results in the documented shape (no Azure call
is made); real results are used by the corpus measurements described under
"Page roles and work items".

## Text first, eyes second — and the tools say when (2026-09-14)

The owner's gut check of the first build: the layer was undervaluing the
model's own vision. Measured on the real submittal, the three pages a reviewer
most needs eyes on told the model nothing of the kind — a scanned plan figure
with four markups came back as two footer lines (the "no text layer" warning
fires only at zero text); a boring log as 113 fragments in drafting order and a
mangled grid; a plan sheet as 162 labels. The extractor KNEW (page kind, image
coverage, sparse grid) and did not say.

Now every result that touches such a page says so. `advice.page_advice` turns
the signals into plain statements — scanned / figure / drawing_sheet kinds,
image-bearing mixed pages, undecodable glyphs, a table whose detected grid is
mostly empty (`Table.n_cells` / `n_empty_cells`, counted BEFORE empty columns
are dropped), low-confidence optical words, markups that point at a spot —
and the tool layer prints them as `! look:` lines with the host's own
instruction for how to look (`ReviewToolkit.vision_hint`). `open_document`
lists `pages_to_view`; `document_page_map` flags `look`; a text-search miss
names `pages_not_searchable_as_text` so a miss there is not read as absence.

**Which pages, said truly (PL-39, 2026-11-13).** The kinds alone made both
lists wrong. A titled drawing-size sheet with long notes or light linework is
classed `text` or `mixed` by its content, so `pages_to_view` held 18 of brief
7's 40 coordination sheets and 6 of its 15, every callout destination left
out, under a note that called the list the scans, figures and drawing sheets;
one model took it as the set of sheets and called 18 good callouts broken.
`pages_to_view` and `look` now also hold every non-blank page 11 x 17 in or
larger (`toolkit.to_view`), the yardstick `sheets.sheet_index` uses, so the
list costs no extra reading and every page the sheet index finds is on it; the
note says that `pages_by_kind` classes by content and that a smaller page off
the list can still hold a drawing. The cost is more looks: on the coordination
sets every sheet, which is what the page's rule of looking at every page in
scope asks for anyway. Title blocks are not read for this (that is the opt-in
sheet index's work), so a tabloid page of prose is listed too.

`pages_not_searchable_as_text` had listed every page of the view kinds,
including drawing sheets with a full text layer and pages the same search had
just found hits on. It now lists only pages without a usable text layer
(`toolkit.no_text_layer`: sent to OCR, under 50 text characters, or a drawing
whose only text is its title block, under 10 characters of its own text
outside the title-block bands, the rest drawn as strokes), and never a page
with a hit. A literal
pattern holding "|" is matched as that character; the result now says that
`regex=true` reads it as "or", ahead of the fuzzy tip. `find_quantities`
keeps its own list by kind (noted in PL-39's CHECK).

`Document.render(page, bbox, marks)` gives the image itself, in the displayed
frame, pixel-capped (`DEFAULT_MAX_PIXELS`: a 300 dpi D-size render is 70 MP
and took a notebook driver down once); with marks it renders from a fresh copy
so the cached document's text is never polluted by the drawn labels. The
toolkit exposes it as `render_page` / `render_region` (PNG files) and
`ReviewToolkit.render` (bytes) for hosts that hand images to the model
directly. An image file opens as a one-page document (`source_kind="image"`,
converted to PDF by MuPDF), so a photographed drawing is reviewed like a scan.

## Image budgets — the render is the picture the model sees (2026-09-23)

Prompted by the Opus 5.5 system card (§8.13: Chartography 64% → 89% with only
a container and an image-cropping tool) and Anthropic's zoom-tool cookbook,
checked against OpenAI's "Images and vision" guide the same day. A vision model
shrinks every image to its own limits (a longest side and a patch or tile
count) before it looks. The fixed 2000 px page was therefore either shrunk by
the server (GPT-5.4 `high`: 1.6 MP; Claude: 1568 px), so the pixels the model
spoke of were not ours, or far below what the model could take (GPT-5.4
`original`: about 10 MP). And a region at a fixed 200 dpi left most of the
budget unused.

`budget.py` names the published limits (`openai-high`, `openai-original`,
`gpt-4.1-high`, `claude`, `claude-hires`). `Document.render(budget=...)` makes
the page or region the LARGEST image that budget holds: it re-renders the
region from the PDF at whatever dpi fills it (capped at `MAX_RENDER_DPI`), and
checks the image to the pixel, because the clip's pixel rect rounds outward
and one pixel can cost a row of patches. That check also fixed an old
misreport: a whole-number dpi made the "2000 px" page 2016 px.

Zooming on what was seen. The toolkit remembers what each image it rendered
shows (page and clip), so `render_region(image=..., image_box=...)` takes a box
read off an earlier image and maps it back to points with
`image_box_to_page`. The box convention follows the model's family: OpenAI
advises a 0-999 grid (`norm1000`), which survives any resize; Anthropic advises
pixels of the image as seen (`px`), which is exact only because the budget
makes the image as seen the image we hold. Every render's note states the
pixel size, the top-left origin and the convention to use.

Format. The cookbook sends JPEG to stay inside request limits. Measured here:
on a vector sheet (white paper, thin lines) PNG is about HALF the size of a q92
JPEG, and JPEG smears the lines. `fmt="auto"` keeps whichever is smaller:
PNG for drawings, JPEG for scans.

Default unchanged: with no budget, a page is about 2000 px and a region is at
200 dpi, as before.

**Measured, not assumed (0.9.0, 2026-09-24).** The first Tiny Apps run sent a
half-size bridge sheet (5 pt lettering) to `tinyapp-gpt-medium`; the model said
it was "too blurry", and it was right about what it saw. Asked through the API,
the alias was GPT-5.1 — a tile model (768 px short side), which also accepted
`detail="original"` and ignored it (630 image tokens either way). A deployment
name is an alias its owners can re-point, so `budget_from_probe` reads the
budget off what three blank squares cost at `high` and `original`; ratios
cancel each model's token multiplier. And `text_px` / `legible_window` turn
"is it legible?" into a number every render carries, because the right answer
on that sheet was never a bigger picture: its 75 rebar callouts were exact text
in the text layer, and a 238 pt zoom reads them at 16 px.

## find_like — every copy of one mark (0.10.0, 2026-09-25)

The next real set had NO text layer on its drawings: 0.06 in lettering drawn
as SHX strokes, a legend table on every sheet naming every penetration type,
and the question "where are the GCE penetrations?" meant the CALLOUTS — tags
on the plan with a leader — not the 85 legend rows. Whole-sheet vision at the
768 px the deployment then got read GCE as QCE and found none. Three facts
shape the answer:

* **CAD letters the same way every time**, so one located copy finds the
  rest by image correlation (OpenCV `TM_CCOEFF_NORMED` on the ink image,
  13 scales x 4 rotations, peaks only, merged when overlapping by a third of
  the smaller box or when a much weaker hit touches a stronger one — the
  example shrunk and turned matches fragments of letters).
* **Correlation cannot read.** GCG shares two of GCE's three letters and
  scores up to ~0.85 against true copies' 0.64-1.0 (the low end is a tag
  turned 90 degrees), so no threshold separates them. Hits are candidates,
  and `like_sheets` presents them — cut out with their surroundings,
  upright, lettering ~34 px, numbered — for a vision model to read at a size
  it cannot misread. Verifying is the host's job; planlens calls no model.
* **What a hit IS comes from the geometry.** A legend row is a hit with a
  rule close above and below spanning well past it, or a hit at the same
  place on most same-size sheets. A callout is a hit with a drawn path that
  has a VERTEX at the tag (within one lettering height) and reaches at least
  2.5 heights away — a wall passing by has no vertex there, and the strokes
  of the lettering itself stay inside the tag. The path's far vertex is where
  the leader points.

**Two matchers (after 0.11.0).** OpenCV cannot be loaded on the hosts the
users are on — its wheel's OpenSSL fails the FIPS self-test and aborts the
process (Foundry, Funhouse) — so the correlation also exists in numpy alone,
computing the same score: the page in square FFT tiles overlapping by a
template plus a peak window (so the hill-top test never needs another tile),
each tile correlated with the ZERO-MEAN example (the numerator outright),
window sums and sums of squares from integral images (exact, the ink is
integer), flat windows scored 0, a half turn as convolution with the quarter
turn's spectrum, and one tile size per scale (memory: two template spectra
and one tile at a time). The scales come from a port of `cv2.resize`. Same
hits on the tag fixtures; the only differences are which of several EXACTLY
tied positions counts as a hill's top (float32 against float64 rounding),
which the default threshold never meets there. `PLANLENS_FINDLIKE_BACKEND`
or `backend=` chooses; `auto` takes OpenCV where it loads.

The fixture (`planlens.testing.tag_fixtures`) draws that set with a small
single-stroke font so the tests exercise stroke lettering, not a text layer. A host sets `ReviewToolkit(image_budget=...,
image_format="auto")` for the model it runs.

## MCP (2026-09-16)

`planlens.mcp_server` puts the same tools on the Model Context Protocol, so a
host discovers them instead of being programmed against them. It is generated
from `ReviewToolkit.specs("plain")` — one MCP tool per spec, same name,
description and input schema, dispatched through `call_json` — because a
hand-written second list is a copy that drifts: a tool added to `specs.py`
appears on the wire with no edit to the server.

Three things the wire changes, and nothing else. The pictures travel: any
result naming an `image_path` gets that PNG attached as image content (one
rule, not a per-tool table), so `image_view_hint` says the image is attached
rather than sending the model to a file it cannot open. The `! look:` hint
defaults to `DEFAULT_VISION_HINT`, which names `render_page` / `render_region`
— correct here, because on this surface those tools ARE the way to look,
unlike an app that hands pages to its own vision tool. And a toolkit error
(`{"error", "hint"}`, already the model's instruction for fixing it) becomes
an MCP tool error with the message intact; nothing reaches the host as a
crashed connection, and the calls run in a worker thread so a D-size render
does not hold the event loop.

The server opens the files the caller names, with the caller's privileges, and
authenticates nobody: the host decides who may run it, `--root` confines it to
one directory tree (`realpath` then prefix test, so `../`, an absolute path and
a symlink out are all refused the same way), and a shared HTTP deployment needs
authentication from the platform in front of it. The SDK (`mcp`) is an optional
extra pinned to its major version; v1 and v2 are different APIs.

## Page roles and work items (2026-09-16)

`roles.py`. The page map says what a page LOOKS like; this says what it IS —
narrative, a boring log, a laboratory sheet, a calculation printout, a report
bound inside another report — and groups the pages into the work items a
reader consumes one at a time. Rules over the evidence the page map and the
text extraction already produce; no trained model, and nothing keyed to a
firm, a project or a template.

### What decides a page, in order of authority

1. **The document's own structure.** An appendix tab STATES what its appendix
   holds ("APPENDIX B - LABORATORY TEST DATA", "PART 2 - FIELD BOREHOLE
   LOGS", "APPENDIX D - CALCULATIONS", and often a contents list beneath),
   and every page up to the next tab inherits it. A tab that hands its
   appendix to somebody else's document ("APPENDIX C - GEOTECHNICAL REPORT
   BY OTHERS") takes every one of that document's pages, whatever those pages
   look like, because it is one appended document.
2. **What the page's own title says.** Read from the page's largest two type
   sizes and its top and bottom bands, never from a keyword anywhere on the
   page: a laboratory sheet prints the boring and depth its sample came from,
   and a narrative page discusses the test pits. Where the running header of
   an appendix would decide the answer on its own ("Test Pit Logs and
   Photographs" on every page of it), the page's OWN title is used instead —
   the lines of its bands that do not repeat across the document.
3. **The page's shape**, as `PageSummary` measures it: ruled form, figure,
   scan, word density, images.

Four more rules decide what happens when those three disagree, and each was
measured before it was kept (2026-09-16, round 5):

- **A page that names itself beats its tab.** A cue found in the page's own
  largest type always wins; a cue found only in its running bands wins when
  it rests on enough evidence to be more than a mention
  (DECISIVE_WEIGHT) -- a log form carries a dozen field labels, a
  laboratory sheet naming the pit it sampled carries one. The cue tables run
  on any page that has words, because a plan comes back measured as a form,
  a figure, a scan or a mixed page depending on how it was plotted.
- **Sitting in front of the first tab is a position, not evidence.** A page
  is the report's prose when it also carries the narrative's running band,
  its printed numbering, or the density of prose. Where a document prints NO
  tab at all, nothing inherits anything, the narrative is only what carries
  the report's own running band, and the outline says no_dividers so a
  reviewer knows to look.
- **A tab that names several things chooses on the page, or says so.** A
  ruled grid with a depth column is one of the logs; a results form or a
  plotted result is laboratory work; a page that is mostly picture is
  photographs. Where the page's shape says nothing the answer is other
  with the tab's candidates listed and a confidence under 0.5 -- never a
  confident wrong role. A RUN of such pages closed on both sides by one log
  is filled in from the document's own ordering, at 0.55.
- **A page inside a report bound into this one is a page of THAT report.**
  Its role stays appended_report -- the role is the binding -- and what
  the page itself is goes into the evidence as inner_role, so the prior
  investigation's logs and laboratory sheets can still be made into items.

Four earlier rules carry most of the work and each exists because of a
measured failure:

- **A tab's declaration is read from its own type, not the whole page.** A
  tab page inherits the PREVIOUS appendix's running footer; read from the
  foot of the page, the new appendix is handed to the old one.
- **What repeats is boilerplate.** A top- or bottom-band line printed on
  three pages or more (compared with its digits masked, so a caption that
  counts still matches itself) is the document's running band, not anything a
  page is saying.
- **A document's appendix lettering is a sequence, and a nested document
  restarts it.** A report bound inside appendix C brings its own A, B, C, D,
  E; the outer report's next tab is D, and D following the inner E is the
  outer document speaking again, not the inner one going backwards. That is
  how the extent of an appended report is found without reading it.
- **A second volume announces itself with a contents page.** A title page
  part-way through a PDF, followed within three pages by a table of contents,
  opens a new volume of the same report — its narrative is narrative. A
  laboratory certificate headed "Certificate of Analysis ... submitted to"
  has no contents page after it and opens nothing.

### Work items

One item per boring / test pit / CPT / DCP log, with its "Page 2 of 3"
continuation sheets folded in; one per laboratory sheet or multi-page test;
one per calculation printout (a run of pages with one program banner or one
calc title, not one item per page); one for each narrative run; one per
appended report. Every page row names the item it belongs to; a divider
belongs to none.

### What is measured

Two corpora, and they say different things. **The second one is the number to
read.** Both are private and neither is in this repository; the measurement
scripts and their outputs live with the corpora.

#### In sample: the 14 hand-labelled reports

Scored against 4,147 hand-labelled pages of 14 real geotechnical reports
(2026-09-16), 38 to 729 pages each, English, French, Spanish and Portuguese,
text-layer and scanned, some read through Azure Document Intelligence. Split
into nine the rules were developed on and five set aside — an
optical-character-over-scan report, a pure scan read through Azure, a short
second volume, a 729-page report from another firm and a report in a non-US
format.

| role | dev P / R | set-aside P / R | hand-labelled |
|---|---|---|---|
| `boring_log` | 0.95 / 0.92 | 0.99 / 1.00 | 273 |
| `test_pit_log` | 0.95 / 0.89 | 1.00 / 0.90 | 251 |
| `lab_test` | 0.96 / 0.99 | 0.81 / 0.98 | 992 |
| `narrative` | 0.98 / 0.95 | 0.96 / 0.79 | 433 |
| `calculation` | 1.00 / 0.99 | 0.97 / 0.90 | 1,009 |
| page accuracy | **0.92** (2,847 pages) | **0.88** (1,300 pages) | 4,147 |

`appended_report` scores 1.00 / 1.00 on the set-aside reports over 472 pages
and is reported, not gated, along with the other twelve.

**Neither column is held out.** The split was imposed after the rules were
written, and the rules had already been tuned against all fourteen reports.
So the set-aside column is a weaker statement than it looks, and the roles
that fail there fail on pages the rules had already seen. The confusions that
cost them are `other -> lab_test` and `calculation -> lab_test` (a tab of
laboratory results claiming the summary tables and the odd calculation bound
behind it), `narrative -> lab_test` and `narrative -> other`. They are one
failure class: a page that says nothing about itself taking its appendix
tab's word for what it is.

#### Out of sample: 70 pages the rules had never seen

The honest measurement. Five pages drawn at random from each of fourteen
further reports — a wider mix of firms, formats and decades than the labelled
fourteen — hand-labelled from contact sheets BEFORE the rules were run on
them, with a second acceptable label recorded where two are equally
defensible. Those reports were never opened during development.

| 70 pages, never seen | strict | accepting the alternate label |
|---|---|---|
| the rules as first written | 0.71 | 0.77 |
| **the rules as shipped** | **0.79** | **0.86** |
| as shipped, excluding four scanned pages with no text source | 0.83 | 0.91 |

**0.79 is what these rules do on the next report; 0.92 is a description of
the fourteen they were written against.** The gap is the point of the
measurement, and it is why an inherited role carries `INHERITED_CONFIDENCE`
and says which rule fired: the pages the rules get wrong out of sample are
almost exactly the pages a review pass needs to look at. Every remaining
strict miss is a page that says nothing about itself — two photograph pages
and a figure under a tab that names several things (`other` with candidates,
as designed), four scanned pages with no text source, three inherited labels
the alternate accepts, a table of contents carrying the narrative's running
header, a laboratory slip-sheet naming the laboratory, and a core-photograph
log with no caption.

### What is NOT measured, and what it will get wrong

- **`dcp_log` recall is 0.54** (29 of 54; precision 0.97). What it misses are
  dynamic-cone sheets that are scans without a text layer, or French forms
  whose title names a boring and a dynamic cone in one line. It is honest to
  say the role is under-served rather than to tune for it.
- **`other` is a residual, not a class** (precision 0.51). A page that is a
  legend, a summary table, a groundwater reading sheet or an unlabelled form
  is "other"; so is a page the rules could not place. A reader must not take
  `other` as a statement.
- **`figure` and `plan` are weak** (0.26 and 0.29 precision). A figure page
  carries the least text of any page in a report, and the rules are text
  rules.
- **A page with no text at all cannot be placed by its title.** Nine boring
  logs in one corpus report are image-only in a report with no Azure result;
  they come out `figure`. Attaching an optical text source fixes them and
  nothing else in the module needs to change.
- **Hand labels are not perfect ground truth.** Several disagreements are
  genuine ambiguity — a foundation sketch of a test pit labelled as the pit's
  log on one page and as a photograph on the next.
- Roles are NOT read from PDF structure tags, bookmarks or Azure paragraph
  roles, none of which the corpus carries usefully.

### What the report says about itself (2026-09-16)

`document_outline(doc)` returns the report's own account of its contents, and
`page_ledger(doc, roles)` returns one line per page. Both exist because a
model-based review pass is going to sit on top of these rules, and it should
read what the report PRINTS about itself before it reads any of the report.

The outline carries:

- **contents entries** from the table of contents, each with its title, the
  page number as the report WROTE it ("12", "A-3", "iv") and the PDF page the
  title was matched to;
- **the lists of figures, tables and appendices** as entries with their
  number, title and printed page;
- **every divider page** with its own text and its appendix letter;
- **the caption** of each figure-kind page, when the page prints one ("Figure
  3 - Site Plan");
- **the narrative's section headings** in order, with the page.

Read from the pages, never inferred. A line becomes an entry when it carries
a title and, where the list gives one, a trailing page number behind a dotted
leader or a run of spaces; the current list heading decides an entry's kind
where the entry does not name itself. An entry is placed on a page only when
exactly one divider, caption or heading matches it, and when both sides print
a number the numbers must agree. **An entry that cannot be placed carries
`page = None`** — a reader can then go and look, which is a better answer
than a page index that is probably wrong. The synthetic fixture lists a
figure the document does not contain, precisely so that the unplaced case is
pinned by a test.

**Captions on pages that are not figures, for a host that asks (PL-09).**
By default a caption is read only on a figure-kind page, so a table's
caption printed over the table (on a page labelled as a table or the
narrative) is not read, and every entry of a list of tables stays
`page = None`. `document_outline(doc, captions_on_every_page=True)` (and
`outline_from(..., captions_on_every_page=True)`) also reads, on every page
that is not a divider, a figure-kind page or a contents or list page, each
line set apart as a caption: "Figure", "Fig", "Plate" or "Table" and a
number, then a separator ("Table 3: ...", "TABLE 3 - ..."), or a title
opening with a capital ("Table 3 Summary of Test Results"), or nothing and
the title on the next line; at most 14 words of title, and no trailing page
number (a list entry). "Table 3 summarizes the results" is a sentence and
is not read. With the switch a table entry is placed only on a table's
caption and a figure entry never on one. A figure page is read as without
it, and a report whose captions are all on figure pages gives the same
outline either way (tested). Off by default: the outline a host gets today
is unchanged.

The ledger is one line of about 150 characters per page:

```
p007 mixed  boring_log  0.90 [page-title] "LOG OF BORING" hdr="..." pp=1/3
     seg=4 chars=550 text_ok=Y di=N item_4
```

page, kind, role, confidence, **the rule that fired**, heading, running
header, printed page number, segment, text characters, whether the text layer
is reliable, whether Azure Document Intelligence supplied the text, and the
work item. A 729-page report is about 100 kB of it, which is the cheapest
way to take a long document in before opening anything.

The rule tag matters as much as the role. `[page-title]` means the page named
itself; `[tab-declares]` means the page said nothing and took its role from
the appendix tab above it, and carries a deliberately lower confidence
(`INHERITED_CONFIDENCE`) for that reason. A tab is right about most of its
appendix and wrong about the summary table, the legend and the stray
calculation bound into it, so a reviewer wants to see which rows are the tab
talking and which are the page talking.

## Log grid (2026-09-17)

A boring log is a coordinate system. Down one narrow band of the page runs a
depth ruler — a few numbers, evenly spaced, that fix a linear map from y to
depth. Across the top sits a row of column headers, usually turned on their
side to fit. Everything else on the page is a value that means whatever its
column says it means, at whatever depth its y says it is. `log_grid(doc,
pages)` reads that geometry and hands back the grid.

It reads ONE log: the pages of one boring or test pit, its "Page 2 of 3"
continuation sheets included, which is what `document_roles`' work items
already group. Depths are joined across those sheets in page order.

**No templates.** There is no list of firms and no list of log formats. Every
fact comes off the page: the ruling lines the form is drawn with, the text
lines with their boxes and reading direction, and a small multilingual
vocabulary mapping a printed header onto a canonical column name. Six real
templates from six firms, in feet and in metres, read the same way, and the
seventh will too or will say why not.

**Output is data with boxes, never a claim.** A blow record comes back as the
string `"5-9-12"` and an N value as `"N=21"`; the numbers inside them are
extracted (`(5.0, 9.0, 12.0)`) and nothing else is done to them. Naming the
column and fixing the depth is the whole job. What a value MEANS — that the
second and third drives make the N value, that `50/3"` is refusal — is the
reader's, and it needs the page image for the symbols anyway.

### The five steps

0. **Rules, joined.** A form's lines are very often not single strokes: the
   line under a header row is drawn once per stretch between the columns it
   has to skip, so on one corpus template it arrives as four collinear pieces
   with a 14 pt gap where a narrow column's tick marks live. Measured stroke
   by stroke, NO piece crosses the form and the page appears to have no line
   under its header at all; every column on three such sheets came back
   unnamed for that reason. So collinear pieces sharing a coordinate and
   leaving a gap no wider than one narrow column are joined first, and every
   length this module measures — does it cross the form, does it cross the
   description column, is it long enough to be a column edge — is a length of
   the RUN and not of the stroke.
1. **Column edges.** Vertical rules running at least `MIN_COLUMN_EDGE_FRAC`
   (0.30) of the page height, merged where they are drawn twice. The
   outermost columns are bounded on one side by the form's BORDER rather than
   by a column edge, and on several templates that border is drawn as a
   horizontal rule; so the widest rule crossing the ruled area sets the
   form's width, and the first and last columns are not lost — which matters,
   because on two of the six corpus templates the depth ruler itself is the
   first column.
2. **The header band.** The runs that cross the whole form are its top
   border, the line under the header band and its foot. Which is which is
   settled by trying each candidate in the top half and keeping the one whose
   band NAMES the most columns. Looking for the first number instead would be
   led astray by the axis labels of a plotted column, which are printed in
   the header band and are numbers; picking the first full-width rule would
   be led astray by a page frame, a title block or a groundwater table drawn
   above the header.
3. **The ruler.** Every column's lone numbers are fitted to a line — signed
   numbers, because a leading dash is a minus and a column of elevations
   below datum reads "-2.5, -4.0, -5.5". Dropping the sign turned that column
   into a rising series and let it be read as the depth scale. The
   longest monotone run is used rather than demanding that every number in
   the band rise, because an optical read puts a stray digit in the band and
   would otherwise throw a nineteen-tick ruler away for one stray. What wins
   is a column the form CALLS depth, whose steps are EVEN, and which has
   MANY ticks — in that order of weight, and the header dominates the other
   two together, because the columns that fit a straight line without being
   the scale are many and several of them carry more ticks than the ruler
   does. The tie the later two exist to break is
   a real one: a column of layer-contact depths is called depth too and fits
   the same straight line, but it steps unevenly and its labels are set
   against the contacts rather than centred on their own ticks, so reading it
   as the ruler costs about a fifth of a metre. Value falling with y is an
   elevation scale, and is only claimed where a header says elevation —
   dry unit weight down a stiffening profile fits beautifully otherwise.
4. **Cells.** Every remaining line goes to the column its centre stands in,
   at the depth of its box centre, with the depth range its box covers. A
   line reading diagonally is a watermark or a stamp and is left out (a DRAFT
   across a whole appendix sits at 45 degrees; optical text is never exactly
   straight, so the axis tolerance is 15 degrees).
5. **Layers and fields.** Below.

### Naming a column

The header is read first, against a vocabulary of about 270 phrases in
English, French and Spanish over 22 canonical names, including the headers
gINT's default template prints and that many firms ship unchanged ("Depth
Scale (m)", "Penetr. resist. BL/6in", "N-Value (Blows/ft)", "Recov. (in)",
"Sample Description"). A header can name SEVERAL: "ATTERBERG LIMITS LL-PL-PI"
is one x band carrying three values, and `Column.names` holds all three. A
header that matches nothing keeps its printed text and is named `other` — the
vocabulary is never forced.

**A header names itself first and qualifies itself afterwards**, so the match
that starts EARLIEST wins and, of two starting together, the longer one.
"Remarks (Drilling Fluid, Depth of Casing, Water Level)" is a remarks column
that mentions depth and a water level, not a depth column and not the
water-table strip; "Sample Description" is a description and not a sample;
"N-Value (Blows/ft)" is an N value that mentions blows, and holds both names
in that order. The vocabulary's own order is only the last tie-break.

Two refinements follow, and both are recorded in the column's evidence so a
reader can see which names came off the header and which off the ink:

- **A generic header is named by its values.** "FIELD TEST RESULTS" and
  "SAMPLING DATA" are generic on the page and specific in fact: they hold
  `5-9-12` and `N=6` and `REC=25cm, 56%`. Only a column whose header said
  nothing specific is refined this way — "ATTERBERG LIMITS LL-PL-PI" holds
  `42-21-21`, which has the shape of a blow record and is not one.
- **A column of sentences is a description column, whatever is written over
  it.** A description band is often unheaded: the only label above it belongs
  to the narrow strip of layer-contact depths printed inside its left margin.
  So a column with prose in it takes the name `description` and gives up any
  numeric name it had.

### What a page draws twice

Some forms draw a string twice at the same place to fake a bold weight. It is
one line on the page, and `planlens.document` now returns it once: the second
drawing is dropped in TEXT EXTRACTION, not here, because counting it twice
doubles the page's words, returns two search hits for one occurrence and
hands a reader "9 9 10 10" where the page reads 9, 10. Measured over a
PRIVATE 7,829-page corpus of 38 geotechnical reports, which is not in this
repository: 4,751 overprinted lines on 523 pages of at least twelve of them,
up to 2.5 per cent of a report's lines. The page map reports the count as
`n_overprinted_lines`. Nothing published here moved as a result — re-scoring
the page-role rules over the same 4,147 hand-labelled pages afterwards
returned every rate identical, held-out accuracy 0.880 included.

For a depth ruler it was fatal rather than untidy: "5, 5, 10, 10, 15, 15" has
no strictly rising run of three in it, so the scale was refused outright and
the whole sheet came back with no depths. The fitter now collapses ticks that
share a value and a y as well, so a doubled scale reads like a single one
even if a duplicate reaches it another way.

### Layers

A layer opens at a boundary, and a boundary is one of four things:

- a **stratum rule** across the description column — but not an UNDERLINE,
  which on gINT and its imitators sits under the bold layer name at the head
  of each layer and is just as wide. An underline is told from a stratum line
  by sitting in the window around a text line's own foot and running under
  most of that text.
- a **depth tick** printed in a depth column other than the ruler, or in the
  description column's own left margin. Its printed value is EXACT, so the
  depth comes from the number and the y from where the ruler puts that
  number — not from where the label happened to fit, which on a thin layer is
  several points out.
- a **change of classification symbol**, where the form has its own symbol
  column AND that column is proved to be top-aligned first. Some templates
  print the symbol against the top of its layer; others centre it in the
  band, where reading it as a contact would put every boundary in the middle
  of a layer. The column is calibrated against the contacts already known
  from rules and ticks, and used only if it passes.
- the **top of the body**, which opens the first layer of the first sheet.

Each description line then goes to the last boundary at or above it, by the
top of its box — a layer's first line starts at its contact, and on a thin
layer the line is taller than the band it belongs to, so its centre is not
where it belongs. A boundary a new sheet opens that catches no description is
the sheet break and not a layer, and the layer above simply continues through
it.

### Samples (2026-10-14)

Many logs print no sample depth as a number. Each sample is a BOX in the
sample columns (number, type, recovery, blows), drawn against the depth
scale, and its top and foot are exact in the drawing. A field session lost 54
of 60 SPT records because the grid placed every row but said nothing about
the boxes, and the reader would not take a depth off the drawn scale.
`LogGrid.samples` now reads them:

- **The lines.** The sample columns are those whose header names them FIRST
  (a plotted "SPT N VALUE PL MC LL" column names blows only after the N it
  plots). A line is one of the boxes' own lines when it crosses neither the
  description nor the depth scale, is no dash, and either crosses every
  sample column of its group (it may run on across the laboratory columns)
  or crosses some and stays inside the group (some forms close a box under
  the recovery and blows only). A line that starts part way across the
  sample columns and runs out of them (a water line drawn from the recovery
  column to the remarks) would cut a box in two and is not taken.
- **Pieces, not runs.** The line is read from the pieces as drawn, joined
  only where they nearly meet: a stratum contact drawn up to the description
  column's edge and a box's line starting a column further on are two
  lines. Dashes (a dashed depth grid, a dashed water line: short pieces with
  small gaps) are taken out first. Each line sits at the y of its longest
  piece, so a symbol's ladder of rungs a couple of points away cannot pull
  it off.
- **Contacts drawn on through the samples.** A contact that crosses the
  description and the whole group of sample columns and stops at the
  group's far edge trims the empty paper off a box (a sample that starts at
  the contact), and never cuts through what a box prints.
- **A box is a sample** when the sample columns print something inside it;
  an empty box is the gap between two samples. Its depths are its two lines
  read through the page's ruler (or, on a scan, its fitted scale), with the
  +/- of that reading: the ruler's residual and half a line weight on a
  vector page, the scale's and the line's own on a scan. A box ending at
  the sheet's top or foot says so (`ends`), and a box cut by a sheet break
  is joined when its number is printed on one side only. A sample number
  printed in two lines that straddles a line drawn under the recovery and
  blows only is one number.
- **When it reads none.** A form that draws no box (a sample's values set at
  its depth, a dashed depth grid only) gives no samples rather than wrong
  ones, and so does a scan whose headers have no text: its sample columns
  cannot be named.

### Fields

The key-value pairs printed outside the body, in three shapes and only three:

- `Contract Number: 22230051.000` — split on the colon, more than once when
  the line carries more than one pair (`Dates Started: … Finished: …`).
- `Ground Surface Elevation:` with the value beside it, or under it at the
  same left margin when there was no room beside. Beside is tried first and
  capped at 70 pt, because the nearest unrelated text on a crowded form
  footer was 134 pt away and had been read as the value before the cap.
- `DRILLING METHOD` with no colon at all, and the method beside it. Pairing
  any two neighbouring lines would turn a log into nonsense, so only a line
  that IS one of the known field names, exactly, is read this way.

Plus the two facts a log states as sentences rather than as fields: its own
number ("BORING LOG NO. B-1"), and its groundwater ("Groundwater encountered
at 24 ft", and equally "Groundwater not encountered", which carries no number
at all).

A key the vocabulary does not know keeps the words the page printed.

### What it says when it cannot

`LogGrid.warnings` carries everything withheld, and a caller is meant to read
them before using anything:

- **no ruler** — `no depth ruler was found`. Either no column holds three or
  more numbers on a straight line, or the page laid out no columns to search
  in the first place; the wording is the same either way, because a caller
  asking whether it may trust a depth should not have to know which happened.
  The cells are still placed in whatever columns there were; every depth is
  `None`. This is the case the module exists to refuse, and one of the fifteen
  measured logs is a tabular list of borings where refusing IS the answer.
- **no ruled columns** — a scanned page draws no vector rules, so the columns
  come from the header labels alone and their x bands are approximate.
- **optical text** — read by Azure Document Intelligence or OCR, so boxes and
  edges are softer. The layer-binding slack widens with the line height on
  such a page, because DI's boxes wander by a quarter of a line.
- **two rulers disagreeing**, **a page stored rotated**, **diagonal text
  left out**, **the depth unit not stated** (in which case it is read off
  depths written into the log's own text, and said so), and **sheets of one
  log drawn at different scales**.

### Measured (2026-09-17)

Fifteen logs from fifteen reports of a PRIVATE corpus that is not in this
repository, hand-transcribed from the rendered pages into a private ledger:
the layers, the samples with their drives and N values, the index properties
and the header fields. Six were OPEN during development and the rules were
tuned on them; nine were scored BLIND. Tolerances: 0.15 m on a sample or
index value, 0.30 m on a layer top, depths compared in metres whatever the
log prints.

| | open six | blind nine |
|---|---|---|
| ruler right (read at the page's own scale, or correctly refused) | 6/6 | 9/9 |
| ruler WRONG (a scale claimed that reads the page elsewhere) | 0 | 0 |
| unit right | 6/6 | 6/8 |
| blow records and N values | 57/57 | 50/50 |
| layer tops | 34/34 | 22/26 |
| index values (w, dry unit weight, LL/PL/PI, fines, q_u, RQD, pocket pen) | 35/36 | 8/17 |
| header fields | 63/68 | 33/54 |

The ruler is scored three ways and not two, because a ruler fitted to the
wrong column is worse than no ruler at all: no ruler withholds every depth,
while a wrong one hands back a page of confident numbers. On the fifteen
logs there is no wrong ruler and no sheet without one that should have one:
the only refusal is the tabular list that has no scale to find.

**The blind column is the forecast; the open column is not.** Read the second
one and discount it slightly further: one of the nine blind logs is the
scanned page the optical path was built against before the split was drawn,
so call it eight and a half.

What the blind column contains, from the warnings and the truth alone —
the pages themselves were not opened:

- **A tabular list of three borings with no depth scale on it anywhere.** The
  right answer is to find no ruler and say so, which is what happens; its ten
  layers and one sample are recorded in the ledger as not scored by depth
  rather than counted as misses. It is the one row where a pass means a
  refusal.
- **Index values at 8 of 17.** The blow records and the layers on those same
  sheets are right, so the depths are; what is missing is the index
  properties, which on several templates are printed in a plotted column
  against an axis of their own rather than as cells in a named column.
- **Two sheets whose depth unit is stated nowhere**, on the page or in its
  own text. Their depths come back in whatever the ruler prints, and the
  module says so.
- **Two sheets the truth says sample nothing**, on which the grid put no
  numeric cell in a blow-count column at all. That is the one clean precision
  number on the scorecard.
- **One log scoring zero on samples and layers** with its ruler found and its
  unit right, which is the most interesting failure on the sheet and is
  likewise unexamined.

The unmatched-cell count in the ledger is a precision PROXY and not a
precision: the grid emits every text line on the page, and the hand truth
states only samples, layers, index values and fields, so a description line,
an elevation, a date and a ruler tick all count as unmatched by
construction.

## Plan locations (2026-10-20, BACKLOG PL-25)

A field session located explorations from label positions read off vision
prose, in four frames: a median 8.8 pt (4.7 m at 1:1500) off the symbol
centres the PDF holds exactly, most of them on the label beside the symbol.
Its grid was a rotation written by hand from the north arrow in the page
frame, whose y runs down: the mirror image, every easting with the wrong
sign. `planlocation.py` makes both steps code.

**Symbols** (`find_plan_symbols`, tool `plan_symbols`). The page's own paths
are split into sub-paths; a closed ring is a circle (round to 8%, square box,
four or more curves or eight or more vertices), a square, a diamond or a
triangle (its centroid, not its box centre). Shapes drawn at one centre are
one symbol: two straight lines through the centre at more than 60 degrees
make it `-cross`; a small filled concentric circle makes it `-dot`; the same
outline drawn twice (a fill and a stroke) is one shape. Sizes are the width
across, 3 to 36 pt by default, so a tank or a road bend is not a symbol.
Labels are words matching an exploration-ID pattern (B-1, BH-2, TP-1, CPT-3A
...), from the text layer and from hidden CAD text. Pairing is one label per
symbol, the closest gaps (symbol edge to label box) first, within three
symbol widths (at least 20 pt). The pairing's confidence falls with the gap
and with a competitor nearly as close (named in `alternative`). `styles`
counts type + fill + size, which is how a plan tells its programs apart; the
model says which program each is. A label on two symbols, symbols with no
label and labels with no symbol are reported.

Measured on the field session's real site plan (257,000 paths, 331,000
segments): the 53 boring symbols in their four sizes (12.6 pt x 10, 10.2 x
21, 9.5 x 4, 9.0 x 18, as the trace review counted them), 8 s for the page.
Testing every symbol against every segment took 473 s; segments too short or
too long to cross a symbol are dropped first and the rest bucketed round each
symbol. The sheet's IDs are drawn as strokes, so no label pairs and the
result says so: the model reads the IDs by looking and matches them to the
centres. The same sheet drew 2,290 small filled triangles (arrowheads) in
368 styles; the tool lists 24 styles taken in turn from each shape and
counts the rest per shape, so the borings' styles are not crowded out.

**Grid** (`fit_plan_grid`, `grid_from_north`, tool `plan_grid`). A
similarity — one scale, one rotation, a shift — fitted by least squares in
complex numbers, `E + iN = a (x - i y) + b`: the `-y` makes it right-handed
in the y-down frame, so east is 90 degrees clockwise from north as viewed,
and `check()` prints that rule with both azimuths. The mirror image
`a (x + i y) + b` is fitted too. Two controls, or controls in a line, fit
both equally, so handedness is then ASSUMED (right) and said so. Three or
more controls off a line test it: when the right-handed fit misses by more
than three times the mirror's rms (and more than 0.2% of the controls'
spread), the controls are mirrored — easting and northing swapped, or a y
read growing down — and the fit is refused (`on_mirror="refuse"`, default)
with both fits' residuals, or returned flagged `LEFT (mirrored)` with a
warning (`on_mirror="warn"`). Example, the fixture's six grid intersections
with E and N swapped: right-handed rms 85.3 m, mirror rms 0.0 — refused. A
stated scale is checked against the fitted one (2%). `grid_from_north` takes
the arrow's tail and head, a scale and an origin, and is right-handed by
construction. `check_plan_points` flags written points that sit on a label
rather than its symbol, two names at one point, and a point on another
label's symbol — the two faults the trace review found in the session's file.

Not built: finding the control points themselves (grid lines and coordinate
labels are read by the model and passed in); a leader drawn from a label to
its symbol; an affine fit for a distorted scan.

## Sheet index and cross-references (0.16.0; app BACKLOG PL-37, DR-07)

A reviewer names a sheet by its number; a PDF knows page indexes, and most
sets carry no page labels. `sheets.py` reads the title block, for the whole
set at once. `structure.py`'s `printed_numbers` (a page's `sheet` on the
page map) read only the top and bottom 8 % of a page, so it missed a number
in a title block down the right edge and returned "3 of 24" as the sheet
where a footer printed the count. Since the PL-37 repair it reads one page
by this index's own rules for a sheet no slot covers
(`sheets.page_sheet_number`: the label, then on a sheet the size; the slot
needs the set), on a sheet in the title-block bands and the header band
(elsewhere in the header and footer bands, as before), and keeps a
count apart (`sheet_count`). The index stays the better reading of a set:
its slot finds numbers that carry no label.

**The page map follows the index once it is made (PL-41).** Read alone, a
page takes a labelled number anywhere in its title-block area, so a
reference-drawings table listing "DWG NO." over C-101 on a sheet whose
title block prints S-201A, unlabelled, in the corner gave the page map
C-101; the index, reading the set, finds S-201A by its place.
`Document.sheet_index()`, the first time it is made, gives every page it
numbered from the title block (slot, second slot, label or size) its
number on the page map (`Document._sheets_from_index`); where the page's
own reading was another number, that is kept as
`evidence["sheet_read_alone"]` (shown by `document_page_map` with
`with_evidence`), and the drawing segments' titles and `sheets` are read
again. A number the index took from the PDF's page label changes nothing:
it is the file's word, not a reading of the sheet, and the row carries
the label already. A page the index gave no number keeps its own reading
(a number printed only in the header band, which the index does not
read). The page map never makes the index; only a host that asked for the
sheet tools does (`open_document` brings it), so without them every
result is as before. Checked on made-up documents only: 22 of them (the
PL-41 set, the 20 fixture sets, the synthetic submittal) give the same
bytes as 0.16.0 without the sheet tools, and with them only the PL-41 set
changes. A toolkit shared by hosts that did and did not ask holds one
`Document` per file, so once one host has made the index, the other's
page map follows it too.

**The number.** Nothing knows a layout. `sheet_index(doc)` collects every
piece of text shaped like a sheet number (`A-101`, `S-201A`, `A5.01`,
`C1.1`, `10.31A`, `G001`) in the right 32 % and the bottom 24 % of each
sheet, then:

1. *The slot.* Pieces at the same place from sheet to sheet are grouped. A
   group covering at least half the sheets (three or more), with a
   different value on at least 80 % of them, is a slot; the best one (cover,
   distinct values, a label beside it, lettering size) gives each sheet its
   number. The project number is the same on every sheet, so it never
   qualifies; a callout's sheet number is at a different place on every
   sheet, so it never forms a group. Sheets of one page size are grouped
   together. Only a piece that is a whole line of its own, or follows a
   number label, takes part: "SEE A-302" in a note in the band does not.
   The sheets the slot leaves are searched again for a slot of their own
   (a consultant's title block bound into the set): every value must have
   the shape of the first slot's numbers (`number_shape`: a key plan's
   "C1", "C2" beside a set numbered "A-101" are not sheet numbers) and none
   may be a number another sheet holds. Its rows' `how` is "slot of a
   second title-block layout", trusted less than the first slot.
2. *The label*, for a sheet no slot covers and for a document of one or
   two sheets: a piece after "SHEET NO." / "DWG NO." / "SHEET #" /
   "DRAWING NUMBER", in the direction the lettering reads (lettering turned
   to read up or down the sheet is turned back first). The label counts
   only as a title block prints one: a line of three words or fewer, or
   the start of a line. On the label's line the number must come straight
   after it; in the cell to its right or under it the label must be alone.
   "1. REFER TO DWG NO. S-201 FOR TYPICAL DETAILS" is a note, and its
   number is not the sheet's.
3. *The size*, with no label: a piece standing alone in the lower right
   corner whose lettering is at least twice the median of the band's other
   lines (the lines holding the piece's own text left out, so a sheet with
   little else on it is still read), with no other number near its size.
4. *The page label*, where the title block gave nothing (a scan, a number
   drawn as lines): a PDF page label that begins with a sheet number. The
   row's `how` says so and its confidence is lower; the label is the file's
   word, not a reading of the sheet. A label never replaces a number read
   from the title block.

Nothing else gives a sheet its number. A view title names a sheet, and so
does a callout with a word beside it ("TYP.", "SIM."); reading either as
the sheet's own renamed sheets in review, so neither is.

"SHEET 3 OF 24" and a bare "3 of 24" are blanked before the search and
returned as the row's `count`. A number after PAGE, PG, FIG., FIGURE,
TABLE, SECTION or APPENDIX (with "NO." or "#" between or not) is not a
sheet number: an 11 x 17 report's "Page 1.1" footers are not sheets. A
sheet with no text layer, or whose text layer is unreliable, is a row with
`reason` and no number (`readable` is False). A number read on two
pages is one note, whatever the count: the number and its pages for one;
"every sheet number in this document is read on two pages ... the document
may hold the set twice over" for a set bound in twice; otherwise the count
and the first few. `SheetIndex.duplicates()` lists them. A page is a sheet
when the page map calls it a drawing sheet or it is 11 x 17 in or larger.

**The title** is the text beside or under "TITLE" / "SHEET TITLE" /
"DRAWING TITLE" where there is such a label, else the largest lettering
that is this sheet's own (not on 60 % of the sheets) inside the title
block; the title block is taken as the box round the wording the set prints
at the same place on every sheet, so a view's title lower down the drawing
is not mistaken for the sheet's. Wrapped lines are joined. A single sheet
gets a title only from a label: nothing else tells its title from the
project's name. **The revision** is the highest mark under a "REVISIONS" /
"REV" heading (numbers above letters), with the rest of its row as a note.

**Callouts.** `cross_references(doc)` works from the same text. A bubble is
a piece of text that is a sheet number and nothing else, of the shape of
one of the set's own numbers, with a view number or letter (`7`, `A`,
`AA`, `A1`) centred just above it in the direction the lettering reads,
lettered at least 0.9 times as large as the sheet number (a small tag over
larger lettering is something else); a row of a list of sheet numbers (a
cover's index) is not one. A bubble naming the sheet it is on, with
wording to its right on its level (in its reading frame), is a view's
title mark, and that wording is the view's title; the views found that way
are what a callout to the sheet is checked against. A bubble naming its own
sheet with no title is a callout to that sheet. Every other upright bubble,
and every "view/sheet" on one line ("W/ S-201" is "with"), is a callout. A
view number standing alone with words beside it (a mark holding the view
number only, one whose sheet half was not read, or as much a keynote or a
note's number) is kept for its sheet (`CrossReferences.unread_marks`).

Each callout's status is a fact about this file; the agent reading the
result judges what it means. Its sheet not in the index: `cannot_tell` if
any number is read on two pages (one of them may be the missing sheet), or
if a sheet that could not be indexed could be it. One with no usable text
always could; a readable one could if, and only if, the called number
appears in its page's text with every space taken out, compared without
case: a sheet prints its own number, so a page that prints it nowhere is
not that sheet, and lettering spaced wide ("A - 6 0 1") or in two pieces is
still found. The `why` names the pages to view. Otherwise
`not_in_document`: no sheet with that number was read in this file, with
how many sheets it holds and, where true, that it holds none of that
discipline (letters before the first digit, or the series before the dot).
Where sheets could not be indexed, the reason says only that their TEXT
does not hold the number, names their pages (ranges, the first few, "and N
more") and says to view their title blocks if a number is drawn as lines:
such a sheet is in the file, and the code cannot see its number. The code
cannot know whether a file is the whole set, so this is a finding
only if it is; in a file that is part of a set it is expected, and the
result's note says so.

Its sheet in the index: `cannot_tell` if the number is read on two pages,
the sheet has no text layer, or no view mark was recognised on it. A view
not among the recognised marks is `cannot_tell` only if a view number
standing alone with words beside it reads as that view on the sheet ("a 7
with words beside it is on A-501 and was not read as a view title: view
it"); otherwise `unresolved` ("view marks recognised on A-501: 1 to 6; none
for 7"). `resolved` otherwise. Results list `unresolved`,
`not_in_document`, `cannot_tell`, `resolved` in that order, and carry the
hint to view a flagged callout and the sheet it names before commenting
whenever a row of the first three is shown. A review comment sent to a
design team on a wrong `unresolved` costs the reviewer more than a callout
left to look at, which is why `unresolved` is kept to what the text shows.

**The scale (`SheetRow.scale`, `scale_how`; PL-37).** The scale the title
block prints, as printed, and how it was read. It is the value of a scale
label ("SCALE", "SCALE:", "DWG SCALE") inside the title block: on the
label's line (`scale_how`: "after the title block's scale label") or alone
in the cell beside or under it ("in the cell by the title block's scale
label"). A value is a ratio or an equation that `scale.parse_ratio` reads
(the reader the measuring tools use for a stored or a printed scale), or
the words AS NOTED, AS SHOWN, AS INDICATED, VARIES, NONE, NO SCALE, N/A,
NTS, NOT TO SCALE; anything else gives no scale. The title block is
`_block_box` (the wording the set prints at the same place on every
sheet), cut to the band that holds most of that wording, the right one or
the bottom one, so a view title's scale out on the sheet is never taken.
With no title block shown (one or two sheets) no scale is given: a label
in the sheet's corner may be a detail's. Lines inside the revision block
are not looked at. Two labels with different values give none. The tool's rows show
`scale` and `scale_from`, and where a row has a scale the result's note
says what they are: the scale the sheet's own title block prints, as
printed, never a view's, and where in the title block it was read. A view (a key
plan) the set repeats at one place inside the title block's own band
prints a fixed scale line; where that line stands beside a sheet's own
scale on several sheets (two, and a quarter of the set) it is left out on
every sheet. Limits: where no sheet's block prints a scale of its own,
that view's line cannot be told from a block that prints one scale on
every sheet, and is given; a scale followed by a
paper size ("1:100 @ A1") and two scales in one cell ("H 1:100 V 1:10")
are not read; a sheet with no text layer has no scale. Checked on made-up
sheets only (`tests/test_b15_pl37_sheet_scale.py`,
`tests/test_rv_b15_pl37_sheet_scale.py`).

**The tools** (`sheet_index`, `check_cross_references`) are in
`SHEET_TOOL_SPECS`, apart from `TOOL_SPECS`, and a toolkit serves them only
with `sheet_tools=True`. Both apps bind to the published lists, so a new
tool in them would have changed every host's surface on upgrade.
`sheet_index` marks a row whose number did not come from the slot (`from`:
"label", "large lettering", "second title block", "page label") and a
number read on two pages (`duplicate: true`), and its `note` explains only
the marks that occur. The sheets not indexed are grouped by reason with
page ranges (a scattered list is cut, with `more_sheets`); groups and notes
get a share of the limit, and what does not fit is counted
(`not_indexed_left_out`, `notes_left_out`), so the result fits any limit
and the rows page on.

**Sheet numbers as addresses** (0.17.0, app BACKLOG PL-37;
`planlens/tools/sheet_addresses.py`). With the sheet tools served, every
toolkit tool that takes `pages` also takes `sheets` ("S-201" or
"S-201, A-101", or a list), and every one that takes `page` also takes
`sheet`; `page` is then not required where `sheet` may stand for it. The
toolkit turns them into the pages the index reads those numbers on before
the tool runs, and the result says which (`sheet_pages`: sheet and page,
added only while it fits the limit). The rule is the index's own
`normalize_number`: case and spaces aside, the number must be the number
read. Refused, with words, never guessed: a number the index does not hold
(the refusal lists the numbers it holds, says how many sheets were not
indexed and where, and names a number of the same letters and digits
printed otherwise, "S201 -> S-201", without taking it); a number read on
more than one page (its pages, both ways of counting); any number at all
where the index holds none (a set of scans); `pages` given beside it that
names other pages; and two numbers in `sheet`. A toolkit without the sheet
tools is specified and answers byte for byte as before: no such argument
in its specs, and a call that gives one is refused as an unknown argument.
In the host layer the calling host decides, as for the sheet tools
themselves (`sheets_at_open`); `find_like` there takes no sheet number (it
reads an attachment's bytes, with no handle whose index could say where a
sheet is), nor does a markup's `page` in `annotate_document`.

**What it does not do, and where it will be wrong.**
- It has been run only on made-up sheets (planlens' fixture and the app's
  coordination set). No figure here says how it does on real drawing sets.
- Text only. A sheet with no text layer has no number (but for a page
  label) and none of its callouts are found; lettering drawn as lines is
  the same. The result says how many sheets that was.
- A sheet number with no letter and no decimal part ("3", "101") is not
  recognised as one.
- A file that holds the set twice gets no verdicts: every number is read
  on two pages, so every callout is `cannot_tell`.
- A sheet whose view titles are in a style the code does not read (no
  bubble naming the sheet with words beside it) has no recognised views,
  so every callout to it is `cannot_tell`.
- A view mark with no text beside it (a bubble with no title, a mark drawn
  as lines) is not seen: where the sheet's other views were recognised, a
  callout to it is `unresolved`. An untitled bubble naming its own sheet
  is read as a callout to that sheet.
- Tags shaped like the sheet numbers of a discipline that is in the file
  can still pair as callouts: a small number over larger lettering is
  refused, one lettered as large is not. In a set numbered `10.31` a
  dimension of that shape is the same: a "2" over "12.50" is a callout to
  sheet 12.50, `not_in_document` unless a sheet 12.50 is there.
- A keynote or a note's number with its words beside it, numbered like the
  called view, makes that one callout `cannot_tell`: a keynote list is not
  told from a view title, and the `why` says what was seen.
- A readable sheet that could not be indexed and prints the called number
  anywhere (a cover's drawing index, a note, a callout drawn on it) makes
  a callout to that number `cannot_tell`.
- A sheet in the file whose number is not in its text (drawn as lines), or
  that its label, corner lettering or PDF page label numbers wrongly,
  makes callouts to its real number `not_in_document`. For one that could
  not be indexed the reason names its page.
- A callout drawn on its own sheet with a word of three letters or more
  beside it ("TYP.", "SIM") is read as that sheet's view mark, so a broken
  callout to that view number on that sheet comes out `resolved`.
- Turned callouts (lettering reading up or down the sheet) are not read;
  turned view marks with a title are.
- A sheet whose title block prints no number is not numbered from anything
  else, so a set whose title blocks print none has no callouts here.
- Titles and revision blocks lettered up the sheet: the title's first line
  is read, wrapped lines are not joined, and a turned revision block is
  not read.
- A callout whose sheet half reads "-" (the same sheet) is not a callout
  here. Whether a detail suits the place it is called from is not
  attempted.

## Schedules and the marks on the sheets (0.16.0, app BACKLOG PL-42; three limits settled and one narrowed in PL-43, 0.17.0)

**Why.** A schedule (doors, windows, equipment, panels, footings) lists
marks; the plans draw them. A mark drawn with no row, or a row drawn
nowhere, is a coordination error a reviewer is paid to find, and it is a
whole-set question: the row is on one sheet, the mark on another. An
agent that reviews a large set on separate helpers, one reading the plans
and another the schedules, holds the two sides in different contexts and
cannot compare them, however well each reads its own sheets. So the
comparison is made in code, from the text layer, over every sheet, and the
agent is handed both sides with each item's place.

**What a schedule is.** Nothing knows a schedule's name or its marks in
advance. On each readable sheet (upright lines only) a table is anchored by
a heading that says it holds marks (`MARK_HEADING`: MARK, TAG, NO.,
NUMBER, ID, #, with up to two words before it: "DOOR NO.", "EQUIP. TAG"),
or by the header row under a title with the word SCHEDULE. The header row
is the pieces level with the anchor in like lettering, cut at a gap much
wider than the others (drawing text on its line). The mark column is the
pieces under the anchor's span, read down while the lettering keeps its
size (within a fifth) and the cells their spacing (no step over about twice
the rows'); its values must be mostly different (a column of repeated
values is a property, not marks). A cell that is one mark is a row; a cell
holding several marks of the column's forms ("EF-3, EF-4", "W-1 THRU W-3")
gives each; a cell of words (a sub-heading, "SECOND FLOOR") is passed over;
a cell with figures and no mark of the column's forms is passed over and
kept as not read (`cells_not_read`). A sheet number of the set, a callout
bubble or a mark of one or two characters after longer ones ends the
column: a view title printed under the table is not a row. A table is a schedule if it has a SCHEDULE title
and two headings, or no such title, a mark heading, three headings or
more, two rows or more, and no title naming a legend, keynote list, key,
notes, revisions, issues, abbreviations, symbols, an index, a drawing list
or a sheet list, above it or below it (a Revit legend view titled under
the table). A title is looked for above the headings past a row of group
headings, and below the last row past a view-title bubble. A header row at
the same place on most sheets, or an untitled mark heading at one place on
three sheets or more (a consultant's revision table), is the title
block's, and a table whose marks are mostly the set's own sheet numbers is
a drawing index; neither is a schedule. A title
repeated with CONTINUED, or an untitled table with the same headings,
joins the schedule it continues, so a schedule printed over two sheets is
one.

**The mark's form.** Each schedule's form is learnt from its own rows
(`mark_form`): letters before the digits are literal, a run of digits
matches a run of about its length, letters after the digits match any
letter. `W-1` gives `W-9` (W-4, W-12), `FCU-1-1` gives `FCU-9-9`, `LP-4A`
gives `LP-9A`, a plain `101` gives `999`. Marks of one or two characters,
all digits or all letters (`A`, `3`, `12`), are too common in a drawing's
text to look for as marks with no row, or to count found where drawn (a
grid letter reads the same); the result counts their rows as
`rows_not_looked_for`, and a row of one drawn alone on no sheet is
`cannot_tell` (PL-43).

**Where a mark is drawn.** A mark is drawn where a piece of text on a sheet
is that mark alone, outside every schedule, outside a callout bubble
(`Document.cross_references`), outside the title block's number and not
one of the set's sheet numbers. Lettering a CAD program keeps only as
hidden annotations ("AutoCAD SHX Text", its glyphs drawn as lines) is read
with the text, as planlens reads it elsewhere. A mark written inside a line
of words (a note) or inside a range ("DOORS 202 TO 205", "W-1 THRU W-6") is
not drawn, but it is named, which keeps a row out of `no_mark`.

**The four statuses, kept apart.**
- `no_row`: a mark drawn on a sheet fits a schedule's form and no schedule
  of that form has its row.
- `no_mark`: a row of a schedule titled SCHEDULE whose mark is drawn on no
  sheet and named nowhere, where at least half the schedule's rows are
  found in the sheets' text, every sheet's drawing is read, and, where its
  rows found are read only from hidden CAD text, every sheet that could
  show the mark carries such text (limit 1 below).
- `may_be_on_unread_sheet`: a row not found where some sheets' drawing is
  not read: no usable text, the drawing in an image (image cover of half
  the sheet or more), or no text outside the title block (fewer than 10
  characters there, hidden CAD text counted: the drawing is lettered as
  lines with nothing kept, `ScheduleMarks.unlettered`); and a mark with no
  row wherever there is such a sheet, beside the schedule's pages or away
  from them, since a part of the schedule could be printed there. The
  unread sheets are listed apart, with their pages; the others are in the
  notes.
- `cannot_tell`: the text does not settle it, with the reason in `why`.
  Among the reasons: a row of a table with no SCHEDULE title (it may be a
  list whose entries need not all be drawn); a row of a schedule fewer
  than half of whose rows are found in the sheets' text (its marks may be
  drawn as lines or in an image: absence is not established); a row of a
  schedule whose rows found are read only from hidden CAD text, where a
  sheet that could show it carries none (sheets plotted apart); a row of
  one or two characters drawn alone on no sheet; a plain number in a
  lettering borrowed from other sheets; a mark with no row where a cell of
  its schedule's mark column could not be read.
Each item carries its sheet, `page` (0-based) and `pdf_page` (1-based), the
schedule by its title and sheets, its box, and why.

**Plain numbers.** A door numbered 105 is drawn in a plan that also prints
room 105, dimension 1050 and detail 5. So a plain number counts as a mark
only in the lettering the schedule's other marks are drawn in on that
sheet (font, size, bold), and only on a sheet showing two or more of them.
The lettering is settled when one lettering holds two of the scheduled
marks, or when exactly one of several stands alone (a number with a word
just over or under it is a room's name and number); otherwise the sheet is
ambiguous and any plain-number item from it is `cannot_tell`. Where the
lettering was settled only by which one stands alone (doors numbered as
their rooms, in one lettering), an unlisted number in it is `cannot_tell`
too: a room numbered as its door, with no name over it, reads the same. On a settled
sheet one unlisted number in the marks' lettering is `no_row`; two or
three are `cannot_tell` each; more than three are one `cannot_tell` item
for the sheet, with a sample (dimensions or detail numbers share the
lettering). A row found only in a lettering unlike the schedule's other
marks on that sheet is `cannot_tell` (a room numbered as the door is).
On a sheet showing fewer than two of the schedule's marks the lettering is
borrowed (PL-43): where every sheet that settles it settles one lettering
and none leaves it open, a number of the form in that lettering, on a
sheet of the same discipline as those sheets (by the sheet number's
letters) and not contradicted by the one mark the sheet may show, is
`cannot_tell`, never `no_row`, with the same grouping (more than three:
one item for the sheet). The sheet itself does not confirm the lettering:
a floor whose doors the schedule leaves out and a sheet of dimensions in
the doors' lettering read the same. A number already told from a sheet
whose own marks settle the lettering is not told again from a sheet that
borrows it (a door with no row, tagged on its plan and alone on an
enlarged plan, is one item, from the plan): one mark, one item.

**Families.** Wall types, window marks and keynote tags can share a form
(`W-1`). Where three or more different marks of a form have no row and
they outnumber half the rows found, they are `cannot_tell`: something the
schedule does not list may share the form.

**In the toolkit.** `Document.schedule_marks()` (cached, with the sheet
index and the callouts it needs) returns a `ScheduleMarks`. The tool
`check_schedule_marks(handle, pages, status, offset)` is the third sheet
tool (`SHEET_TOOL_SPECS`, a toolkit with `sheet_tools=True`): counts, the
schedules (rows, forms, rows found), unread sheets grouped by reason, notes,
then the items paged by `next_offset`; under a small limit the notes, the
unread sheets' detail and the schedules give way before any item. And
`open_document` on such a toolkit brings `sheet_index` (page, pdf_page,
number, title of each sheet) and `schedule_marks` (counts, schedule names,
up to 12 items without their boxes), in at most three quarters of the room
left after the map, before the metadata and segments; each says which tool
gives the rest. A host layer sets per call whether the caller asked
(`sheets_at_open`), so a host that did not ask is answered byte for byte as
before, and a document with no drawing sheets brings nothing.

**Measured.** On made-up sets only: planlens' fixture
(`planlens.testing.schedule_set_fixtures`: every item its truth, with a
sheet scanned, and with no schedule) and the app's coordination sets (15
sheets: three planted errors found, nothing else said; 40 sheets: seven
planted errors in four schedules found, nothing else said; the 15 sheets
scanned: every sheet listed unread, nothing said of the marks). A review
of 2026-11-14 built four sets with what real sets hold and the fixture did
not (tags kept as hidden SHX text, a view title under a schedule, two marks
in one cell, a keynote list titled below, a consultant's revision table on
4 of 10 sheets, doors numbered as their rooms, a scanned sheet): the first
version said 17 definite false items there (21 counting a variant's
repeats); this one says none, and finds every planted item. On 8 dense
sheets of 4,000 text lines the check took 16 s and now takes 0.6 s (the
word over or under a number is looked up by bisection on the page's word
boxes, worked out once). No figure here says how it does on real drawing
sets. PL-43's three settled limits and the narrowed one are each shown
on a made-up set (`tests/test_schedules_limits.py`; the scan away from
the schedule in `tests/test_schedules_hard_cases.py`), each failing on
0.16.0, beside the sets where 0.16.0's `no_mark` rightly stays. planlens'
fixture's truth is unchanged, and so are the app's coordination sets'
(still the planted items only, after the review's fix of the borrowed
lettering: the door with no row tagged on A-101 and alone on the enlarged
plan A-401 is one `no_row`, from A-101).

**The four limits of 0.16.0: three settled, one narrowed (PL-43).** The
rule for each is the one the check already followed: never a definite
item where the text cannot settle it, and never a looser search that
finds new false marks.
1. *A few marks drawn as lines gave `no_mark`.* Narrowed, not settled.
   The text cannot tell a mark drawn as lines from one not drawn, so a
   definite `no_mark` stands only where the set gives no sign that a
   sheet's lettering is outside its text. Two signs are read. A sheet
   with no text outside its title block has its drawing lettered as lines
   (or not at all), so its marks are not read: it is taken as unread
   (`may_be_on_unread_sheet`, the sheet named), as an image sheet is;
   this is the common way a few marks are lines (one plan plotted with
   its lettering as strokes). And where a schedule's rows found are read
   only from hidden CAD text (lettering drawn as lines, with the hidden
   copy a CAD program keeps), the copy is there or not as each sheet was
   plotted. The rule: a row not found is `cannot_tell` where a read
   sheet that could show its mark carries no hidden CAD text while the
   sheets its rows are found on do (sheets plotted apart). A sheet could
   show the mark where its sheet number has the discipline letters of a
   sheet the schedule's rows are found on (the test a borrowed lettering
   uses, limit 4), or where no number is read for it, or for any of those
   sheets. A sheet carries hidden CAD text where it has any of the CAD
   program's hidden annotations, even ones that only repeat its text
   layer. The why names the sheets that carry none. Where every sheet
   that could show the mark carries hidden CAD text, the set was plotted
   whole with it, a mark drawn as lines there is read, and a row not
   found stays `no_mark`, as for a set lettered in a font. What it leaves:
   a tag drawn as lines with no hidden text of its own (exploded, or
   pasted as lines) on a sheet whose other marks are read, in a font or
   from their hidden text, is not seen, and its row is `no_mark` as in
   0.16.0 (see Not seen below).
2. *A part of a schedule on an unread page away from its other pages gave
   `no_row`.* A schedule can continue away from its other parts, and
   nothing in the text says an unread page holds none of it. A mark with
   no row is `may_be_on_unread_sheet` wherever a sheet's drawing is not
   read (no text, an image, or no text outside the title block); the why
   names those pages and says which sit beside the schedule's. One view of
   those pages settles every such item.
3. *Marks of one or two characters were never looked for.* A row's side
   can be looked at soundly: a row of one drawn alone on no sheet is
   `cannot_tell` (never `no_mark`: a found `A` may be a grid line, so the
   rows found do not show the tags are text). A short mark found does not
   count as found. The mark's side is not looked at: every grid letter,
   keynote and view number would be a mark with no row.
4. *Plain numbers were looked for only on sheets showing two of the
   schedule's marks.* On such a sheet the lettering is borrowed from the
   sheets that settle it (see Plain numbers), and what it finds is
   `cannot_tell` only: the sheet does not confirm the lettering.

**What it does not do, and where it will be wrong.**
- Text only (with hidden CAD text). A schedule drawn as lines or on a
  scan is not seen. Marks drawn as lines with no hidden text, or in an
  image, are not seen: their rows come back `cannot_tell` or
  `may_be_on_unread_sheet`, never `no_mark`, where the set shows it (fewer
  than half the rows found, an image sheet, a sheet with no text outside
  its title block, marks read from hidden CAD text while a sheet that
  could show them carries none). Not seen: in a set whose marks are set
  in a font and whose every sheet has text in its field, one tag drawn as
  lines (exploded, or pasted as lines), and a plan whose tags are lines
  while its notes are text; in a set whose every sheet of the marks'
  discipline carries hidden CAD text, one tag drawn as lines without its
  own; their rows are `no_mark`. The other way, a sheet of that
  discipline lettered only in a font (a notes sheet, say) carries no
  hidden CAD text, and holds such rows at `cannot_tell`. A turned schedule is not read; a table with no SCHEDULE title
  and no mark heading is not a schedule here.
- A made-up sheet whose only field text is two or three tags counts as
  having no text outside its title block; a real plan has far more.
- Where rooms are numbered as the doors are, in the same lettering, a
  door's row can be found as a room's number. A plain number on a sheet
  of another discipline than the sheets that settle its lettering, or
  where the settled sheets disagree, is not looked at.
- A form shared by unrelated tags below the family guard (two wall types
  shaped like window marks) is reported `no_row`: the item says to view it.
- One unread, image or unlettered sheet anywhere turns every row not
  found, and every mark with no row, into `may_be_on_unread_sheet`. In a
  large set with one scan this loses every definite item until the scan is
  viewed; the why names the page to view.
- A mark of one or two characters with no row is not looked for; a legend
  or keynote list is told from a schedule by its title's words only.

**What a first run on a real set should look at** (EV-45's no-model
`open_document` run). Every `no_mark` and `no_row`: view each; a false one
is a limit the text did not show. The `unlettered` sheets in the notes:
whether each really has its lettering as lines (a sparse elevation or a
photo sheet would wrongly hold back every definite item). Whether the
set's marks are read from hidden CAD text, which sheets of their
discipline carry none, and so how many rows come back `cannot_tell` for
that reason. How many `may_be_on_unread_sheet` items one
scanned sheet makes. How many borrowed-lettering `cannot_tell` items come
from sheets with no such marks (dimensions lettered as the tags): the
noise that rule costs. And the rows of short marks drawn nowhere.

## Not built yet

- RapidOCR (`planlens.ocr`) as a text source (it currently emits IR TextItems).
- The drawing tools (digitize / query / snip / search a drawing set) as
  planlens tools — the app's drawing adapter still owns them.
- Headings from the PDF text layer; figure detection; joining a table
  printed over two pages into one. Such a table's two parts are linked by
  a note, and captions on pages that are not figures are read, for a host
  that asks (`continued_tables`, `captions_on_every_page`, PL-09).
  Multi-column reading order is said where the file's
  order runs across the columns (`column_warning`), and read by
  `column_order`, each for a host that asks (PL-09); the page a tool
  shows keeps the file's order.
- A `dcp_log` that survives a scan (see "Page roles and work items"), and
  roles for the in-situ tests the vocabulary has no word for (pressuremeter,
  vane, dilatometer), which are answered `other` today.
