# Changelog

## Unreleased

- **`planlens.draw`: a drawing sheet from a typed description** (the app's
  BACKLOG PL-53). A description (outlines with a hatch, lines, reinforcing
  bars, dimensions, callouts, notes, one table, a title block) is drawn by
  fixed code as one DXF, with real DIMENSION, HATCH and LEADER entities on
  layers named by the US National CAD Standard, and rendered from that same
  file as a one-page vector PDF and a PNG. No code from a description runs.
  Every sheet is read back and checked against its description before it is
  written, under the first free name, never over a file. The engine is the
  GeotechStaffEngineer app's drawing layer, drawing the same sheets; the
  stamp, the sheet size and the host's title-block fields are settings
  (`SheetStyle`). DejaVu Sans is shipped for the lettering.
- **Plans** (`"view": "plan"`): a site or layout plan in the site's own
  metres, for a boring location plan or a pile layout. Symbols as blocks at
  their coordinates with hidden attributes, labels placed clear of each
  other by the code, a legend made from what is drawn, existing and new on
  the standard's status layers, a north arrow, and a numbered coordinate
  grid. The picture itself is now checked too, not the DXF alone.
- **`draw_dxf_sheet` in `planlens.review`**, only for a host that asks
  (`toolkit_options={"draw_sheets": True}`, or its settings): no tool
  specification moves for any other host.
- **A comment's box reads the same on PyMuPDF 2.3** (released 2026-12-18),
  whose `annot.rect` leaves out the margin a box or a cloud stores round
  itself: every box comment read a point smaller on each side. The marks
  themselves were written the same.

## 0.21.1 — 2026-12-15

- **Plan markups' check pictures go in the host's scratch folder** (the DR
  Maintainer's report of 2026-12-14, on 0.19.0). `annotate_document` drew
  each page's `<copy>_p<N>_check.png` beside the marked copy, in the
  working folder, where a host takes every new file for one of the user's
  (a download card, a file saved with the conversation), a preview's
  pictures too. Through `planlens.review` they now go in `host.scratch()`;
  beside the copy only where the host has no working folder.
  `plan_marks.render_checks` takes an `out_dir`.
- **The source distribution carries `CHANGELOG.md`** (a `MANIFEST.in`): a
  host that mirrors the sdist had no change log to read a release's note
  in.

## 0.21.0 — 2026-12-14

- **A sheet that writes a scale per view measures each view at its own
  scale (app BACKLOG PL-47 (1)).** A detail or section sheet writes a
  scale in each view's title; `measure` converted every distance with the
  first scale the sheet writes, so a distance in a 1/2" = 1'-0" detail
  beside a 1/4" one came out twice its length. Where a sheet writes two or
  more different scales, each is now tied to the view it labels (a new
  `planlens.document.views`: the sheet's blocks of ink, the border and the
  title block left out) and a distance with both ends in one view uses that
  view's scale, with a `view` entry saying so. A distance in no view, or
  across two, keeps the old choice and now warns. Where a scale bar or a
  stored scale agrees with no written scale, nothing changes (the sheet may
  be re-plotted). On a real structural set read locally, each of its 6
  sheets that write two scales had views found and tied, checked by eye;
  views are found in about 0.1 s a sheet.
- **A scale note in another language is read.** A bare ratio counts as a
  scale only with the word for scale on its line; the word is now read in
  Spanish and Portuguese (escala), French (échelle), German (Maßstab),
  Italian (scala), Danish, Norwegian, Swedish and Polish (skala) and Dutch
  (schaal), with the short labels drafters write before a ratio ("E= 1:100",
  "ESC. 1:50", "M 1:100"). The structural set above writes its scales that way: its
  sheets had no scale at all before.
- A third written scale on one sheet replaced the second (both had the id
  `pN.plan.stated2`); each now has its own (`stated3`, ...).

## 0.20.1 — 2026-12-14

- **A regular expression that names a grouping comma finds it again
  (a review of 0.20.0's PL-46 (4)).** 0.20.0 folded the comma in "1,250"
  out of the page text for every search, and a regular expression is
  matched as written, so `regex=true` with "1,250" or `\d,\d{3}` found
  nothing. The comma is now left out only for a plain search.

- **Email attachments are saved with more care (PL-52, a review of
  0.20.0).** A file already in the working folder under an attachment's
  name was written over; now the attachment takes the next free name
  ("<name> (2)"), and a file with the very same bytes is still taken as the
  one saved before. Only attachments the tools read are saved (a PDF, an
  image, a Word, Excel, DXF or email file, or plain text such as `.csv`); a
  program, a script or an archive is listed as not saved, with why. At
  most 50 are saved from one email. An attachment with no extension gets
  the one its content type names. Direction marks (U+202E and kin) are
  taken out of names, so "report\u202efdp.exe" cannot read as a PDF. A
  damaged `.msg` whose parts olefile could not read raised `OSError`; it
  now says the file is damaged (600 broken and bit-flipped files read
  locally: each reads or says so).

## 0.20.0 — 2026-12-14

- **A chapter, appendix or roman page number is held (app BACKLOG PL-46
  (2)).** A page that prints "5-12", "A-3" or "iv" alone in its header or
  footer, with a neighbouring page printing the label that follows, gets
  `printed_label` in the page map (the whole-number `printed_page` is
  unchanged). Not read on a drawing sheet, beside a "Page N", or in a band
  that says SHEET. On 9 real documents read locally (3,223 pages), 2,359
  pages gained a label, none out of step with its neighbours; the 8 in the
  two reports are their roman front matter.
- **A cover of a few words is searched, not listed as unreadable (PL-46
  (5)).** A page with under 50 characters of text was listed among the
  pages a text search could not read. One with no picture and fewer than
  20 drawn paths has nothing else on it, so it is no longer listed: on 13
  real documents (3,843 pages) that is 62 pages, each a divider ("APPENDIX
  A / EXPLORATIONS") or "This page is intentionally left blank."
- **A sheet number in lower case or with a space is indexed (PL-47 (2)).**
  "a-102" or "A 103" is read as a sheet number where it is a number
  label's value, or where it stands alone at the place the set's other
  sheets print theirs and has their shape; it never finds that place on
  its own, and words such as "REV 2", "EL 102.5" or "x 3" are not read.
  The index keeps it as printed. No number changed on the 147 real sheets
  read locally, and no page of 3,896 real pages reads one in its `sheet`.

- **A garbled text layer is no longer handed on as text (app BACKLOG
  PL-46 (6)).** A page whose text layer is mostly mojibake (UTF-8 read as
  Windows-1252, "Ã¢â‚¬ ¿¿¿") mapped every glyph, so only its few U+FFFD
  characters were flagged and the rest reached the agent as the page's
  words. Where 30 % or more of a page's characters, and at least 40, are
  mojibake or junk, the page is `text_unreliable` and `needs_ocr` (read off
  its picture, as a page of unmapped characters is), with `text_garbled`
  giving the share. Spanish ("¿Qué…") and a stray mis-encoded apostrophe
  stay text; no page of 15 real documents read locally (3,998 pages, two
  in Spanish) is flagged.

- **A number written with or without its grouping commas is found either
  way (app BACKLOG PL-46 (4)).** An exact search for "1250 kips" missed a
  page that prints "1,250 kips", and the other way round. Search folds a
  comma that groups digits in threes away on both sides; a hit still
  quotes the page as printed. A space between digits is left ("1 250" may
  be two numbers). **A phrase across a page break (PL-46 (3)):** each page
  is searched on its own, so such a phrase is not found; an exact search
  of three words or more that finds nothing now says so in its hint.

- **Email files are read (app BACKLOG PL-52).** `open_document` on a
  `.eml` (the internet's own format) or an Outlook `.msg` now reads it as
  text, the way a Word file is read: who sent it, to whom, when, the
  subject, the attachments and the body (an HTML-only body turned into
  text); `read_document` and `search_document` work on it, and the page
  tools say it has no pages. Each attachment is saved beside it as
  "<email name> - <attachment name>" (in the working folder; a temporary
  folder with none), and the result names the `source` that opens it, so a
  PDF attachment is a document of its own with pages, search and markups;
  an attached `.eml` opens as an email in turn. The reader is
  `planlens.document.email_file.read_email` for any caller. A `.eml` needs
  nothing beyond Python; a `.msg` needs `olefile` (the new extra
  `planlens[email]`: pure Python, BSD licence), and without it says so and
  suggests a PDF. Not read: a body stored only as RTF (said), an Outlook
  message attached inside an Outlook message (named), nameless inline
  pictures. No tool specification moves; the apps' uploaders list the file
  types they take (the GSE app's is its maintainer's).

- **A page number printed alone in a report's footer is its printed page
  (app BACKLOG PL-46 (1)).** Only "Page N" was read, so a report numbered
  "3" or "- 3 -" at its foot, the commonest form, had no `printed_page` and
  no segment `printed_pages`, and the agent could cite only the counted
  page. A whole number up to 999 alone in the header or footer band now
  counts where a neighbouring page prints the number that follows from it
  (a lone "7" between unnumbered pages does not), never on a drawing sheet
  or in a band that says SHEET; such a page's evidence says
  `printed_page_alone`. On 13 real documents read locally (7 public
  reports, 6 published manuals), three are numbered this way: 593 pages
  gained a printed page, each document at one offset, none out of step
  with its neighbours. No tool specification moves.

## 0.19.1 — 2026-12-10

- **The plan markups are shown only to a host that asks (a repair of
  0.19.0).** 0.19.0 put the plan kinds, the measurements, `frames`,
  `preview` and their paragraphs into `annotate_document`'s specification
  for every host. That made the schema each model call carries about half
  as large again (in the core's binding, 6,976 to 10,240 characters), put
  geotechnical examples on Document Review's page, and moved the tool
  surface the apps record, so their CI failed once 0.19.0 reached PyPI.
  Now `TOOL_SPECS` holds 0.18.1's `annotate_document` word for word, and
  the plan version is `planlens.tools.specs.PLAN_MARK_ANNOTATE_SPEC`
  (`annotate_spec(plan_marks=True)`), its examples general. A host asks
  with `ReviewHost(toolkit_options={"plan_marks": True})` (the review
  layer then shows the plan kinds, `frames` and `preview`, and takes those
  two arguments) or `ReviewToolkit(plan_marks=True)`. The toolkit writes
  the plan kinds either way. **For the apps:** nothing changes at 0.19.1
  (the tool surface is 0.16.0's again); to offer plan markups, the core
  puts `plan_marks` in its host's `toolkit_options` and passes `frames`
  and `preview` on.

## 0.19.0 — 2026-12-09

- **Plan markups, and placing marks by survey coordinates (app BACKLOG
  PL-50; `annotate_document`'s specification moves).** Asked for by the
  owner through the GSE maintainer: mark up a survey plan with existing and
  proposed investigation points, a symbol per point, its ID and a legend,
  as editable annotations in Revu. `annotate_document` takes eight new
  kinds, written by the new `planlens.document.plan_marks`: `symbol` (a
  glyph at one place: circle, circle-cross, half-filled-circle, triangle,
  square, diamond or star, filled or not, sized in points), `label` (text
  at one place), `line`, `arrow`, `polyline`, `polygon`, `cloud` (a polygon
  or a bbox with the cloudy border, `/IT /PolygonCloud`) and `legend` (a box
  of glyph + text rows, `entries: "auto"` listing each mark's `legend`
  text, placed in the clearest area, a corner or a bbox). The plan kinds
  take a `color` (the review kinds keep their fixed colours and still
  ignore one). A symbol's parts (the cross, the filled half) and its label
  are grouped to it with `/IRT` + `/RT /Group`, as a box's label is, so a
  viewer moves them together; labels are placed clear of each other, of
  the call's symbols, of the marks already on the page and of the drawing's
  ink, with a leader where one had to move away. **Frames:** a new
  `frames` argument fits a similarity (default) or affine transform from
  survey coordinates (m, ft, US survey ft, or lon/lat in degrees) to the
  page, from control points that each pair a page place found by a tool (a
  bbox, a point, or a zoomed view + image_box, held to the same 300 pt
  limit as a mark) with real coordinates; marks then anchor as `{frame, x,
  y}` or `{frame, points}`. The fit reports each control point's residual,
  the scale (`1:1000`) and north, and is refused, with the reason, for too
  few points, collinear points (affine) or a residual over `tolerance_pt`
  (default 5 pt); a refused frame places nothing. A place off the sheet is
  skipped and said. Rotated pages are handled by the fit. **Check
  images:** a PNG of each page the plan markups went on (`check_images`),
  for the agent to look at. In `planlens.review` the plan kinds pass
  through, `frames` is a new argument, the look's placement check still
  covers only the review kinds, the pictures are drawn from the final copy,
  and plan markups on an image document are refused. MuPDF 1.27 closes a
  cloud's last scallop with a straight chord; the cloud's appearance is
  stroked open instead. **For the apps:** the core's own `annotate_document`
  wrapper must pass `frames` on before an agent can use frames (the app's
  recorded spec lacks it; `review/tests/test_host_specs.py` lists it in
  `AHEAD_OF_APP`); the new kinds and fields reach the agent through the
  toolkit's markup schema with no core change. **Measurements** (asked for
  by the owner the same day): `dimension` (a length between two points, the
  value as the line's caption, `offset` standing it off), `polylength` (a
  path) and `area` (3+ points or a bbox, filled by default) are written as
  the PDF's own measurement markups (`/IT /LineDimension`,
  `/PolyLineDimension`, `/PolygonDimension`, a rectilinear `/Measure`, the
  value in `/Contents`, subjects "Length / Polylength / Area Measurement"),
  so a viewer lists them with their values and planlens' own reader reads
  them back with stated and derived agreeing. The scale is, in order: the
  mark's `scale` as the sheet prints it (`1:500`, `1 in = 20 ft`), the
  frame it was placed by or the page's one fitted frame (page points are
  carried back through the fit, so an affine sheet measures true), or the
  sheet's own calibration in the PDF (a `/VP` viewport, where a viewer that
  calibrates a sheet writes it; no calibrated sheet from a viewer has been
  read yet). With none, the mark is skipped and said. Each row's `measure`
  gives the value, unit, text and the scale it used, and a note wherever
  two available scales differ by more than 2 %. `units` states the value
  in m, cm, mm, ft, in or yd. Not built: `stamp`.

- **Draw, then look (app BACKLOG PL-51; `annotate_document`'s specification
  moves).** The owner's idea the same day: "draw a line with known
  coordinates and then take a look at it". (a) In `planlens.review`, a plan
  markup or measurement that names its `target` (what on the sheet it
  should sit on, run along, enclose or span) is looked at on the copy by
  the host's look, one narrow question on a crop round the mark (the new
  `planlens.review.plan_check`); the result's `plan_check` gives the
  confirmed, misplaced and unsure marks, what the look saw, and how many
  had no target (a proposed point has nothing drawn under it to compare
  with). At most 40 a call. The review kinds' check is unchanged. (b)
  `preview=true` draws the marks on pictures of their pages and runs that
  check without writing the copy (the toolkit and the review layer both):
  the temporary copy is deleted, an existing marked copy is untouched, and
  the agent adjusts before writing. **For the apps:** the core's wrapper
  passes `preview` on as it does `frames` (both in `AHEAD_OF_APP`); the
  check itself needs no core change. **A repair:** rows of a call that
  mixed review and plan markups came back review rows first (and legends
  last), while the review layer pairs rows with specs by order, so the
  review kinds' check could compare a mark with another mark's spec; rows
  now come back in the order the specs were given.

## 0.18.1 — 2026-12-01

- **A decimal comma is read whole (app BACKLOG PL-48; no tool specification moves).**
  `Document.quantities(decimal=",")` and `scan_text(..., decimal=",")` read a
  document that writes its decimal mark as a comma: `A=24,50 m²` is 24.5 m²,
  `h=2,80 m` is 2.8 m and `1.250,75 m²` is 1250.75 m². Until now the digits
  before the comma were dropped (24,50 came back as 50). The default stays
  `"."`, because `1,250` is 1250 in one convention and 1.25 in the other.
  Under either mark, a value beside a separator that cannot be a thousands
  separator in that mark (`24,50` read with `"."`) now carries a `note`
  naming the other mark, in `QuantityMention.note` and in `to_dict()`.
  Reported by a user.

## 0.18.0 — 2026-11-19

- **Small repairs from the audit of 2026-11-18 (app BACKLOG PL-46, PL-47 and INF-88; no tool specification moves).** Exact search folds the punctuation a word processor sets (curly quotes and apostrophes, the prime, the minus sign, the en dash) to the plain characters on both sides, so a search typed with a straight apostrophe finds a page that prints a curly one; a hit still quotes the page. The host layer no longer adds a viewer twin (`pdf_printed_pages`) to `printed_pages`: those are the numbers printed on the pages, not page indexes. A scale written `1-1/2" = 1'-0"` (a whole number and a fraction joined by a hyphen) is read. `measure` with `kind="line"` on a plan that has a scale no longer says the page has none (`scale_known` is true, with the note that sends the caller to `kind="distance"`, as `kind="point"` already did). A note placed within an icon's width of a sheet's right or bottom edge has its icon moved back onto the sheet. Where a row of the sheet index has a scale, the `sheet_index` result's note says that `scale` is the title block's, never a view's, and what `scale_from` is; with the scale keys a long index reaches a caller's size cap sooner and takes more calls.
- **The three reading options, for a host that asks (app BACKLOG PL-09).**
  `ReviewToolkit(column_warning=True)`, `continued_tables=True` and
  `captions_on_every_page=True`, and in the host layer
  `ReviewHost(toolkit_options={"column_warning": True})` and so on, each
  by itself and off by default. `read_document` then shows the column
  warning on a page drawn row by row and, with `include_tables`, the note
  on a table that runs on to the next page; `document_roles`' outline
  reads captions on every page (a toolkit tool: the host layer does not
  serve it). What the options do is unchanged, and no tool specification
  moves. Where hosts share a conversation's toolkit, a document read with
  `column_warning` or `continued_tables` on has a key and a handle of its
  own and a handle is answered with the calling host's options, so a host
  that did not ask is answered exactly as before. Until now
  `toolkit_options` holding one of these names failed when the toolkit
  was built (`TypeError`).
- **The sheet index gives each sheet's printed scale, for a host that asks
  for the sheet tools (app BACKLOG PL-37).** A row of
  `Document.sheet_index()` now holds `scale`, the scale the sheet's title
  block prints, as printed ("1:100", `1/4" = 1'-0"`, "AS NOTED", "NTS"),
  and `scale_how`, how it was read: after the title block's scale label on
  the label's line, or alone in the cell beside or under it. The
  `sheet_index` tool's rows show them as `scale` and `scale_from`. A title
  block that prints no scale gives neither; a scale under a view title is
  the view's and is never taken; two scale labels that disagree give
  none. A sheet read on its own (no set to show where the title block is)
  has no scale: a label in its corner may be a detail's. A view the set
  repeats inside the title block's band (a key plan with its own scale
  line) and a revision row that tells of a scale are not the sheet's. A
  ratio or an equation is recognised by the measuring tools' own reader
  (`planlens.document.scale.parse_ratio`). The tool's description gains
  one word (7 characters); `open_document`'s short index is unchanged, and
  so is everything for a host that did not ask. Where a row has a scale,
  the result's note says what it is: the title block's, never a view's
  (`scale_from` is where in the block it was read). Rows carry more text,
  so a long index takes more calls (a made-up set of 150 sheets: one
  call at 0.17.0, two now). A library caller of
  `Document.sheet_index()` gets the two keys whatever it set (they are
  added; nothing is removed).
- **Tiles cut along a sheet's own regions, beside the uniform grid (app
  BACKLOG VIS-30, first slice; not wired).** `planlens.review.frames`
  gains `region_tiles(marks, budget)` and `page_marks(doc, page)`: a page
  is cut along its borders and gutters, found from its text lines and
  drawn lines, while a region's lettering is under `LEGIBLE_TEXT_PX` at
  the size its tile is sent, and a second time where a region has neither
  left. The tiles cover the page, no tile edge passes through a text
  line, and the result names the tiles still under the line when its
  ceiling on tiles stops the cutting. `tile_boxes` is unchanged and is
  still what every caller gets: no tool, spec or result moves. Two
  made-up E-size sheets for tests are in
  `planlens.testing.esize_fixtures`. See `planlens/review/DESIGN.md`,
  "Tiles cut along the sheet's own regions".
  Where the uniform grid of no more tiles reads better, measured the
  same way, that grid is what is returned (`method="grid"`), and a
  grid cuts lines.

## 0.17.0 — 2026-11-18

- **Sheet numbers where a page is taken, for a host that asks for the
  sheet tools (app BACKLOG PL-37).** With `sheet_tools=True` (or, in the
  host layer, `ReviewHost(toolkit_options={"sheet_tools": True})`), a tool
  that takes `pages` also takes `sheets` ("S-201, A-101") and one that
  takes `page` also takes `sheet`: the toolkit finds the pages the sheet
  index reads those numbers on, and the result says which
  (`sheet_pages`). A number the index holds on more than one page, or not
  at all, is refused with words that say so (naming a near form such as
  "S201 -> S-201" without taking it); nothing is guessed. A page
  argument given beside a sheet number that names other pages is
  refused in the caller's own words (`pdf_pages`, 1-based, in the host
  layer). Where the index took a number from the PDF's page label and
  not from a reading of the sheet (a scan), its `sheet_pages` row says
  so (`from`). `sheets` on a Word, Excel or DXF file is refused: those
  have no sheet index. In the toolkit's specs `page` is then no longer
  required where `sheet` may stand for it, and the host layer's
  `find_like` takes neither `sheets` nor `sheet`
  (`planlens.review.specs.NO_SHEET_ARGS`). Without the
  sheet tools every spec and result is what it was
  (`planlens/tools/sheet_addresses.py`;
  `tools/tests/test_pl37_sheet_addresses.py`,
  `review/tests/test_pl37_sheet_addresses_host.py`).
- **A DXF MINSERT arrives with every placement (app BACKLOG PL-18, its
  MINSERT part).** A MINSERT places its block on a row/column grid; ezdxf
  resolves only the first placement, so `from_dxf` ingested one cell of
  the array and warned. Each grid cell is now expanded and ingested as a
  single INSERT, with its own copy of the ATTRIBs; the warning is gone. In
  a layout the grid steps in the reference's own frame, turned by its
  rotation. Inside a block the cells are built from the definition's
  MINSERT and moved by the parent's whole transform, so a scaled or
  mirrored parent scales or mirrors the grid too (ezdxf's own transform
  leaves the spacing alone). An ATTRIB whose extrusion differs from its
  reference's is stepped through the WCS, so it follows each cell where
  adding the grid step as it stood would mirror it. Cells are counted
  file-wide against `max_block_entities`; when the cap stops the
  expansion a warning counts the copies of that array that arrived, and
  an array met after the budget is spent is read as its first cell (the
  single reference ezdxf resolves, as before the expansion existed), so
  its ATTRIBs still arrive. `planlens.dxf.truth` expands the same cells,
  with the same fallback. A DXF without a MINSERT ingests exactly as
  before.
- **A DXF can be looked at: a plot of its model space (app BACKLOG
  DR-19).** `planlens.dxf.plot.dxf_to_pdf` draws a DXF's model space onto
  one PDF page with ezdxf's drawing add-on (ezdxf was already a
  dependency): black on white, scaled to fit inside an A0-sized page, with
  a margin; a drawing whose longer side is under `MIN_SIDE_MM` (297, A4's
  long side) less the margins is scaled up to it, so a detail two units
  wide is not a speck. The plot is bounded: a file over `MAX_FILE_MB`
  (16), a drawing of more than `MAX_ENTITIES` (50,000) entities with
  blocks expanded, or a plot not drawn and written within `MAX_SECONDS`
  (30) is refused (`PlotTooLarge`, a ValueError) in words that say which
  and what to do instead. ezdxf's drawing add-on imports Pillow, which
  planlens does not require: without it `dxf_to_pdf` raises
  `PlotUnavailable` (a ValueError) naming Pillow, where it used to read as
  a DXF that cannot be read, and the tests that make a plot are skipped.
  The toolkit hands each of these on as "could not plot ...".
  `ReviewToolkit(dxf_plots=True)` opens a DXF as that plot, so
  the page tools (render, zoom, page map, marks) work on it, and
  `open_document` says what the plot is (`plot`: model space only, its
  lettering drawn as shapes, its scale the fit to the page). In
  `planlens.review` a host that asks with
  `ReviewHost(toolkit_options={"dxf_plots": True})` gets the page tools on
  a DXF instead of the "no pages here" refusal; reading and searching a
  DXF still read its own text, and its open result gains the `plot` line.
  `dxf_plots` also takes a callable, asked at each open: the toolkit a
  conversation's hosts share gives one that answers for the calling host,
  and a plot is kept under a key of its own, so a host that did not ask
  is never handed a plot, neither through a name its resolver maps to a
  DXF nor one another host opened. The host layer's `find_like` is
  not one of those page tools: it reads the file's own bytes and fails to
  open a DXF for every host, as in 0.16.0. Marks on a plot go on a new
  PDF: `annotate_document` refuses an `output_path` that is the DXF the
  plot was made from, and `ReviewToolkit.forget(path)` (so
  `forget_path`) closes the plot made from that file. Off by default at both levels: a
  toolkit or host that does not ask is answered as before (a test
  compares the open result with and without it).
- **The drawing-geometry layer as a tool an agent can reach for (app
  BACKLOG DR-44, with PL-13).** `drawing_geometry(handle, page, find,
  bbox)` reads one page's drafting constructs from its drawn geometry
  (`planlens.ir`): dimensions with their value and the two points they
  span, leaders with their note and the point their arrow touches, callout
  bubbles, revision clouds and deltas, and the title block, each with the
  finder's confidence, in the displayed-page frame the other tools use.
  A dimension's value and a leader's text are the text-layer text nearest
  it, not a reading of it, so each row that has one says how far off that
  text is (`value_offset_pt`, `text_offset_pt`, in PDF points) and a note
  says a far one is likely another note; no distance is refused. A kind
  asked for that comes back empty is named in a note as "none found",
  which does not show the sheet has none (the finders know a dimension or
  a leader by a filled arrowhead), with a word to look at a render first.
  Every result says what it is measured from and what the sheet is (a
  vector drawing, one whose lettering is drawn as lines, or mostly a
  picture); a page with no drawn geometry (a scan) is refused in plain
  words. Off by default at both levels: `ReviewToolkit(drawing_tools=True)`
  offers it, after every other tool, and `planlens.review` offers it only
  to a host that asks with `ReviewHost(toolkit_options={"drawing_tools":
  True})`, after every other group. Without them no tool list, spec or
  result changes (a test checks every host and toolkit combination: asking
  adds one spec, last, and changes no other).
- **The page map's sheet number follows the sheet index once it is made
  (app BACKLOG PL-41).** Read on its own, a page took a labelled number
  anywhere in its title-block area, so a reference-drawings table listing
  "DWG NO." over another sheet's number beat the sheet's own unlabelled
  number, which the index finds by its place across the set. Once
  `Document.sheet_index()` has been made, each page it numbered from the
  title block carries that number on the page map (and in the drawing
  segments); where the page's own reading differs, it is kept as
  `evidence["sheet_read_alone"]`. A number the index took from the PDF's
  page label, or a page it gave no number, leaves the page's own reading.
  The page map never makes the index itself: without the sheet tools no
  result changes (checked byte for byte against 0.16.0 on 22 made-up
  documents).
- **OpenCV is bounded below 6 (app BACKLOG PL-16):**
  `opencv-python-headless>=4.8,<6`. OpenCV 5 arrived through the unbounded
  pin and the suite passed on it afterwards (5.0.0.93, 2026-10-12); 6 is
  untested, so taking it is now a decision rather than a discovery.
- **The schedule-mark check's four known limits: three settled, one
  narrowed (app BACKLOG PL-43).** The check still runs only for a host
  that asks for the sheet tools; for one that does, it says less that is
  definite where the text cannot settle it. (1) Narrowed: a readable
  sheet with no text outside its title block (its drawing lettered as
  lines with nothing kept) is taken as unread, like a sheet whose drawing
  is an image (`ScheduleMarks.unlettered`); and where a schedule's marks
  found are read only from the hidden text a CAD program keeps with
  lettering drawn as lines, a row not found is `cannot_tell` if a read
  sheet that could show its mark (one of the discipline of the sheets the
  rows are found on) carries none of that text, as where sheets were
  plotted apart; the item names that sheet. Where every such sheet
  carries it, the row stays `no_mark`. A tag drawn as lines with no
  hidden text, on a sheet whose other marks are read, still gives
  `no_mark`, as in 0.16.0. (2) A mark with
  no row is `may_be_on_unread_sheet` wherever a sheet's drawing is not
  read, not only beside the schedule's pages: a schedule can continue
  away from its other parts. (3) A row whose mark is one or two
  characters, drawn alone on no sheet, is `cannot_tell` (it was never
  looked for); such a mark with no row is still not looked for, since
  every grid letter would be one. (4) On a sheet showing fewer than two
  of a schedule's plain-number marks, a number of the form in the
  lettering the marks have on the sheets that settle it (one lettering,
  same discipline) is `cannot_tell`, where nothing was said before (a
  floor whose doors the schedule leaves out); a number already told from
  a sheet that settles the lettering is not told again there (one mark,
  one item). The tool's description says
  so, which changes the sheet tools' spec text for a host that asks for
  them only. Measured on made-up sets only; DESIGN says what a first run
  on a real set should look at.
- **The plan tools through the host layer, for a host that asks; a
  mark's stable uid in `remove`; `forget_path` through the toolkit (app
  BACKLOG PL-27).** `plan_symbols` (a vector plan's symbols, each with its
  exact centre and its label) and `plan_grid` (page points turned into
  local easting / northing) were the toolkit's and had no spec in
  `planlens.review`. They now have one, `planlens.review.specs.PLAN_TOOLS`,
  each argument shown as the toolkit shows it, with `pdf_page` (1-based)
  beside `page`, and a host gets them with
  `ReviewHost(toolkit_options={"plan_tools": True})`, listed after the
  sheet tools. Off by default: for a host that does not ask, no tool list,
  spec or result changes; it is refused them by name at the dispatcher, as
  it is the sheet tools (they used to be served there to any host, though
  no host was offered them). The toolkit itself is unchanged and serves
  them to everyone, as before. `annotate_document`'s `remove` takes a
  mark's `uid` (`p0.nplanlens-...`, as the call that wrote the mark gives
  it, and unchanged when another mark is removed) wherever it takes an id:
  as the entry or under `id`; before, a uid was read as words and removed
  nothing. No spec text changes; an object with a `uid` key is refused, as
  any other key is, now with "did you mean id". `forget_path` closes a
  file's documents through `ReviewToolkit.forget` instead of reaching into
  the toolkit's private entries; it also closes a document opened under
  that exact name.
- **Arguments that were quietly read as something else are read as given
  or refused (app BACKLOG PL-26).** `measure`'s `side` for an edge reads
  in any case ("Bottom" is the bottom edge; it was read as the top), and a
  word that is not top, bottom, left or right is refused with the four
  named instead of read as top; left out it is still the top. `measure`'s
  `at` for a curve with two axis values is refused instead of reading only
  the first; a key given as null is left out. A `min_score` of 0 is still
  read as the default 80 by a markup's quote and by the search of a Word,
  Excel or DXF file, and each now says so. A call with valid arguments
  returns what it did.
- **A page set in columns whose file draws the lines across them says so,
  for a host that asks (app BACKLOG PL-09).** Lines come in the order the
  file draws them. Some writers draw a page of two or three columns row by
  row, so its lines alternate between the columns and nothing says so.
  `Document(..., column_warning=True)` puts on such a page the warning
  "reading order not reconstructed: the text is set in N columns and the
  file draws its lines across them ...", in `PageContent.warnings` and so
  on the page a tool shows. The lines are unchanged, and a page drawn
  column by column, a table read row by row (ruled or not), a form, an
  index, a list set in two columns or notes scattered over a drawing carry
  no warning: every column must read as running text (most lines as wide
  as the column, a fair share opening with a small letter), and a row of
  dot leaders is not prose. Off by default, and unset the check is not run and every
  page is what it was: the check cannot be made certain (a table with no
  rules whose cells read as running text still warns), and it has not been
  run over real pages or put in front of a model. `ReviewToolkit` and
  `ReviewHost` open their documents without it.
  `planlens.document.reading_order.column_order(lines)` reads such a page
  column by column for a host that asks; nothing calls it by default.
- **Captions on pages that are not figures, for a host that asks (app
  BACKLOG PL-09).** `document_outline(doc, captions_on_every_page=True)`
  also reads a table's caption printed over the table, or a figure's set
  in the text, wherever the line is set apart as a caption, so that a list
  of tables can be placed; a sentence such as "Table 3 summarizes the
  results" is not read. With it a table entry is placed only on a table's
  caption. Off by default: the outline is unchanged unless a host asks.
- **A table that runs on to the next page is linked, for a host that asks
  (app BACKLOG PL-09).** `Document(..., continued_tables=True)` notes on
  the last table of a page and the first of the next that one continues
  the other ("continues table p3.tbl1 from page 3: the column titles are
  on that page, not repeated here"), when they share their columns and
  edges, nothing of the body comes between them, the running header and
  footer are the same and the second repeats the column titles or says it is
  continued. Left unlinked: the one-page logs of two borings on one form,
  wherever the page prints the boring's number outside the grid (above
  the table, beside it, or in the page's head or foot; page numbers and
  the table's own lines in those bands are not compared), and two pages
  where a line of text has no place on the page. Rows and ids are
  unchanged. Off by default.
- **New public names not named above.** `planlens.tools`:
  `DRAWING_TOOL_SPECS`, `ReviewToolkit.DRAWING_TOOLS`,
  `toolkit.pages_as_given` (the page argument as the caller gave it, for a
  refusal's words). `planlens.review.specs`: `DRAWING_TOOLS`,
  `PLAN_SHOWN_FROM_TOOLKIT`, `DRAWING_SHOWN_FROM_TOOLKIT`, `NO_SHEET_ARGS`,
  `sheet_args`, `host_arg_names`; `input_schema` takes `sheet_tools`, and
  `host_tool_names` / `host_specs` take `plan_tools` and `drawing_tools`
  (all `False` unless given). `planlens.document`: the modules
  `drawing_geometry` and `continued_tables`, `roles.CAPTION_MAX_WORDS`, and
  `roles.outline_from(..., captions_on_every_page=False)`.
  `planlens.dxf.minsert.minsert_cells`. Nothing that 0.16.0 published was
  removed or renamed, and no call that worked needs a new argument (the
  release review compared every public name and signature of the two
  trees).
- **Repair: a box a vision answer writes in page units is no longer
  converted as if it were pixels (app BACKLOG VIS-24).** A box with a page
  unit written right after it is the model's own estimate in the page's
  units: `pt` or `pts` (also `PDF pt`, `PDF-view pt`), `PDF points` or
  `page points`, `in points`, `PDF` or `page` followed by `units`,
  `coordinates` or `space` (as in `[300, 200, 320, 220] pt`), or a bare
  `points` followed by punctuation or the end of the line.
  `boxes_to_grid` used to rewrite it onto the 0-999 grid as a pixel box,
  so the agent was handed a wrong grid box. It now leaves it exactly as
  written and counts it (`counts["page_units"]`, present only when there
  was one); `boxes_note` names it before the rest, and `answer_boxes` does
  not read it as a place. Every other box converts as before, among them
  a box followed by a size ("pt lettering") or by the verb ("points right
  to the boring").
- **Marks on an image file: its views judged by the scale they were sent
  at, and a copy of another image passed over (app BACKLOG VIS-26;
  repairs).** `annotate_document` refused a small mark anchored on any
  image view wider than 300 pixels, the rule for a page view wider than
  300 points, though a look at an image is cut from the original and a
  crop that fits the vision budget reaches the model at full resolution;
  and its reason spoke of points. A host's `ImageSupport` may now say
  `sent_scale(w, h)`, the scale its looks send a `w` x `h` pixel view at:
  a mark on a view sent at 1 or more is placed (handed to the writer as
  the box its view + image_box name, converted exactly as the writer
  converts them), and a view sent shrunk is refused as before, its reason
  in the image's pixels with the scale it went at
  (`marked_copy.judge_image_views`). With no `sent_scale` the rule is the
  page's, its reasons in pixels. Second: with append on, a second image
  under a name that already has a marked copy (a pasted screenshot and a
  phone photo of another pixel size, both called image.png) had its marks
  converted by the first image's copy and drawn on that image. A copy is
  now added to only when its page holds an image of this image's pixels at
  one scale (`_copy_fits_image`); otherwise the marks go on a new copy of
  this image under the next free name (`_2`, ...) and the result says why,
  and `remove` with marks on such a copy writes nothing and says so. Only
  the size can be told: a different image of the same pixel size under
  the same name (two screenshots of one screen) is still added to. A PDF's
  marks, results and reasons are unchanged; a host without `sent_scale`
  gets the old decisions.

## 0.16.0 — 2026-11-17

- **A drawing set's schedules checked against the marks on its sheets,
  and both sides brought with the document, for a host that asks (app
  BACKLOG PL-42).** `Document.schedule_marks()`
  (`planlens.document.schedules`) reads every schedule in the text layer
  (a table titled SCHEDULE, or headed MARK, TAG, NO., NUMBER or ID with
  three columns or more; a legend, keynote list, revision block or sheet
  index is not one; one printed over two sheets is one), learns each
  schedule's mark form from its rows (W-1, EF-2, FCU-1-1, LP-4A, 101), and
  checks every sheet both ways: `no_row` (a mark drawn with no row),
  `no_mark` (a row drawn on no sheet and named in no note or range),
  `may_be_on_unread_sheet` (either, where sheets have no text layer; those
  are listed apart) and `cannot_tell` (with the reason). Each item has its
  sheet, `page`, `pdf_page`, schedule, box and why. A plain number counts
  as a mark only in the lettering of the schedule's other marks on that
  sheet, so room numbers and dimensions are not flagged. A third sheet
  tool, `check_schedule_marks`, serves it; and with the sheet tools asked
  for, `open_document` brings the sheet index and this check, compact and
  capped, with the map, so an agent reviewing a set holds the plans' and
  the schedules' sides at once. Off by default: without the sheet tools no
  tool list, spec or result changes; through the host layer only a host
  that asked (`ReviewHost(toolkit_options={"sheet_tools": True})`) gets
  either. Measured on made-up sets only; see `planlens/document/DESIGN.md`,
  "Schedules and the marks on the sheets", for what it misses.
  Its review on harder made-up sets made it more careful: hidden CAD
  lettering (AutoCAD SHX) is read; a schedule whose rows are mostly found
  in no sheet's text, a table with no SCHEDULE title, a mark whose row may
  be in a cell not read, and a number settled only by which lettering
  stands alone give `cannot_tell`, not a definite item; a view title under
  a schedule, a cell holding two marks, a sub-heading row, a keynote list
  titled below and a consultant's revision table are read as they are; a
  mark with no row stays `no_row` where an unread sheet is away from its
  schedule; and dense sheets no longer slow it (16 s to 0.6 s on 8 sheets
  of 4,000 lines).

- **The OpenCV probe's child leaves no core file.** On a host where loading
  OpenCV aborts the interpreter (FIPS mode), the test import in a child
  process left a `core.<pid>` file in the working directory each time it ran
  (a Foundry app container, 2026-11-13). The child now lowers its own
  core-file limit to zero before the import; the verdict and its reason are
  unchanged (`planlens/opencv.py`, `CHILD_CODE`).

- **`open_document`'s `pages_to_view` holds every drawing-size sheet (app
  BACKLOG PL-39 (1)).** It listed only pages classed as scans, figures,
  drawing sheets or forms, so a titled sheet classed text or mixed by its
  content was left off a list whose note called it the drawing sheets (22 of
  40 on a coordination set). It and `document_page_map`'s `look` now also
  hold every non-blank page 11 x 17 in or larger, the sheet index's own
  yardstick, and the note says a page's kind is by content, that
  `read_document` also returns a listed page's text layer, and that a
  smaller page off the list can still hold a drawing. A repair, for every
  host.
- **Contact-sheet labels name both page counts (PL-39 (2)).** Each
  thumbnail of `render_page_thumbnails` is labelled
  "pg <page> | PDF <pdf_page> <kind>" and the legend says pg counts from 0
  (the tools' `page`) and PDF from 1 (`pdf_page`); it was a bare page
  counted from 0. A repair.
- **`search_document` lists only pages it could not read, and explains "|"
  (PL-39 (3)).** `pages_not_searchable_as_text` now holds only pages without
  a usable text layer (a scan, or a drawing whose only text is its title
  block, its lettering drawn as strokes), never one with a full text layer
  or one the same search found hits on; the tool's description says so. A
  literal pattern
  holding "|" gets a hint that `regex=true` reads it as "or". A repair.
- **`find_quantities` no longer reads a rebar callout as a length (PL-39
  (4)).** "10-20M EACH WAY" was 10 to 20 m; a count and a metric bar size
  with a rebar word beside them (@, EW, EACH WAY, T&B, BARS, CONT, TOP,
  BOT and the like) are now no quantity. Without one it is still a range:
  "PILE TIP 15-20M BELOW GRADE" and "10-20 m" are lengths. A repair.

- **A drawing set's sheet index and a check of its callouts, for a host
  that asks (app BACKLOG PL-37, DR-07).** Off by default: no tool list,
  spec or result changes until a host turns them on.
  *The sheet index.* `Document.sheet_index()`
  (`planlens.document.sheets`) reads every sheet's title block and returns
  one row per sheet: its 0-based page, the sheet number, the title, the
  latest revision in its revision block, the sheet count it prints, and how
  the number was found. No layout is known in advance. Across a set the
  sheet number sits at the same place on every sheet and differs on each,
  so the number is the sheet-number-shaped text in the right or bottom band
  that does exactly that; what the set repeats (project, firm, labels) is
  the same everywhere and a callout's sheet number is somewhere else on
  each sheet. Sheets in a second title-block layout (a consultant's sheets
  bound into the set) get a shared place of their own, taken only where its
  numbers have the shape of the set's (a key plan's "C1", "C2" beside a set
  numbered "A-101" are not sheet numbers); their rows say so and are
  trusted less. A sheet no shared place covers, and a document of one or
  two sheets, is read by its label
  ("SHEET NO.", "DWG NO.", "SHEET #", "DRAWING NUMBER"), only where the
  label is a title block's: a short line of its own or the start of one,
  with the number straight after it or alone in the cell beside or under
  it ("REFER TO DWG NO. S-201" in a general note is not a label). Failing
  that, a number standing alone in the corner in lettering at least twice
  the band's usual lettering. Nothing else numbers a sheet: not its view
  titles, not the callouts drawn on it. A number after PAGE, FIG., TABLE,
  SECTION or APPENDIX is not a sheet number, so a report printed on large
  pages gets none. Forms read:
  `A-101`, `S-201A`, `A5.01`, `A1-01`, `C1.1`, `10.31A`, `G001`, lettering
  turned to read up the sheet. A sheet count ("SHEET 3 OF 24", "3 of 24")
  is never returned as a number; it is the row's `count`. A sheet with no
  text layer is listed with the reason and no number, unless the PDF's own
  page label names it ("A-101 FIRST FLOOR PLAN"), and then the row says
  the number came from the label. A sheet number read on two pages is one
  note (a set bound in twice is said in one sentence). The title is the
  title block's text that changes from sheet to sheet, under its label
  where there is one, wrapped lines joined.
  *The cross-reference check.* `Document.cross_references()`
  (`planlens.document.crossrefs`) finds every callout — a reference bubble
  (the view number over the sheet number, two pieces of text paired by
  where they sit) or "3/A-501" written on one line — and checks it against
  the index. A bubble that names the sheet it is on, with the view's title
  beside it, is a view's own title mark (in any reading direction), and
  those are the views a callout to that sheet is checked against; without
  a title it is a callout like any other. A bubble's view number is
  lettered at least as large as its sheet number. Each callout comes back
  with its page, its box, the sheet it names and a status that states a
  fact, for the agent reading it to judge. `unresolved`: the sheet is in
  this document, view marks were recognised on it, and none for that view
  ("view marks recognised on A-501: 1 to 6; none for 7"). `not_in_document`:
  no sheet with that number was read in this document and the text of no
  sheet that could not be indexed holds it, with how many sheets the
  document holds and, where true, that it holds none of that discipline
  (where sheets could not be indexed, it names their pages to view, as
  one whose number is drawn as lines may still be the sheet); a finding
  only if the file is the whole set (compare the cover's drawing index),
  expected in a file that is part of one. `cannot_tell`, with the reason
  and the pages to view: a sheet that could not be indexed could be it
  (one with no usable text, or one whose page prints the number anywhere,
  spaces aside, so wide lettering is found); a sheet number is read on two
  pages; the sheet has no text layer or no recognised view mark; or a
  number standing alone with words beside it reads as the called view
  there ("a 7 with words beside it is on A-501 and was not read as a view
  title: view it"). `resolved` otherwise. Results list them in that order:
  unresolved, not_in_document, cannot_tell, resolved. It reads the text
  layer and upright callouts only, and says how many sheets it could not
  read.
  *Two tools.* `sheet_index` and `check_cross_references`
  (`planlens.tools.SHEET_TOOL_SPECS`) are served by
  `ReviewToolkit(sheet_tools=True)` and, through the host layer, by
  `ReviewHost(toolkit_options={"sheet_tools": True})`
  (`planlens.review.specs.SHEET_TOOLS`,
  `host_tool_names(sheet_tools=True)`); they take a handle, fit the size
  limit and continue by `next_offset`, and through the host layer carry the
  viewer's 1-based page beside every 0-based one and take `pdf_pages`.
  A `sheet_index` row whose number was not read from the place the set
  shares says where it came from (`from`: label, large lettering, second
  title block, page label), and a number read on two pages is marked
  `duplicate`; the sheets not indexed come grouped by reason with their
  pages, and the result always fits its limit, counting what it left out.
  Whether the tools are served is decided by the host making each call,
  so hosts sharing one conversation's toolkit are each answered as they
  asked, and an unknown tool name is answered with the calling host's own
  tool list. `TOOL_SPECS`, `HOST_TOOLS` and `open_document`'s result are
  unchanged.
  *A fixture.* `planlens.testing.build_sheet_set`: five made-up sheets in
  four title blocks and five ways of numbering, with the truth for the
  index and for nine callouts, the text written in a shuffled order, and
  any sheets turned into scans; `sketch_pdf` draws one-off sheets (title
  blocks, bubbles, view titles, turned marks) for a test.
  Not measured on real drawing sets: the tests are planlens' own made-up
  sheets. Where it will be wrong or say nothing: a file holding the set
  twice gets no verdicts (every number is read on two pages); a sheet
  whose view titles are in a style the code does not read gets
  `cannot_tell` for every callout to it; a view mark with no text beside
  it is not seen, so a callout to it is `unresolved` where the sheet's
  other views were recognised; tags shaped like the sheet numbers of a
  discipline in the file can still pair as callouts; a sheet in the file
  whose number is not in its text (drawn as lines), or that its label,
  corner lettering or page label numbers wrongly, makes callouts to its
  real number `not_in_document`; a callout drawn on its own sheet with a
  word of three letters or more beside it ("TYP.", "SIM") is read as a
  view mark, so a broken callout to that view number on that sheet comes
  out `resolved`. The rest are in
  `planlens/document/DESIGN.md`, "Sheet index and cross-references".
- **A page's printed sheet number is read where a title block prints it,
  and a sheet count is never one (app BACKLOG PL-37, `printed_numbers`).**
  The `sheet` of a page-map row (and the `sheets` and drawing-segment
  titles of `document_structure` and `open_document`) came from the top and
  bottom 8 % of the page only and from one loose pattern: it missed
  "SHEET NO. S-201A", "DWG. NO.: A-101" and a label with its value in the
  cell beside or under it, took the sheet named in a note ("REFER TO DWG
  NO. S-501") and returned "3 of 24" as a sheet number. It is now read by
  the sheet index's own rules for one sheet (`planlens/document/sheets.py`:
  a number label's value, else on a sheet a number alone in the title
  block's corner in lettering well above the rest), on a sheet in the
  title-block bands (right and bottom) and the header band, on any other
  page in the header and footer bands as before; a count goes in a row's new
  `sheet_count` ("3 of 24"). A repair, for every host; tool names,
  descriptions and arguments are unchanged.
- **Two `annotate_document` calls on one marked copy keep both calls'
  marks (PL-38).** Each call copied the marked copy, added its marks and
  swapped its copy in, so two at once (parallel tool calls) dropped the
  first call's marks without a word. A call now holds a lock on its copy
  (`planlens.review.marked_copy.copy_lock`, per file, in this process) from
  naming the marks to remove to counting what the copy holds; the look's
  check runs outside it. A repair.
- **A marked copy of a document opened from bytes no longer holds another
  whole copy of the file (PL-38).** `annotate_document` wrote from
  `Document.tobytes()`, a fresh serialisation of the whole file, even when
  adding to an existing copy, which does not read the document at all. It
  now writes from the bytes the document was opened from
  (`Document.pdf_bytes()`, no copy), and from nothing of the document's
  when adding to a copy; drawing marks on a render does the same. Measured
  on a made-up 150 MB scanned set: the call's peak memory over the open
  document went from 306 MB to 174 MB and its time from 1.1 s to 0.35 s.
  A repair.
- **A result too near its size limit for the viewer's page numbers says so
  (PL-38).** `planlens.review`'s document tools add `pdf_page` beside every
  page; where that would push a result past its limit, the result went out
  without them and without a word, and a reader citing its pages cited the
  page before. It now carries `viewer_pages`, saying its pages count from 0
  and a viewer shows page n as page n + 1 (where that note fits). A result
  under the limit is unchanged. A repair.

## 0.15.1 — 2026-11-10

- **Fixes from the 2026-11-10 code review (app BACKLOG PL-36).**
  *A marked copy never replaces the document or a file the app did not
  write.* `planlens.review`'s `annotate_document` with `output_path` equal
  to the opened document's own name (append on) put the marks into the
  original, and an upload already named `<document>_marked.pdf` took them
  under the default name. The copy now goes into an existing file only when
  that file is a marked copy of this host's: one this process wrote that
  has not changed since, or a PDF holding a mark of the host's. Otherwise
  it is saved beside it (`<document>_marked.pdf` for the document itself,
  else the name with `_2`, `_3`, ...; the same call again adds to that
  file) and the result's `saved_elsewhere` says which file and why.
  `remove` on a file holding no mark of the host's is refused. In the
  toolkit and `write_markups`, the check that the output is not the
  document compared path strings; it now compares files, so the same file
  spelled in other letter case or through a linked folder is refused too.
  *Exact search finds what a reader sees.* `Document.search` (and so
  `search_document` and a markup's `quote`) compared the PDF's stored
  characters, so "specified" missed a page that stores the "fi" as one
  ligature character, and a phrase missed across two spaces, a no-break
  space, or a word hyphenated at a line end. Both sides are now compared
  folded (`planlens.document.search_text`): each character's compatibility
  decomposition (NFKD), every run of white space as one space, and a
  line-end hyphen between letters or digits read three ways (as joined,
  closed up, and without the hyphen where letters meet). A hit's `match`,
  `snippet`, line ids and box are still the page's own. A regular
  expression is taken as written and matched against the folded page text.
  Fuzzy search is unchanged.
  *A search with many hits is shortened, not refused.* `search_document`
  fitted its hits into the size limit less a flat 500 characters for
  everything else, so a search with hits on many pages (whose per-page
  counts alone ran past that) came back as "produced N characters, over
  the limit" with no hit in it. The result is now measured whole: it holds
  the first hits that fit, `hits_omitted_for_size`, and a `hint` (placed
  before the list) saying the list was cut, how many of `n_hits` it holds
  and how to narrow the search. Per-page counts that would take more than
  a quarter of the limit are given for the first pages, with the other
  pages that have hits as ranges in a new `pages_with_hits_not_listed`. A
  single hit longer than the limit (a regular expression matching a whole
  block) has its `match` and `snippet` cut and marked. A result that fits
  is unchanged.
  *A file that does not open says what is wrong and what to do.*
  `open_document` on a PDF that asks for a password returned MuPDF's
  "document closed or encrypted" and kept a handle that answered nothing;
  an empty file returned its `EmptyFileError`, a damaged one "FileDataError:
  Failed to open stream", and a PDF with no pages opened as a document of
  none. Each is now refused when it is opened, with no handle left behind:
  "could not open '<source>': the file is protected with a password", "...
  the file is empty (0 bytes)", "... the PDF has no pages", or "could not
  open '<source>' as a PDF or image: the file is damaged, incomplete or of
  another kind", each with a `hint` saying what the user can do
  (`planlens.tools.toolkit.OPEN_HINTS`). A PDF that only restricts printing
  or copying opens as before. New `Document.needs_password`.

## 0.15.0 — 2026-11-09

- **`Label (unit): value` is read as a quantity (app BACKLOG PL-11).** The
  unit-first form of a calculation printout, "Axial Capacity Pc (kip):
  437.0", returned nothing from `scan_text` / `find_quantities`; DESIGN.md
  measured all 15 of the regex's misses on a real submittal sample as this
  form. It now yields one mention in the parenthesized unit, carrying the
  printout's name for it in a new `label` field (also in `to_dict()`, only
  when set). The parenthesis must hold a unit from the table and nothing
  else, a colon or equals sign must follow, and a label must precede it.
  A range is one mention ("Sample Depth (ft): 5.0-6.5" is 5 to 6.5 ft) and
  feet-inches stay one value ("Wall Height (ft): 12'-6\"" is 12.5 ft). A
  label naming an elevation gives the elevation kind. Refused, so nothing
  is read: an equation ("Vertical stress (psf) = 120 x 10 = 1,200",
  "q (psf) = 0.5 Ka gamma H": an operator, a second `=` or a symbol after
  the value), a comparison ("< 500"), a series ("0, 1.5, 3.0"), a ratio
  ("45/55"; a fraction is read only for in and ft), a time, a date, a
  station, or a second, different unit after the value. The label stops at
  a line break (including the joins between a document block's lines,
  passed to `scan_text` as the new optional `line_breaks`), a column gap,
  the previous field's value (also one with its unit attached, "3.0ksf"), a
  sentence end or six words.
  Changes to mentions 0.14.0 already read: one written in this form now
  carries its label, and its `text`, box and `line_ids` widen to the label
  ("Bearing (psf): 2,500 psf" was the mention "2,500 psf"); if that label
  names an elevation, its kind becomes elevation; the next field's label
  spelled like a unit is no longer read as one ("P (kN): 437.0 M (kN-m):
  120.0" was 437 m and is now P: 437 kN); and "450 sq. ft." reads as 450
  ft^2 instead of raising KeyError. Every other mention is unchanged:
  checked against 0.14.0 on its own test strings, the reference library's
  text and the repositories' Markdown.

- **`ReviewToolkit` takes a `look` (app BACKLOG PL-29 (a)).** Beside
  `resolve_source`, a host may pass `look`: `(image, question, kind) -> the
  model's text`. planlens still makes no model call and gains no
  dependency. With no look, a tool that needs one is not offered
  (`ReviewToolkit.LOOK_TOOLS`, empty for the toolkit's own seventeen tools,
  whose surface is unchanged; `planlens.review.specs.LOOK_TOOLS` for the
  host layer).

- **`planlens.review`: the app's document tools, moved in (app BACKLOG
  PL-29 (a), app split step 9a).** The GeotechStaffEngineer app's document
  tools that only wrapped planlens now live here: one toolkit per
  conversation, page-number conventions and viewer pages, DXF reads, and
  writing, removing, placing and checking markups on a copy
  (`conversation`, `marked_copy`); the markup check (`markup_check`);
  `find_like` with every candidate read by the look (`find_like`); page
  numbers (`page_numbers`); and the frame conversions, tiles, zoom windows
  and turned-lettering geometry of the app's `vision_view` (`frames`).
  What the app used to import is passed in one `ReviewHost`: the source
  resolver, the look, the working folder, the signer, where the markup
  check keeps its verdicts, the time budget, and optional hooks (image
  decoding, Word/Excel reading, a crop renderer sized to the host's model,
  `find_like`'s own resolver). It is installed for the process
  (`planlens.review.configure`) or for one conversation
  (`planlens.review.call(..., host=)`, `with planlens.review.using(...)`),
  so a host serving several people at once gives each conversation its own
  look and signer; `using(look=None)` is no look for that conversation.
  `planlens.review.tool_specs()` gives
  the ten tools' specs word for word as the app shows them, checked against
  the app's own capture; `planlens.review.call()` runs them. Behaviour is
  the app's; nothing in the app changes until its part (b).

## 0.14.0 — 2026-11-04

- **A depth scale printed as tick-flanked numerals reads as depths (app
  BACKLOG PL-35, RI-159).** A scanned log form can print each depth numeral
  between two short ticks; optical text gives "-1-", "-2-", the leading tick
  was read as a minus sign, and every depth on the page came out negated.
  `scalefinder.tick_flanked` and `log_grid` now fit such a run unsigned where
  that keeps at least as many labels as the signed reading, unless the header
  over the band says elevation (provenance `tick_flanked`); a run that already
  rises as read is left alone. A scale read from the pixels that falls down
  the page is never the depth ruler (the rule the vector path already kept):
  under an elevation header it becomes the page's elevation ruler, otherwise
  it is left unused with a warning. A below-datum elevation scale beside a
  depth scale is never taken as the depth ruler.

- **A letterhead's telephone, fax or box number never names an exploration
  (app BACKLOG RI-156).** A results sheet's letterhead folded to "TEL 55 ...",
  the shape of a hole id, so every such page was named a hole. The whole
  letterhead line holding a telephone or fax number is now set aside before
  an exploration id is read; "BH-5 CORE BOX 1" still reads BH-5.

- **numpy floor 1.26 (app BACKLOG INF-53).** Foundry's transforms repos hold
  numpy at 1.26.4; planlens uses no name numpy 2 added and the full suite
  passes on 1.26.4 with OpenCV 4.11.0.86 (OpenCV 4.12 and later need numpy 2).

- **`import pymupdf`, not the deprecated `fitz` name (app BACKLOG INF-19).**

- **Plan locations (app BACKLOG PL-25).** New optional tools `plan_symbols`
  and `plan_grid` (and `planlens.document.find_plan_symbols`,
  `fit_plan_grid`, `grid_from_north`, `check_plan_points`). `plan_symbols`
  lists a vector plan's exploration symbols by drawn type (circle,
  circle-cross, circle-dot, square, diamond, triangle), fill and size, each
  centre exact from the PDF's paths in displayed page points, with the label
  beside it and a pairing confidence. `plan_grid` turns page points into a
  RIGHT-HANDED local grid from two or more control points or a north arrow +
  scale + origin, reports residuals per control, and refuses a mirrored
  control set (three or more points off a line) unless
  `on_mirror="warn"`. No existing number moves. Measured on a real site plan
  (257,000 paths): the 53 boring symbols found in their four sizes, 8 s for
  the page (473 s before the review bucketed segments round each symbol);
  its IDs are drawn as strokes, so it pairs no labels and says so. Long
  results are cut to fit: `styles` to 24 taken in turn from each shape (that
  sheet drew 390, nearly all arrowhead triangles), `plan_grid`'s points with
  a `truncated` note.

- **A markup-only divider page starts and titles a segment (PL-02).** A tab
  with no text layer whose only words are a FreeText or Stamp markup of at
  most 8 words ("APPENDIX B") now gets that `divider_title` (evidence
  `divider_from_markup`), so the segment starts there and carries the title.
  Before: such a page joined the previous segment, untitled. A callout
  (`/IT /FreeTextCallout`) or a markup in a reply thread does not count: on
  a scanned page a reviewer's "Figures need a scale bar" otherwise titled a
  segment.

- **Stable markup ids, an atomic save, `ReviewToolkit.forget` (PL-06).**
  `Markup.uid` (`p3.n<NM>` from the annotation's `/NM`, else `p3.h<hash>`)
  survives a re-read and the deletion of an earlier markup; `id` stays
  positional, and `reply_to` takes either. Every annotation `write_markups`
  adds gets its own `/NM` (`planlens-<16 hex>`): PyMuPDF's `fitz-A<n>` takes
  the first free number, so a mark written after a deletion had the deleted
  one's uid. `write_markups` writes to a
  temporary file beside the output and renames it over, so a failed save
  leaves the last good copy. `ReviewToolkit.forget(path)` closes every
  handle opened from a file and drops it, for a host that rewrites or deletes
  that file.

- **Tables read the same on PyMuPDF 2.0 as on 1.x, and the `<2` cap is
  lifted (app BACKLOG INF-17).** PyMuPDF 2.0 (2026-10-19) imports
  `pymupdf4llm` and its ONNX layout analyser inside `import pymupdf`. The
  first turns PyMuPDF's ascender/descender corrections off for the whole
  process, so a character box hugs its glyph: in a ruled table "A-1" read
  "A1\n-", "4.75" read "475\n." and "3 in" read "3in". The second makes
  `find_tables()` keep only the ruled tables the model also boxed: two ruled
  tables side by side read as one. The new `planlens.pymupdf_settings`
  reads tables on the ruling lines alone (`use_layout=False` where PyMuPDF
  knows the option) with the corrections on for the duration of the read,
  then puts back the setting it found; the text-layer reads use the same
  guard. On 1.x nothing changes. The suite passes on 1.27.2.3, 1.28.2 and
  2.0. The floor rises from 1.23 to 1.27.2: 1.23 was never true (1.23.26
  fails 87 tests in just five files, on `add_freetext_annot(callout=)` and display-list
  text pages). Note: 2.0 also brings `onnxruntime`,
  `networkx`, `pyyaml`, `psutil`, `tabulate`, `pymupdf4llm` and
  `pymupdf-layout` into every install, and `import pymupdf` takes about
  1 s and 90 MB more while it loads the layout model.

- **planlens' PDF reads run one at a time across threads.** PyMuPDF keeps
  its glyph-box switches as process globals and does not support threads;
  the app reads documents on parallel tool threads. Two table reads on two
  threads (1.x and 2.x alike) left the small-glyph-heights switch on for the
  process, because `find_tables()` flips it and puts back what it found and
  the two save-and-restores interleaved: every later line box came back a
  font size high (10.0 pt where 13.74 is the line). They also left
  `sys.stdout` on `extract_tables`' dead advisory buffer, so nothing the
  process printed afterwards was seen. `pymupdf_settings.line_boxes()` now
  holds a process-wide lock for the read (a nested read on the same thread
  shares it).

- **`log_grid` reads each sample's interval off its drawn box, and a long
  log comes back whole (BACKLOG PL-24).** On many logs a sample is a box in
  the sample columns, drawn against the depth scale, with no depth printed
  as a number. `LogGrid.samples` (and the tool's `samples`) gives each box's
  top and bottom read through the log's own ruler, with their +/-, how the
  lines were found (vector or scan pixels), which side is the sheet's own
  edge, and what the sample columns print inside (number, type, recovery,
  blows). DESIGN.md, "Samples". The tool's rows are now compact by default,
  `[depth, column, text]` grouped by page, without the lines a layer, a
  ruler or a sample already holds (`row_detail="full"` keeps the old rows),
  so a long log fits one result where it used to stop a few metres down;
  `rows_note` says whether every row is
  there and, when not, which depths and pages are left and the `offset`
  that returns them. The layers and samples always cover the whole log.
- **Different drawing sheets are no longer called duplicates (BACKLOG
  PL-07).** On the review suite's 24-sheet set, lettered in strokes with no
  text layer, `duplicate_pages` named 22 of 24 sheets: the text rule keyed a
  page on its kind, words and path count, and with no words the path count
  was the key. Now the words name a repeat only when the page has
  `TEXT_DUP_MIN_WORDS` (15) of its own outside the header and footer bands,
  a page with fewer is compared by its picture, and EVERY nominated repeat
  must render the same at about 36 dpi (`imagehash.fine_grid` /
  `same_picture`): a page placed twice is identical pixel for pixel, while a
  sheet and its revision with one small tag changed (0-1 bits apart on the
  256-bit hash) differ by 56 grey levels or more. 22 → 0 on that set; every
  repeat the tests place twice (a report page, a scan, a laboratory sheet, a
  drawing sheet) is still caught. `duplicate_of` names the earliest page
  whatever order pages are read in. DESIGN.md, "Distinct sheets are not
  repeats".
- **The duplicate-mark note says a repeat may hide an unmarked thing
  (BACKLOG DR-17).** `annotate_document`'s `duplicates_note` now says that
  when the marks were meant for that many different things, a repeat
  usually means one of them is still unmarked, and to mark that one in
  place of the repeat.

## 0.13.0 — 2026-10-09

- **A callout's aim ignores markups drawn after it (2026-10-09, the app's
  live smoke wave 3).** `extract_annotations` judged what an original
  callout is "aimed at" against every markup on the page, including boxes a
  reviewer (or the app) added later, so a callout read as pointing at the
  new box. The aim now considers only markups drawn earlier (by date, else
  by order in the PDF) and the content under the leader.

- **Markups on rotated pages, and labels that read with the page
  (2026-10-09, the app's live smoke wave 2a).**
  - **Rotated pages.** `markup_writer` rotated the page box a second time,
    so on 90 and 270 degree pages labels, circles and callout boxes landed
    away from their marks (labels on a sheet's title text). The writer now
    uses `page.rect` as it is. Tests write every mark kind on 0/90/180/270
    pages and read each back with `markups()`.
  - **Label reading direction and placement.** A label reads the way the
    page's nearby text reads. A new optional `label_reads` (up/down) covers
    pages with no text layer. A label goes to the side of its mark that
    covers the least drawing.
  - **`measure` on a point of a plan with a scale** says `scale_known: true`,
    names the scale, and points to `kind='distance'` with `to=`.

- **Markups and `find_like` after the Foundry brief 4 review (2026-10-07).**
  Each changes behaviour an agent sees, and is to be measured live before it
  ships.
  - **`find_like`: linework through the example is not the mark.** Ink that
    runs straight through the example box and on past its edge (a grid line
    under the lettering, a wall, a rule, a leader's shoulder) is left out of
    the template (`findlike._crossing_lines`), and the result's `example`
    says how much (`linework_left_out`). On the tag fixture the callout whose
    lettering sits on a heavy grid line gave 367 and 400 candidates as its
    own example; now 54-67, every callout found. A clean example's template
    is unchanged; a box holding only a line is refused.
  - **`write_markups` reads the obvious guesses.** A `color` / `colour`
    (each kind has its own colour), kinds `comment` / `text` (a sticky note)
    and the other names in `KIND_ALIASES`, and an `anchor` object holding the
    anchor are read as what they mean, with a note per markup in
    `WriteReport.adjusted`, instead of refusing the whole call.
  - **`target`** on a markup: what the mark is on, in a few words or as
    printed — for a placement check to compare with when the comment is a
    request rather than the thing's name. Not drawn.
  - **One thing marked twice is flagged**: `WriteReport.duplicates`
    (`duplicate_marks`) lists marks of one kind saying the same thing whose
    boxes overlap by more than half, and the `annotate_document` result says
    what to do about them.
  - The `render_page` / `render_region` tool descriptions say a `dpi` only
    makes the image smaller.

- **Visual scales: geometry says where, the caller says what.** A page's own
  scales are found from its drawing, so a position read off a scan, a chart
  or a plan comes back as a value with its +/-, its provenance and what it
  snapped to. numpy and PyMuPDF only (no OpenCV, no scipy); planlens still
  never calls a model.
  - **`planlens.document.scales`** — the `Scale` primitive: a fitted map from
    a position along a (deskewed) axis to a quantity, linear or log10, with
    its anchors, residual, anchor rule, confidence and a 95 % +/- (the fit's
    prediction error at the point, the anchor rule's allowance and the
    position's own error). `Reading` carries value, +/-, unit, confidence and
    a display rounded no finer than the print. Adapters from a ruler, a PDF
    viewport, a stated scale and two points; `fit_points` / `fit_labels`
    refuse uneven runs, drop ONE misread label and name it, and refuse two.
  - **`planlens.document.raster`** — page pixels as geometry: render with a
    megapixel cap, Otsu and a permissive line mask, skew from the long rules,
    solid and dashed lines to a fraction of a pixel (dashes must be regular
    and stand alone: a row of text is not a dashed rule), components, text
    blobs, solid markers by eroded cores, column runs. `findlike`'s `_ink`
    moved here.
  - **`planlens.document.scalefinder.find_scales(doc, page, values=None)`** —
    every scale on a page as a `PageScales` of frames: depth rulers on logs
    (from text, OCR / Azure DI text, or label BLOBS on a scan with no text);
    gridded, dotted (by projection) and tick-only plots, log axes found from
    the decade pattern of their gridlines alone; profiles (stations and
    elevations as separate scales); plans (stored /VP viewports, graphic
    bars, stated notes, N/E grids) compared with each other, stored > bar >
    stated, agreeing within 2 % or flagged. Labels are tied to what they mark
    by an anchor rule — ticks beside the labels, else frame lines on round
    values (the labels' constant offset measured and taken out), else the
    label centre with an allowance — and the rule is recorded. A scan with no
    text comes back with `needs_values` and the label boxes; the caller reads
    them and passes `values`. A sketch not drawn to scale is refused.
    The finders do not assume where a column sits: the depth column is the
    one whose blobs step evenly down the body of the form.
  - **`planlens.document.measuring.measure(doc, page, where, kind, ...)`** —
    snap a rough box to the drawn thing near it (`line`, `lines`, `point`,
    `edge`, `curve` at an axis value, `distance` to a second box, `text`) and
    read it through the page's scale. One candidate is taken; two or more are
    listed and none chosen; a window of 25 pt or more (or a small mark asked
    of a wide view) lists and never snaps; nothing to snap to reads the box
    itself with its location error; no scale means page points, said plainly.
  - **`log_grid` reads scanned logs.** Its raster leg finds the columns from
    the rules, the ruler from the label blobs (`needs_values` /
    `values={page: [...]}`), the anchor rule and every stratum line, solid or
    dashed, each layer top with its +/- and evidence; OCR or DI text is
    placed through the fitted scale. On vector logs a ruler whose labels have
    ticks beside them is refitted through the ticks, and one whose labels sit
    consistently off the frame lines by 0.75 pt or more has that offset taken
    out; otherwise it is left exactly as it was. `LogGrid.needs_values`,
    `.scales`, `Ruler.plus_minus`, `Layer.plus_minus` / `.evidence`.
  - **`Quantity.plus_minus`** (absolute, 95 %), carried through `scaled`,
    `to`, `range`, `to_dict` and `__str__`.
  - **A `measure` tool** in `ReviewToolkit` and the MCP server: no box lists
    the page's scales and what they wait for; a `bbox` or a `view` +
    `image_box` (pad defaulting to the view's location error) measures;
    mistakes come back as instructions; every result fits the size limit.
  - **`planlens.testing.visual_scale_fixtures`** — synthetic pages with every
    answer stated: 20 log variants (vector, scan, OCR, Azure DI, rotated 270,
    feet, continuation, unframed, dashed, ticks, regular sample numbers), a
    pit sketch not to scale, 12 plot variants (grading, ticks only, dotted,
    reversed, log y, two charts, a broken gridline; vector and scan), a
    profile, semilog / log-log chart families and 7 plan variants (note and
    bar, ticks bar, stored viewport, N/E grid, re-plotted at half size,
    scans).
  - **Measured.** The no-model harness (in the app repository,
    `module_work/scales_harness/`) over 48 fixtures and four rough-box
    regimes: 4,404 readings, 99.93 % inside their +/-, 0 wrong snaps without
    alternatives, 2 of 2 sketches refused, a single misread label dropped 6
    of 6 and two refused 6 of 6. On a private scanned report (counts and
    error sizes only): ten log sheets, 10 of 10 labels found on each, 32 of
    32 stratum lines found with no extra, error median 0.007 m and largest
    0.018 m against +/- about 0.018 m; four vector sheets tied to their ticks
    (labels 0.12 pt off them, layer tops moved 0.002 m); two pit sketches
    refused; twelve grading sheets read, every plotted point within 0.4 % of
    its printed table value and 0.01 of a decade in size.
  - **For the app's side (steps 6-8, 2026-10-08):**
    - `log_grid` the TOOL takes `values={page: [...]}` and says
      `needs_values` (with a note) first, so a scanned log's labels can be
      read by the caller and the call repeated; its spec says so.
    - Label values may be given **as printed** (`"1.0"`, `"12+50"`): they
      are parsed (`scalefinder.label_values`) and the print's resolution
      kept, so a reading read through them is never written finer than the
      print. A plain number still works.
    - A `values` list of the wrong length is refused with the counts
      ("8 value(s) for 10 label box(es)"), on the scale and in `log_grid`'s
      warnings, instead of looking as if none had been given.
    - **Speed** (worst private scanned page 13.7 s -> 6.9 s for the whole
      page; a second box on a page 0.3-0.6 s): the decade-pattern fallback
      (`scales._log_decades_by_pairs`) is vectorised with numpy and gives
      the same answer to the bit (pinned against the old loop); the page's
      closed frames, the ink projected across each, the ticks on each and
      each run's axis model are remembered on the page; and `measure`
      looks for plot frames only among those holding its box
      (`find_scales(near=...)`; a whole-page result already made serves
      any box).

## 0.12.0 — 2026-10-08

Released from branch `release/0.12.0` (cut from 08a1d53). Measured before
release on Palantir Foundry (the app's brief 4, GPT-5.4 and GPT-5.6 Sol,
0.12.0rc1): marks placed from zooms landed 0.1-3.8 pt from their tags,
quote anchors on a CAD notes column landed on their line, and `find_like`
on the numpy matcher gave the same hits as OpenCV. The visual-scales work
above came after it and is not in 0.12.0.

- **Marks land where the thing is (live check on Funhouse, 2026-10-07).**
  - **A `view` + `image_box` anchor is judged by the view it came from.** A
    box read off a rendered image is only as good as the view: boxes read
    off whole-sheet images were measured 14-90 pt from 10 pt tags (GPT-5.4
    and GPT-5.6), boxes read off views of 80-350 pt 0.2-5 pt. `write_markups`
    now SKIPS, with the reason and what to do, a mark whose box was read off
    a view wider than `VIEW_ANCHOR_MAX_PT` (300 pt) when the mark is under
    `VIEW_ANCHOR_MIN_FRACTION` (a quarter) of the view's longer side, and a
    mark whose `image_box` is the whole view (`WHOLE_VIEW_FRACTION`, 95 % both
    ways — an agent passed `[0, 0, 999, 999]` of a zoom and got a ring round
    the window). Per mark; the rest still go on. A callout's box beside its
    `points_at` only places its text and is not judged. `MarkupSpec` keeps
    `view` and `image_box` beside the converted `bbox`.
  - **A quote on a multi-line CAD block lands on its own line.** A notes
    column stored as ONE hidden SHX string has one box and no word boxes, so
    a quote from note 4 was anchored at the column's left edge, half-way
    down: 50-80 pt above the quoted line on sheet 10.31A. The rows of ink
    inside the object's box (rendered grey, annotations off) now say where
    the printed lines are, and the quote's place in the string, weighed by
    how much lettering each row holds, says which it is on; AutoCAD's habit
    of storing a hanging-indent paragraph's first line twice is undone first.
    On 10.31A all eight test quotes land on their own row, and the 8.33 %
    callout now points at (60, 227) on the line at y 224-230. A one-row
    object, or lettering that does not run in rows across the box, keeps the
    old anchor.
  - **A sticky note hangs from its spot on a rotated page.** On `/Rotate`
    90, 180 and 270 MuPDF hung the icon one icon size (16 pt) right, down or
    both of the spot; the displayed box is now read back and corrected.
  - The `annotate_document` description says to anchor a found thing by the
    view and image_box of a ZOOMED look in which it is legible.

- **`find_like` runs where OpenCV cannot load.** On every government host
  this runs on (Palantir Foundry, Funhouse/Databricks), the OpenCV wheel's
  bundled OpenSSL fails the FIPS self-test and aborts the interpreter, so
  since 0.11.0 `find_like` raised `ImportError` there and hosts hid it: it had
  never run where its users are (a live check on 2026-10-07 had GPT-5.4
  placing circles 40-80 pt off tags it could have had exact boxes for). It
  now has a second matcher in numpy alone that computes the same score as
  OpenCV's `matchTemplate(TM_CCOEFF_NORMED)`: the page in overlapping FFT
  tiles correlated with the zero-mean example (the numerator outright),
  window sums and sums of squares from integral images (exact integers),
  windows with no contrast scored 0, OpenCV's hill-top rule inside each tile,
  and a half turn as a convolution with the quarter turn's spectrum. The
  example's scales come from a numpy port of `cv2.resize` (area shrink
  pixel-exact, bilinear enlargement within one grey level on under 1 % of
  pixels), and the contact sheets are drawn with numpy and PyMuPDF.
  **Measured against OpenCV** (2026-10-07, every search at the defaults: 13
  scales x 4 turns, 150 dpi): the same hits and the same callout / legend /
  unanchored counts on the 3-sheet tag fixture (219 hits), the app suite's
  24-sheet set (1,705) and a 34x22 in sheet of four tiled fixtures (294);
  scores within 3.9e-5 (mean 6e-7). Only hits whose scores TIE exactly (the
  legend repeats the same strokes) can come back in another order: float32
  and float64 break a tie differently. Seconds a page, best of rounds on one
  laptop:

  | set | OpenCV, 1 worker | numpy, 1 worker | OpenCV, 4 workers | numpy, 4 workers |
  |---|---|---|---|---|
  | 3 sheets 11x17 (4.2 MP) | 6.2 | 8.2 | 4.4 | 7.0 |
  | 24 sheets 11x17 | 7.6 | 7.9 | 3.4 | 5.4 |
  | 1 sheet 34x22 in (16.8 MP) | 24.6 | 30.3 | — | — |

  Beyond the page raster itself, the numpy matcher's working memory is one
  FFT tile and the template spectra of one scale per page worker, whatever
  the page size.
  - **Choosing:** `PLANLENS_FINDLIKE_BACKEND` = `auto` (default: OpenCV where
    `planlens.opencv.available()` says it loads, numpy otherwise) | `numpy` |
    `opencv`; `find_like(..., backend=)` and `like_sheets(..., backend=)`
    override it, and the result carries `"backend"`. OpenCV asked for by name
    where it cannot load raises `ImportError` with the reason.
  - **Asking:** `planlens.document.findlike.available() -> (ok, reason)` says
    whether a search can run here at all: true wherever numpy and PyMuPDF
    are; false only when the switch asks for OpenCV by name and it cannot
    load, or names no matcher. It does not test-load OpenCV unless asked for
    it by name. `resolve_backend()` names the matcher a search would use.
  - A box inside solid ink (no paper in the example) is refused with a
    `ValueError`; OpenCV scored such a template 1 against every window.
  - The OpenCV path returns exactly what 0.11.0 returned (checked hit for
    hit). Only `find_like` changed: the raster drawing-IR leg and OCR still
    need OpenCV and still raise `ImportError` on those hosts.

## 0.11.0 — 2026-10-04

- **OpenCV is test-loaded before it is loaded** (`planlens.opencv`). On a
  host whose OpenSSL enforces FIPS mode, loading OpenCV's native library
  aborts the interpreter (Palantir Foundry, 2026-10-03: exit -6 from
  `find_like`), with no exception to catch. Before the first import in a
  process, `planlens.opencv.available()` tries it in a child interpreter; if
  the child dies, `find_like`, the raster IR leg and OCR raise `ImportError`
  with the reason instead, and a host can leave those tools out.
  `PLANLENS_CV2_PROBE=0` imports directly.
- **A markup goes where the tool said the thing is, not where a model
  guessed.** A field session (2026-10-01) asked for red circles round tags an
  agent had found by looking; the circles went on at coordinates the agent
  wrote from nothing, nowhere near the tags, and an earlier box was ~50 pt off
  from the agent's own conversion of a vision result's 0-999 box. So:
  - a markup can be anchored by **`view` + `image_box`** — the rect a rendered
    image shows and the thing's box on the 0-999 grid over it, exactly as a
    look reports them — and `write_markups` converts it
    (`image_box_to_page`); no arithmetic is left to the caller;
  - **`box`** and **`page_bbox`** are accepted as names for `bbox` (an agent
    sent `box` twice and lost a call each time); a box given two ways, or a
    `view` without its `image_box`, is refused with the reason;
  - the tool description says never to place a mark at a location that did
    not come from a tool result for that page.
- **`circle` markups and visible labels.** `kind: "circle"` draws a red ring
  (a PDF Circle annotation) through the corners of the box it is given, so
  the whole box is inside it, at least 14 pt across. A box, circle or
  highlight can carry a **`label`**: a few words drawn ON the page beside the
  mark, as a borderless FreeText tied to it by `/IRT` + `/RT /Group` (the
  PDF's "one markup" link; planlens reads it back as reply-linked to the
  mark). PyMuPDF writes a default leader (`/CL`) on every FreeText it
  creates; a label carries none, so it is not read back as a callout aimed at
  the page corner. Written rows now report a circle's `target` (the box it
  was drawn round) and a label's `label_bbox`.
- **The drawing-sheet advice names no tool it cannot vouch for.** Every
  `! look:` line on a drawing sheet ended "and use drawing-geometry tools for
  measurements" — tools the toolkit does not offer and a host may not have
  (the app's Document Review page has none), so the line sent a model after
  a tool that was not there. It now says only what is true of the page: the
  text lines are labels in drafting order; view the sheet or a region of it.

## 0.10.1 — 2026-09-26

- **`find_like` is one optional tool, not a workflow.** 0.10.0's render note
  for a page whose lettering is not in its text layer told the model to
  "box ONE copy and call find_like" on every such sheet — a special-purpose
  search pushed from every drawing render. The note now says only what is
  true of the page (text search cannot see it; zoom to read small lettering;
  never conclude absence from a whole-sheet view), and the tool's spec says
  when it applies: when every occurrence of one repeated mark across many
  sheets is wanted.

## 0.10.0 — 2026-09-25

- **Find every copy of one mark — `find_like`.** A reviewer asked a real
  85-sheet security set where the "GCE" penetrations are. Its 0.06 in
  lettering is drawn as strokes (AutoCAD SHX): no text layer to search, and 4
  px tall in a whole-sheet image, where a vision model read GCE as QCE and
  found none of 34. CAD draws its lettering the same way every time, so
  `Document.find_like(page, bbox, pages)` (and the tool `find_like`, over
  MCP with the rest) takes a box round ONE copy and image-matches it on every
  page at 13 scales (0.5x-2x — a legend is often lettered larger) and four
  rotations, peak-only and with fragment-aware merging, in about 2 s a sheet.
  Each hit is labelled from the drawing's own geometry: **legend** (a ruled
  row, or the same place on most same-size sheets), **callout** (a drawn path
  with a vertex at the tag reaching away from it — `points_to` is its far
  vertex, the place the tag is about) or **unanchored**. Matching cannot tell
  GCE from GCG, so hits are candidates: `Document.like_sheets(hits)` makes
  numbered, upright, enlarged contact sheets for a vision model to read. On
  the new stroke-lettered fixture (`planlens.testing.tag_fixtures`): every
  on-plan GCE found once, every leader tip within 0.07 pt, the legend set
  apart, and a legend example drawn 40 % larger still finds the plan's tags.
- **`original` whenever it is honoured.** `budget_from_probe` only offered
  `original` for a patch-model `high`; Funhouse's GPT-5.4 caps `high` like a
  tile model yet keeps the whole image at `original` (714 / 714 / 4,234
  tokens, measured 2026-09-25), so it was sent 768 px images when 2,560 were
  there for the asking.
- **Lettering drawn as lines is said out loud.** `text_size` ignores text
  under 2 pt and needs 40 characters of lettering (a stroked sheet's stray
  microscopic text had reported "0.6 pt"); renders report `text_chars`; and a
  render of a page whose lettering is not in its text layer says so and
  points at `find_like` and zooming, instead of at a text layer it does not
  have.

## 0.9.0 — 2026-09-24

- **Which budget is a fact about the model, and a deployment name is an
  alias.** Found on the first Tiny Apps run: `tinyapp-gpt-medium` is
  GPT-5.1, a TILE model that cuts every image to 768 px on its short side and
  ACCEPTS `detail="original"` only to ignore it. New in
  `planlens.document.budget`: `budget_for_model(name)` looks a model name up
  (the name a response says answered, never an alias), and
  `budget_from_probe(small_high, large_high, large_original)` reads the
  budget off the image tokens of three blank squares — tile, 2,500-patch or
  6,144-patch, and whether `original` is really honoured — by RATIOS, so a
  model's token multiplier cancels and a model no table knows still works.
  New budget `gpt-5.2-high` (GPT-5.2 / GPT-4.1-mini: 2048 px, 6,144 patches).
- **Too small to read, said out loud.** `Document.text_size(page)` is how
  tall the page's small lettering is (the character-weighted 25th percentile
  of its line heights); every render's info carries `text_px`, that lettering
  in the image's pixels; and the toolkit's render notes warn below 12 px —
  read the words from the text layer, zoom on a window about N pt across
  (N from the lettering and the budget: `legible_window`), and do not call
  the page unreadable before both. On the bridge sheet that prompted it, 5 pt
  lettering arrived at 4.8 px on GPT-5.1; a 238 pt zoom brings it to 16 px.

## 0.8.0 — 2026-09-23

- **Renders sized to the model that looks at them.** New
  `planlens.document.budget`: named image budgets (`openai-high`,
  `openai-original`, `gpt-4.1-high`, `claude`, `claude-hires`) with the
  published limits, `fit_size` and `image_box_to_page`.
  `Document.render(budget=...)` makes the largest image the model reads without
  shrinking it, and re-renders a region from the PDF to fill it.
  `ReviewToolkit(image_budget=..., image_format=...)` applies it to
  `render_page` / `render_region` / `render()`. The default is unchanged.
- **Zoom on what was seen.** `render_region` also takes `image` (an earlier
  render's `image_path`) plus `image_box` in `px` or `norm1000` (a 0-999
  grid). Every render's note states the image's pixel size, the top-left
  origin and the box convention for the model's family.
- **`fmt="auto"`** keeps the smaller of PNG and JPEG: PNG for vector drawings,
  JPEG for scans. The MCP server sends a JPEG as `image/jpeg`, and gains
  `--image-budget` / `--image-format` so a host sizes the pictures to the
  model it runs.
- **Fixed:** a render now IS the size its info reports. A whole-number dpi
  made the "2000 px" page 2016 px, and the outward-rounded pixel rect could
  pass `max_pixels`.

## 0.7.0 — 2026-09-22

- **The review goes back onto the PDF.** planlens has read a reviewer's
  markups since 0.3.0; it can now write them. New
  `planlens.document.markup_writer.write_markups(source, output, markups)` and
  the tool `annotate_document` beside it (over MCP with the rest): a caller
  hands over a list of small specs — a sticky NOTE, a HIGHLIGHT over the words
  quoted, a BOX round a region, a CALLOUT with a leader pointing at a spot, or
  a REPLY threaded onto an existing comment — and gets a NEW PDF whose
  annotations Bluebeam and Acrobat list beside a person's. **Every markup is
  anchored, never placed by eye.** A comment about text names the words: they
  are found exactly first and then through the same fuzzy fallback
  `search_document` offers, and the line's own word boxes narrow the highlight
  to the words quoted rather than painting the whole column. A comment about a
  drawing takes a box or a point in the displayed frame — the frame
  `read_document(with_locations=true)`, a markup and `render_region` all
  already speak, so a box goes back on with no conversion, on a `/Rotate 90`
  sheet as on a portrait page. **A quote nobody can find is REFUSED with a
  reason and named in the report**, because a comment on the wrong words is
  worse than a comment the caller is told did not go on. The source file is
  never opened for writing and `output == source` is an error; a second call to
  the same `output` adds to the first call's file.
- **What the writer reports is what the READER will see.** Every written markup
  carries the box `Document.markups()` gives back for it, not the one that was
  asked for: a Square is placed 1 pt smaller each way so that MuPDF's own
  padding lands it exactly where it was asked for, while a Highlight's rect
  keeps the appearance margin around its quads (shrinking them would stop the
  highlight covering the words) and a callout's rect encloses its leader, as
  the PDF specification asks. A callout's text is written with
  `rotate=page.rotation`: a FreeText lays its text out in the UNROTATED box, so
  on a `/Rotate 90` sheet the comment came out sideways and clipped to its
  first few words — with the rotation set, the rendered callout is
  pixel-identical to the same callout on an unrotated page, measured at
  /Rotate 0, 90, 180 and 270.
- **`--root` now confines writing as well as reading.** The MCP server's one
  new tool writes a file, so `ReviewToolkit` gained `output_root`: with one
  set, a relative `output_path` resolves inside that tree and anything
  escaping it is refused. Without one a relative path goes beside the rendered
  images and an absolute path is honoured, because a host that names one has
  already decided where its files belong. `ReviewToolkit(author=...)` is who
  a comment is signed by when the call names nobody.

## 0.6.0 — 2026-09-17

The boring-log release: a ruled log form is read as the coordinate system it
is, and a line a form draws twice is returned once.

- **A rule drawn in pieces is one rule.** A form's lines are very often not
  single strokes: the line under a header row is drawn once per stretch
  between the columns it has to skip, so on one corpus template it arrives as
  four collinear pieces with a 14 pt gap where a narrow column's tick marks
  live. Measured stroke by stroke no piece crossed the form, the page looked
  as though it had no line under its header at all, and every column on three
  such sheets came back unnamed. Collinear pieces sharing a coordinate and
  leaving a gap no wider than one narrow column are now joined before any
  length is measured — for column edges, for the header band and for stratum
  lines alike.
- **A dash after a letter names a sample and is not a minus.** "S-7" is
  sample seven, not minus seven. A dash between digits was already a
  separator ("5-9-12"); a dash after a letter is one too, and only a dash
  that starts a number, or follows a space, is a sign.

- **A line drawn twice is one line.** Some forms and printer drivers draw a
  string a second time at the same place to fake a bold weight.
  `planlens.document` now returns it once, dropped in TEXT EXTRACTION rather
  than in any one reader, because counting it twice doubles a page's words,
  returns two search hits for one occurrence and hands a model "9 9 10 10"
  where the page reads 9, 10. The page map reports how many were dropped as
  `n_overprinted_lines`. Measured over a PRIVATE 7,829-page corpus of 38
  geotechnical reports, which is not in this repository: 4,751 such lines on
  523 pages of at least twelve reports, up to 2.5 per cent of a report's
  lines. Nothing published moved as a result — re-scoring the page-role rules
  over the same 4,147 hand-labelled pages afterwards returned every rate
  identical, held-out accuracy 0.880 included. For `log_grid` it was fatal
  rather than untidy — "5, 5, 10, 10, 15, 15" holds no strictly rising run of
  three, so the depth scale was refused and the sheet came back with no
  depths at all.
- **A title block never names a column.** A header candidate must lie inside
  the column it would name: a line that crosses column boundaries is the form
  talking about the SHEET, not about that column, and reading one as a
  column's name renamed a depth scale after an elevation. Such a line is not
  discarded — `fields` still reads it.

- **A boring log read as the grid it is.** New
  `planlens.document.loggrid.log_grid(doc, pages)`, and the tool `log_grid`
  beside it (over MCP with the rest). Give it the pages of ONE log — its
  continuation sheets included, as `document_roles` already groups them — and
  it returns the COLUMNS with their x bands and what the page's own header
  calls each of them over 22 canonical names in English, French and Spanish;
  the depth RULER fitted to the printed scale, with its unit and the residual
  of the fit; every remaining line of text as a ROW carrying its column, its
  depth, the depth range its box covers, its numbers and its box; the LAYERS
  the description column is cut into; and the FIELDS printed outside the body
  (boring number, ground surface elevation, dates, hammer type, driller,
  total depth, groundwater). No templates and no trained model: the columns
  come from the ruling lines the form is drawn with, the ruler from the one
  band of numbers that steps evenly down the page, the layers from stratum
  rules, printed depth ticks and a classification symbol that has been proved
  top-aligned first. Values come back AS PRINTED and are never parsed into a
  meaning — a blow record stays `"5-9-12"` and an N value `"N=21"` — because
  naming the column and fixing the depth is the whole job and what a value
  means needs the page image anyway. **A page whose ruler cannot be found
  returns its cells with no depths and says so in `warnings`**, along with a
  scan's softer column edges, a page stored rotated, a diagonal watermark
  left out, a unit the page never states and sheets of one log drawn at
  different scales. Measured against fifteen logs from fifteen real reports
  of a private corpus that is not in this repository, hand-transcribed into a
  private ledger: six were OPEN during development and the rules were tuned
  on them, and nine were scored BLIND. On the open six, ruler and unit 6/6,
  blow records and N values 57/57, layer tops 34/34, index values 35/36,
  header fields 63/68; on
  the blind nine, 9/9, 6/8, 50/50, 22/26, 8/17 and 33/54 — and one of those
  nine is the scanned page the optical path was built on, so read it as eight
  and a half. **The blind column is the one that forecasts anything.** One of
  the fifteen is a tabular list of borings with no depth scale on it, where
  finding no ruler and saying so IS the answer, and it is the only sheet
  without one. **No sheet of the fifteen is read at a wrong scale.** What the
  blind column is short of is the index properties, and two sheets that state
  their depth unit nowhere at all.
- **Signed numbers, and a header that outweighs a tick count.** A leading
  dash is a minus sign, not something to strip: a column of elevations below
  datum reads "-2.5, -4.0, -5.5", and throwing the signs away turned it into
  a RISING series that could be, and on one sheet was, chosen as the depth
  scale in place of the ruler the page prints. A trailing dash is still a
  tick mark ("13-"). A monotone falling series is an elevation scale and is
  only claimed under a header that says elevation. And what the header says
  now outweighs even steps and tick count together, because the columns that
  fit a straight line without being the scale are many — contact depths,
  elevations, sample numbers, a plot axis — and several carry more ticks than
  the ruler does.
- **The headers gINT's default template prints**, which many firms ship
  unchanged, are in the vocabulary: "Depth Scale (m)", "Elev. (ft)",
  "Number", "Type", "Recov. (in)", "Penetr. resist. BL/6in", "N-Value
  (Blows/ft)", "Sample Description", "MATERIAL SYMBOL", "Remarks (Drilling
  Fluid, Depth of Casing, Water Level)" and their variants. With them, a
  header now NAMES itself before it qualifies itself: the earliest phrase
  wins and the longer of two starting together, so a remarks column that
  mentions depth and a water level is a remarks column. New
  `planlens.testing.build_imperial_log` / `build_metric_log` /
  `build_log_without_ruler` build the same synthetic form on a 5 ft ruler, on
  a 1 m ruler and with no ruler at all, with the answers.
  See `planlens/document/DESIGN.md`, "Log grid".

## 0.5.0 — 2026-09-17

The what-is-this-page release: a report now says what each of its pages IS and
which of them are read together, a text layer that is there but WRONG is called
out instead of quoted as prose, and a filled-in form is no longer reported as a
copy of the sheet beside it.

- **What each page of a report IS, and the work items its pages make.** New
  `planlens.document.roles`: `page_roles(doc)` gives every page one of
  eighteen roles — narrative, figure, plan, profile, boring_log,
  test_pit_log, cpt_log, dcp_log, lab_test, field_test, calculation,
  appended_report, photos, divider, cover, letter, toc, other — with the
  evidence that decided it, and `document_items(doc)` groups those pages into
  what a reader takes in at once: one item per boring or test pit with its
  "Page 2 of 3" continuation sheets folded in, one per laboratory sheet or
  multi-page test, one per calculation printout, one for the narrative, one
  per report bound inside the report. Rules, not a trained model, over
  evidence the page map already produces: what an appendix tab STATES it
  holds, what a page's own largest type calls it, and the page's shape. A
  report bound into an appendix takes every one of its pages whatever they
  look like, and its extent is found from the appendix lettering it restarts
  and the outer document resumes. Served to a model as the tool
  `document_roles` (and over MCP with the rest). Measured against 4,147
  hand-labelled pages of 14 real geotechnical reports: page accuracy 0.92 on
  the nine the rules were developed on and 0.88 on the five set aside, and on
  those development reports, precision/recall 0.95 / 0.92 boring_log, 0.95 /
  0.89 test_pit_log, 0.96 / 0.99 lab_test, 0.98 / 0.95 narrative, 1.00 / 0.99
  calculation. Neither figure is held out — the rules had been tuned against
  all fourteen — so read the out-of-sample one instead: **0.79**, or 0.86
  where a second label is equally defensible, on 70 pages of fourteen further
  reports never used in development. What it gets wrong is written down
  beside that: `dcp_log` recall is 0.54 on scanned forms, `other` is a
  residual rather than a class, and a page with no text at all cannot be
  placed by its title. New `planlens.testing.build_synthetic_report` builds a
  22-page report carrying eleven of those roles, with the answers.
  See `planlens/document/DESIGN.md`, "Page roles and work items".
- **What the report says about itself**, for a model that is going to review
  it. `document_outline(doc)` reads the table of contents, the lists of
  figures, tables and appendices (each entry with its number, its title and
  the page number AS PRINTED), every divider page with its text, each figure
  page's caption and the narrative's section headings in order, and matches
  each entry to the page that carries it — or leaves it at `page = None`,
  because a page index that is probably wrong is worse than an honest gap.
  `page_ledger(doc, roles)` gives one line per page — page, kind, role,
  confidence, the rule that fired, heading, running header, printed page,
  segment, text characters, text reliability, whether Azure supplied the text
  and the work item — so a 729-page report can be taken in at about 100 kB
  before anything is opened. Both ride on the `document_roles` tool as
  `outline=true` and `ledger=true`. A role a page did NOT name itself, and
  took from its appendix tab, now carries a lower confidence
  (`INHERITED_CONFIDENCE`) and says so in its evidence, because that is
  exactly the row a reviewer should check.
- **When the page and its appendix tab disagree, the page wins -- and when
  neither knows, the answer says so.** These four principles were written
  against fifty hand-labelled pages of ten reports whose misses a reviewer
  handed over (0.74 to 0.76 strict, 0.80 to 0.84 accepting alternates), and
  then scored on seventy pages of fourteen reports that stayed shut
  throughout: **0.71 to 0.79 strict, 0.77 to 0.86 accepting alternates.** A
  cue in the page's own largest
  type always beats its tab, and a cue in its running bands beats it once the
  evidence is more than a mention; the cue tables run on every page that has
  words, because a plan is measured as a form, a figure, a scan or a mixed
  page depending on how it was plotted. Prose now needs narrative evidence --
  the running band, the printed numbering or the density of prose -- rather
  than merely sitting in front of the first tab, and a document that prints
  no tab at all is marked `no_dividers` and inherits nothing. A tab naming
  several things chooses on the page's shape or answers `other` with the
  candidates listed. A page inside a bound-in report keeps
  `appended_report` and records what it is as `inner_role`. In sample this
  costs what it should: `test_pit_log` recall 0.925 to 0.885, because a tab
  no longer falls back on the first thing it names, and `narrative` recall
  0.959 to 0.948 in exchange for precision 0.965 to 0.976.

- **A page whose text layer is there and WRONG now says so.** An
  analysis-program printout bound into a report often carries a font with no
  usable Unicode map: the extraction succeeds, returns thousands of
  characters, and a large share of them are U+FFFD. The count was already in
  the page's evidence and nothing read it — the page was not `needs_ocr`, it
  was not a scan, and its transcript went to a model as prose. Measured on a
  455-page report, 22 pages are like this, 14 of them 98% undecodable. New
  `PageSummary.text_reliable` and `unmapped_fraction`: when the layer is
  unreliable the page becomes `needs_ocr` (its words must be read off the
  picture, exactly as on a scan) and so joins `pages_needing_ocr()`,
  `read_document` advice says the layer is unreliable and not to quote the
  text tools on it, the page-map row carries `text_unreliable`, and
  `open_document` reports the pages under `pages_with_unreliable_text` —
  beside `pages_without_text_layer`, not inside it, because a page with
  nothing to read and a page with the wrong thing to read need different
  answers. The threshold `MAX_UNMAPPED_FRACTION` is 0.10, measured over five
  real documents: 30 pages carrying a stray undecodable glyph sit at 0.0007 to
  0.0064 and 23 pages with a broken encoding at 0.248 and above, and the floor
  sits in the empty span between them. New
  `planlens.testing.build_unmapped_text_pdf` builds such a page for tests. See
  `planlens/document/DESIGN.md`, "An unreliable text layer".
- **Fixed: a scanned appendix could be claimed as 69 duplicates of its first
  page.** The picture hash behind `duplicate_rule == "image"` read a 9x8 grid,
  and a laboratory appendix — one printed template, a diagonal DRAFT
  watermark, and the numbers that make each sheet itself a few percent of the
  ink — is below that grid's resolution: measured on a real 202-page report,
  1,260 of the 2,628 pairs its 73 different sheets make came within the
  threshold and the closest sat at 0 bits. An ingest that skipped duplicates
  would have dropped the whole appendix. The grid is now 17x16 (256 bits, 64
  hex characters), where no two of those sheets come within 5 bits and the
  appendix draws no claim at all. Normalising the ink first, so the watermark
  and the paper tone drop out, was tried and is measurably worse; resolution,
  not contrast, is what separates two filled-in copies of one form.
  `DUP_HASH_DISTANCE` stays 2, re-derived at the new width. The emptiness
  floor changed with it: the grey RANGE of the whole grid (`MIN_GRID_SPREAD`)
  is defeated by a single printed border, which at the finer grid made two
  appendix dividers the same picture, so a page must now carry
  `MIN_CONFIDENT_BITS` (8 of 256) bits set by real contrast — measured, the
  near-blank pages of five real documents score 9 or less and every page with
  a figure, a form or a scan of one scores 10 or more. Across those five
  documents (202, 455, 97, 94 and 260 pages) the rule now claims no image
  duplicate at all, and the same page placed twice is still caught at 0 bits.
  The finer grid costs nothing: hashing 260 pages measures 1.26 s either way,
  because the cost is the render and not the grid. See
  `planlens/document/DESIGN.md`, "Duplicates on scans".

## 0.4.0 — 2026-09-16

The take-the-document-at-its-word release: the scale, the CAD layers, the fill
and the numbers a file already carries are now read rather than inferred or
lost, search forgives a letter read wrong, a page bound in twice is caught even
on a scan, and the same tools serve any MCP host.

- **An MCP server.** New `planlens.mcp_server` (`python -m
  planlens.mcp_server`, or the `planlens-mcp` console script) serves the
  review tools over the Model Context Protocol, so any host — Claude Code,
  Claude Desktop, an editor, a LangChain or deepagents program through
  `langchain-mcp-adapters` — can discover and call them with no
  planlens-specific integration code. The tool list is GENERATED from
  `ReviewToolkit.specs("plain")`, one MCP tool per spec with the same name,
  description and input schema, so it cannot drift from the toolkit. Over the
  wire the pictures travel: any result naming an image file (`render_page`,
  `render_region`, `render_page_thumbnails`) carries the PNG as image content
  beside the JSON. A toolkit error becomes an MCP tool error with its message
  and hint intact, never a dropped connection. Flags: `--max-chars` to match
  the host's result-size limit, `--vision-hint` (default names this server's
  own render tools), `--root DIR` to confine reading to one directory tree
  (`../`, absolute paths and symlinks out are refused), `--http HOST:PORT` for
  streamable HTTP instead of stdio. The server authenticates nobody — the host
  decides who may run it, and a shared deployment needs authentication from
  the platform in front of it. Optional extra `planlens[mcp]` (the official
  SDK, pinned to `mcp>=2,<3`: v1 and v2 are different APIs). See the README,
  "Use from an MCP host", and `planlens/document/DESIGN.md`, "MCP".
- **Fixed: `open_document` could exceed the host's size limit.** The result
  reserved a flat 200 characters for the parts still to come, but the segment,
  bookmark and sheet-label rows were fitted with whatever room arithmetic said
  was left, and `fit_items` always returns one row even when that row is
  bigger than the budget. One long row therefore pushed the result past the
  limit, and `call_json` replaced the whole payload with "produced N
  characters, over the limit" — leaving the model no handle and nothing to
  continue from. Observed between two limits that both looked fine: 1,000 and
  1,500 characters passed, 1,200 did not. The fixed parts are now measured
  rather than guessed at (as `find_quantities` already did), every candidate
  row block is measured as the whole result and shortened until it fits, and a
  limit too small even for the map returns the handle with a `truncated` note
  naming `document_page_map` and `document_structure`.
- **Duplicate pages on scans.** `duplicate_of` used to read a page's text and
  path count, which is exactly what a scanned page has none of, so a sheet
  bound in twice went unnoticed. New `planlens.document.imagehash` hashes the
  page's picture instead — a 9x8 grayscale render in the displayed
  orientation, adjacent columns compared, 64 bits, numpy and PyMuPDF only —
  for the pages whose text cannot decide (`needs_ocr`, `scanned`, `figure`,
  `drawing_sheet`, or under 50 characters; never a blank page). Page-map rows
  now carry `duplicate_rule`, `"text"` or `"image"`. The threshold is measured
  on a real 260-page submittal and the ten public sheets, and the rule is
  deliberately narrow: it finds a page PLACED twice, not a page scanned twice,
  it never overrules a page's own words, and it withholds the hash from a page
  too flat to carry one. See `planlens/document/DESIGN.md`, "Duplicates on
  scans".
- **Forgiving search.** `Document.search(fuzzy=True, min_score=...)` matches
  approximately over the same candidates the exact search uses — lines, hidden
  CAD text, markup comments — so a term is still found in text read optically
  or recovered from stroked lettering with a letter wrong. Every hit carries a
  `score` (0-100) and the `source` that read it, best score first; exact search
  is unchanged. `search_document` gains `fuzzy` / `min_score`, and an exact
  search that finds nothing now says to try `fuzzy: true`. Runs on `rapidfuzz`,
  a core dependency (see the packaging note below), imported only when fuzzy
  matching is asked for; `fuzzy_search_available()` answers before it is asked,
  so a caller never advises a retry that would raise.
- **The numbers the document SAYS.** New `planlens.document.quantities` and
  `Document.quantities(pages, kinds, units)`: every value-with-unit in the
  text, hidden CAD strings and reviewers' comments — `7'-6"`, `40-foot`,
  `6300 mm`, `21 degrees`, `2,500 psf`, `120 pcf`, `18 kN/m³`, `150 kPa`,
  `50 kN`, `EL. 1684`, `STA 10+50`, `2H:1V`, `1%`, `20 to 35 ft` — each with
  its kind, its raw wording, any qualifier (`approximately`, `minimum`,
  `typ.`, `±`), its page, line ids and box in the displayed frame. So what the
  report CLAIMS can be set beside what `planlens.ir` MEASURES. A bare number
  is never a mention, a range is one mention with `value_to`, and nothing is
  converted; `units_known` says whether `planlens.ir.measure` can convert it.
  New tool `find_quantities`.
- That extractor stayed native after a measured bake-off against quantulum3 on
  40 invented sentences and 40 real ones (precision/recall 0.97/0.97 and
  1.00/0.52 against 0.62/0.61 and 0.09/0.35). The decisive number: of the ten
  mentions quantulum3 found that the regex did not, all ten were wrong —
  including the V of `2H:1V` read as volts and six ranges replaced by their
  midpoint, a value stated nowhere in the document. It is not a dependency.
- The default `min_score` of 80 is measured, not chosen: real drawing callouts
  from a submittal's sheets, each corrupted by a substituted letter, a dropped
  letter and a transposition, against words confirmed absent from the same
  document. The measurement also found that `rapidfuzz`'s partial ratio slides
  whichever string is shorter, so a one-character line scored 100 against any
  query holding that character — a candidate shorter than the query is now
  scored whole. See `planlens/document/DESIGN.md`, "Forgiving search".

- **`planlens.document.scale`** — the measurement calibration a PDF already
  stores is now read, so a scale need not be inferred from a title block. A
  page's `/VP` viewports (ISO 32000-1 §12.9) and the `/Measure` dictionary on
  each dimension markup give the ratio (`1 in = 20 ft`), the real-world units
  per PDF point, the distance and area units, and the region each governs —
  in the displayed frame like every other coordinate. Georeferenced (`/GEO`)
  measures are detected and reported, not parsed.
- `PageSummary.viewports` and a one-line `scale` on every page-map row
  (`1 in = 20 ft [viewport]`), kept separate from `scales`, which is what the
  page's text says. `Markup.measure` reports a dimension's scale, the value its
  comment STATES and the length its vertex path DERIVES, so the two can be seen
  to agree; the path is measured unrotated, so a page rotation cannot change a
  length.
- `scale.to_quantity` bridges to `planlens.ir.measure`: a calibrated viewport
  yields a `Quantity` in feet or metres at confidence 1.0 whose basis names
  `pdf_viewport` or `measurement_markup`; without one the value stays in points
  with `scale_known=False`.
- A viewport being present is not a scale. The 1:1 default a real sheet was
  found to store reads as `1:1 (uncalibrated default)` and is not calibrated,
  and a drawing sheet with no stored scale now says so in its `! look:` advice.
- New fixtures `build_synthetic_scaled_sheet_pdf` /
  `build_synthetic_uncalibrated_sheet_pdf` in `planlens.testing`.
- **Layers and fill survive the trip from CAD to PDF.** Every entity
  `from_pdf_vector` builds from a vector path now carries `layer` — the
  optional-content group AutoCAD writes per CAD layer — so a PDF-sourced IR
  slices by layer exactly as a DXF one does (`entities_on_layer`,
  `counts_by_layer`). Metadata publishes `n_layers` with the DXF leg's
  meaning plus an `ocgs` summary (name → default ON). A path in no group
  reports `None`, never `""` and never `"0"`; a group genuinely named `"0"`
  is kept verbatim, since PDF has no inheritance sentinel.
- Content on a layer the document HIDES is not ingested — MuPDF hides it as a
  viewer does — so the IR warns, naming the group, and
  `from_pdf_vector(include_hidden_layers=True)` reads it.
- Entities gain `filled` and `fill_color` (hex `#rrggbb`, the same spelling
  `color` uses; `None` when the entity is not painted): a painted shape (a
  boring symbol, a solid arrowhead, a hatch) can now say so. Measured on the
  ten-sheet corpus,
  the `closePath` flag is False on all 6,669 filled paths, so `filled` is the
  dependable "this is an area, not a line" signal. What an entity IS is
  unchanged — a filled triangle is still a closed 3-vertex `Polyline` — and
  the construct finders carry fill as EVIDENCE only (`arrowhead_filled`,
  `filled_terminator_ids`, `filled`); no threshold or score moved, and every
  published corpus figure is identical.
- `PageSummary.layers` puts the same layer names on every page-map row, capped
  at `LAYER_NAMES_ON_ROW` with the total alongside when cut. The page map now
  reads a page's paths once instead of twice, so the 260-page map got faster.
- `planlens.pdf`: `extract_colored_paths` returns `layer` / `filled` /
  `fill_color` per path, `discover_pdf_content` returns `ocgs`, and
  `layer_state` / `enable_all_layers` are public.
- **Packaging: `raster` and `text` are folded into core.** `pip install
  planlens` now brings `opencv-python-headless` and `rapidfuzz` with it, so
  raster/scanned-sheet tracing and forgiving search work out of the box —
  an install without them read a scanned sheet as an empty drawing and refused
  a search the tools advertise, which is a trap, not a saving. Both extras are
  KEPT as empty aliases, so `planlens[raster]` and `planlens[text]` still
  resolve and install the same thing as plain `planlens`. Nothing about the
  import cost changed: `import planlens` loads neither, and both are imported
  at the moment they are used. `ocr` stays optional (every rapidocr
  distribution hard-requires the GUI OpenCV build, which owns the same `cv2`
  namespace) and so does `mcp`.
- `ReviewToolkit` now serves TEN tools: `find_quantities` joined the nine of
  0.3.0, on the framework-neutral specs and over MCP alike.

## 0.3.0 — 2026-09-14

The whole-document release: planlens now reads any PDF (or image) the way a
reviewer needs it, not just a drawing sheet.

- **`planlens.document`** — `open_document` / `Document`: a page map (kinds
  `text` / `drawing_sheet` / `form` / `figure` / `scanned` / `blank` /
  `mixed`, each with the measurements behind the call); text lines with true
  reading direction and exact boxes; tables; review markups (author, date,
  what a comment says or shows, the exact point a callout or arrow aims at,
  reply links); the hidden text AutoCAD stores behind stroked SHX lettering;
  search across all of it. One coordinate frame: displayed-page points,
  top-left origin, `/Rotate` applied.
- **Structure** — running headers/footers, the page numbers printed on the
  pages, sheet references, divider pages, duplicates, and from them the
  document's segments (transmittal, drawing set, calc package, nested
  reports, appendices). Contact sheets of every page (`render_thumbnails`).
- **Vision loop** — every result that touches a page the text cannot
  represent says so (`! look:`) and says how to look; `Document.render`,
  `render_page`, `render_region`.
- **Azure Document Intelligence** as an optional text source
  (`AzureLayout`): planlens reads a `prebuilt-layout` result, never calls
  the service.
- **`planlens.tools.ReviewToolkit`** — nine framework-neutral LLM tools with
  Anthropic / OpenAI / plain specs; every result valid JSON inside a size
  limit, longer results paged losslessly through cursors.
- **Drawing-IR text fixes** — PDF text items carry their real rotation
  (they all said 0), text drawn by annotations is no longer ingested as
  drawing text, and AutoCAD hidden text can be ingested with
  `include_cad_hidden_text=True`. Published corpus figures unchanged.
- **Fixtures** — `planlens.testing.build_synthetic_review_document` and
  `build_synthetic_submittal`.

## 0.2.0 — 2026-09-11

- Phase 3.2 remediation of the construct finders through six verified
  rounds (signed arrow-direction attach, split-shaft pairing, tipless
  terminator split, end ownership by seat).
- DXF INSERT block explosion with layer-`0` inheritance; paper-space truth
  extraction.
- `planlens.ir.measure` (`Quantity`: unit-bearing derived numbers) and
  `planlens.ir.spatial` (point-pattern spacing conventions).
- `planlens.testing` shipped as public API.

## 0.1.0 — 2026-09-05

- First release: the drawing stack split out of GeotechStaffEngineer —
  `planlens.ir` (DXF / vector-PDF / raster ingest, slice queries, the
  leader / dimension / title-block / bubble / revision-cloud finders,
  `render_region`), `planlens.pdf`, `planlens.dxf`, `planlens.ocr`.
