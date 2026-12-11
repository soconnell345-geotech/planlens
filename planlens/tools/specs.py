"""JSON-Schema definitions of the planlens tools — the text the model reads.

Descriptions are instructions: they say what each tool is for, when to reach for
it, and the conventions (0-based pages, displayed-frame points, cursors) the
results use. Keep them short; they are sent with every model request.
"""

PAGES_SCHEMA = {
    "description": ("0-based pages: an integer, a list, or a range string "
                    "like \"0-4,9\". Omit for all pages."),
    "anyOf": [{"type": "integer"}, {"type": "string"},
              {"type": "array", "items": {"type": "integer"}}],
}

HANDLE_SCHEMA = {"type": "string",
                 "description": "Handle returned by open_document."}

TOOL_SPECS = [
    {
        "name": "open_document",
        "description": (
            "Open a PDF (or an image file) for review — report, drawing set, "
            "submittal, calcs, scan. Returns a handle plus a map of the whole "
            "document: which pages are text, drawing sheets, figures or "
            "scans; sheet labels; bookmarks; how many review markups there "
            "are and by whom; and pages_to_view — the pages whose content is "
            "a picture, to be read by looking. Call this first for any "
            "document question — you do not need to know in advance whether "
            "the answer is in prose, a table, a drawing, an image or a "
            "reviewer's comment."),
        "parameters": {
            "type": "object",
            "properties": {
                "source": {"type": "string",
                           "description": "Upload name or file path of the PDF."},
            },
            "required": ["source"],
        },
    },
    {
        "name": "document_page_map",
        "description": (
            "One row per page: kind (text / drawing_sheet / form / figure / "
            "scanned / blank / mixed), segment id, label, largest heading, "
            "word count, the page number PRINTED on the page (printed_page / "
            "printed_of — cite these to the reader), sheet reference, scale "
            "notes on drawing sheets, divider title, markup and "
            "hidden-CAD-text counts, duplicate_of (with duplicate_rule: "
            "'text' if the page repeats an earlier page's words, 'image' if "
            "it repeats its picture). with_evidence adds the "
            "measurements, header and footer text. Use it to find the pages "
            "that matter before reading. Continues via next_pages."),
        "parameters": {
            "type": "object",
            "properties": {
                "handle": HANDLE_SCHEMA,
                "pages": PAGES_SCHEMA,
                "kind": {"type": "string",
                         "enum": ["text", "drawing_sheet", "form", "figure",
                                  "scanned", "blank", "mixed"],
                         "description": "Only pages of this kind."},
                "with_evidence": {"type": "boolean",
                                  "description": "Include the measurements "
                                                 "behind each kind."},
            },
            "required": ["handle"],
        },
    },
    {
        "name": "read_document",
        "description": (
            "Read pages: their text, tables (as markdown) and review markups. "
            "with_locations=true prefixes each line with its id and box "
            "[id @ x0,y0,x1,y1] in PDF points (displayed page, top-left "
            "origin) plus its direction when not horizontal — use it to cite "
            "or zoom into a spot. Text drawn by reviewers is NOT mixed into "
            "page text; it appears under 'review markup(s)'. Lines tagged "
            "'cad' are AutoCAD hidden text behind stroked lettering. A line "
            "starting '! look:' means the text is not the page — a scan, a "
            "figure, a drawing sheet, a form — and says how to view it; do "
            "that before concluding anything from such a page. When the "
            "result has 'next', call again with those pages and start_line."),
        "parameters": {
            "type": "object",
            "properties": {
                "handle": HANDLE_SCHEMA,
                "pages": PAGES_SCHEMA,
                "start_line": {"type": "integer", "minimum": 0,
                               "description": "Resume inside the first "
                                              "page (from 'next')."},
                "with_locations": {"type": "boolean"},
                "include_tables": {"type": "boolean",
                                   "description": "Default true."},
                "include_markups": {"type": "boolean",
                                    "description": "Default true."},
            },
            "required": ["handle"],
        },
    },
    {
        "name": "search_document",
        "description": (
            "Find text anywhere in the document — page text, hidden CAD text "
            "and reviewers' markup comments — including phrases broken "
            "across lines. Each hit has page, label, a snippet, the matched "
            "line ids or markup id, and a box. Use it to locate a topic, a "
            "value, a boring or sheet id before reading those pages. It "
            "cannot read a page without a usable text layer (a scan, or "
            "lettering drawn as strokes): pages_not_searchable_as_text lists "
            "those it searched and found nothing on, and a miss there is not "
            "absence — view them. fuzzy=true matches approximately, for "
            "text read optically or plotted as strokes, where a letter may be "
            "wrong: use it when an exact search of a page you believe holds "
            "the term comes back empty. Fuzzy hits carry a score (0-100), "
            "best first."),
        "parameters": {
            "type": "object",
            "properties": {
                "handle": HANDLE_SCHEMA,
                "pattern": {"type": "string",
                            "description": "Literal text, or a regular "
                                           "expression with regex=true."},
                "pages": PAGES_SCHEMA,
                "regex": {"type": "boolean"},
                "case_sensitive": {"type": "boolean"},
                "include_markups": {"type": "boolean",
                                    "description": "Default true."},
                "max_hits": {"type": "integer", "minimum": 1,
                             "maximum": 500},
                "fuzzy": {"type": "boolean",
                          "description": "Match approximately, tolerating "
                                         "wrong, missing or swapped letters. "
                                         "Ignores regex."},
                "min_score": {"type": "integer", "minimum": 50, "maximum": 100,
                              "description": "Lowest fuzzy score to return "
                                             "(default 80). A short query "
                                             "scores lower for the same one "
                                             "letter wrong, so drop to about "
                                             "75 for a word under 8 letters."},
            },
            "required": ["handle", "pattern"],
        },
    },
    {
        "name": "find_quantities",
        "description": (
            "Every number WITH A UNIT the document states — \"approximately "
            "40-foot centers\", \"6300 mm\", \"21 degrees\", \"2,500 psf\", "
            "\"EL. 1684\", \"2H:1V\", \"STA 10+50\", \"20 to 35 ft\" — each "
            "with its raw wording, any qualifier (approximately / minimum / "
            "typ. / plus-minus), its page, line ids and box. Use it to check "
            "what the report or the calculations CLAIM against what the "
            "drawing shows, to collect every design parameter, or to find "
            "where a value is stated. Filter with kinds and units. A bare "
            "number with no unit is never returned, and nothing is converted: "
            "the units are as the page wrote them."),
        "parameters": {
            "type": "object",
            "properties": {
                "handle": HANDLE_SCHEMA,
                "pages": PAGES_SCHEMA,
                "kinds": {
                    "type": "array",
                    "items": {"type": "string",
                              "enum": ["length", "area", "volume",
                                       "pressure_or_stress", "force",
                                       "unit_weight", "angle", "percent",
                                       "elevation", "station", "slope",
                                       "count", "other"]},
                    "description": "Only these kinds of quantity."},
                "units": {
                    "type": "array", "items": {"type": "string"},
                    "description": "Only these units, spelled as the result "
                                   "does: ft, in, mm, m, ft^2, yd^3, psf, "
                                   "pcf, kPa, kN, deg, %, sta, H:V."},
                "include_markups": {"type": "boolean",
                                    "description": "Default true."},
                "offset": {"type": "integer", "minimum": 0},
            },
            "required": ["handle"],
        },
    },
    {
        "name": "document_markups",
        "description": (
            "The review record: every comment, callout, cloud, arrow and "
            "stamp placed on the PDF, with author, date, what it says or "
            "shows, the exact point a callout/arrow points at, which markup a "
            "reply is aimed at, and reply links. Filter by pages or author "
            "(substring). Continues via next_offset."),
        "parameters": {
            "type": "object",
            "properties": {
                "handle": HANDLE_SCHEMA,
                "pages": PAGES_SCHEMA,
                "author": {"type": "string"},
                "offset": {"type": "integer", "minimum": 0},
            },
            "required": ["handle"],
        },
    },
    {
        "name": "annotate_document",
        "description": (
            "Write your review comments onto a COPY of the PDF as ordinary "
            "annotations — the reviewer opens the result in Bluebeam or "
            "Acrobat and sees notes, highlights, boxes, callouts and replies "
            "in the comments list like anyone else's. Use it to DELIVER a "
            "review, once you have read the pages and know what to say. Each "
            "markup names its kind, its 0-based page, its comment and ONE "
            "anchor. Anchor by quote whenever the comment is about text on "
            "the page — pass the words as printed and they are found for you, "
            "even if a letter was read wrong; that is what puts the mark on "
            "the right words. For a spot on a drawing use box, circle or "
            "callout with a bbox from read_document(with_locations=true) or a "
            "markup — same frame, no conversion — or, for something you found "
            "by LOOKING, the view and the thing's image_box (0-999 grid over "
            "that image) of a ZOOMED look in which the thing is legible, "
            "converted for you. A box read off a whole sheet can be tens of "
            "points off, so a small mark from a view wider than 300 pt, or an "
            "image_box that is the whole view, is skipped with the reason: "
            "zoom on the thing and anchor on the zoom. Never "
            "place a mark at a location you did not get from a tool result "
            "for that page: a box written from memory or estimated by eye "
            "lands in the wrong place. A box or circle can carry a short "
            "label drawn on the page beside it, where it covers the least of "
            "the drawing; on a sheet whose lettering runs up or down the "
            "page, give label_reads so the label runs the same way. Each "
            "kind has a fixed "
            "colour (box, circle and callout red; highlight and note "
            "yellow); there is no colour field. Give target — what the mark "
            "is on, in a few words or as printed — whenever the comment is a "
            "request or a remark rather than the thing's name. Reply to an "
            "existing comment with reply_to and its markup id from "
            "document_markups. Every comment is a DRAFT attributed to the AI "
            "author unless you are told to sign it otherwise, so say what is "
            "unresolved rather than asserting. The source document is never "
            "changed: output_path is a NEW file, and calling again with the "
            "same output_path adds to it. The result lists what went on and "
            "WHAT DID NOT — a markup whose quote is not on the page is "
            "skipped with a reason, not moved somewhere else, so read the "
            "skipped list and re-anchor those comments."),
        "parameters": {
            "type": "object",
            "properties": {
                "handle": HANDLE_SCHEMA,
                "output_path": {
                    "type": "string",
                    "description": "Where to write the marked-up copy, e.g. "
                                   "'<document>_marked.pdf'. Never the source."},
                "markups": {
                    "type": "array",
                    "description": "The comments to write, in order.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "kind": {
                                "type": "string",
                                "enum": ["note", "highlight", "box", "circle",
                                         "callout", "reply"],
                                "description": "note = a sticky note at a "
                                               "spot; highlight = over the "
                                               "words quoted; box = a red "
                                               "rectangle round a region; "
                                               "circle = a red ring round "
                                               "it (drawn round the whole "
                                               "box you give); callout = a "
                                               "text box with a leader "
                                               "pointing at a spot; reply = "
                                               "an answer threaded onto an "
                                               "existing markup."},
                            "page": {"type": "integer", "minimum": 0,
                                     "description": "0-based, as everywhere "
                                                    "else."},
                            "comment": {"type": "string",
                                        "description": "What the markup says. "
                                                       "One point per markup."},
                            "quote": {"type": "string",
                                      "description": "Words on that page the "
                                                     "comment is about. "
                                                     "Matched exactly first, "
                                                     "then approximately."},
                            "bbox": {"type": "array",
                                     "items": {"type": "number"},
                                     "minItems": 4, "maxItems": 4,
                                     "description": "[x0,y0,x1,y1] in PDF "
                                                    "points, displayed page, "
                                                    "top-left origin. For a "
                                                    "callout this is where "
                                                    "its text box goes."},
                            "view": {"type": "array",
                                     "items": {"type": "number"},
                                     "minItems": 4, "maxItems": 4,
                                     "description": "With image_box, instead "
                                                    "of bbox: the PDF-point "
                                                    "rect a rendered image "
                                                    "shows (its 'view') — "
                                                    "the zoom in which the "
                                                    "thing is legible."},
                            "image_box": {"type": "array",
                                          "items": {"type": "number"},
                                          "minItems": 4, "maxItems": 4,
                                          "description": "With view: the "
                                                         "thing's box on the "
                                                         "0-999 grid over "
                                                         "that image, as the "
                                                         "look reported it."},
                            "label": {"type": "string",
                                      "description": "Box, circle or "
                                                     "highlight only: a few "
                                                     "words drawn ON the page "
                                                     "beside the mark (the "
                                                     "comment is what opens "
                                                     "in the comments "
                                                     "list)."},
                            "target": {"type": "string",
                                       "description": "What the mark is ON, "
                                                      "in a few words or as "
                                                      "printed (the tag, the "
                                                      "line of text, the "
                                                      "dimension). Not drawn; "
                                                      "it is what a check of "
                                                      "the mark's place "
                                                      "compares with."},
                            "label_reads": {
                                "type": "string",
                                "enum": ["across", "up", "down",
                                         "upside_down"],
                                "description": "With label only: which way "
                                               "the label reads as the page "
                                               "is shown — up (bottom to "
                                               "top) or down (top to "
                                               "bottom) where the drawing's "
                                               "own lettering runs that "
                                               "way. Left out, it follows "
                                               "the page's text beside the "
                                               "mark (across where the "
                                               "lettering is not text)."},
                            "point": {"type": "array",
                                      "items": {"type": "number"},
                                      "minItems": 2, "maxItems": 2,
                                      "description": "[x,y] in the same "
                                                     "frame."},
                            "points_at": {"type": "array",
                                          "items": {"type": "number"},
                                          "minItems": 2, "maxItems": 2,
                                          "description": "Callout only: the "
                                                         "spot its leader "
                                                         "aims at."},
                            "reply_to": {"type": "string",
                                         "description": "Reply only: the "
                                                        "markup id from "
                                                        "document_markups "
                                                        "(e.g. 'p3.m1')."},
                            "author": {"type": "string",
                                       "description": "Overrides the author "
                                                      "for this one markup."},
                            "min_score": {"type": "integer", "minimum": 50,
                                          "maximum": 100,
                                          "description": "Lowest fuzzy score "
                                                         "a quote may match "
                                                         "at (default 80; "
                                                         "about 75 for a "
                                                         "short quote)."},
                        },
                        "required": ["kind", "page", "comment"],
                    },
                },
                "author": {"type": "string",
                           "description": "Who every markup is signed by. "
                                          "Defaults to the host's AI author."},
                "append": {"type": "boolean",
                           "description": "Default true: an output_path that "
                                          "already exists is added to. false "
                                          "starts the marked-up copy again "
                                          "from the source."},
            },
            "required": ["handle", "output_path", "markups"],
        },
    },
    {
        "name": "document_structure",
        "description": (
            "The constituent documents inside a stapled PDF — transmittal, "
            "drawing set, calculation package, the report nested inside it, "
            "appendices — as segments: a run of pages, its title (from a "
            "divider page or its running header/footer), the page numbers "
            "printed on those pages (e.g. calc package pages 1-245 vs the "
            "PDF's own 0-based pages), sheet references, and the mix of page "
            "kinds. Use it to orient in a long document and to translate a "
            "citation like 'see page 24 of the calcs' into a PDF page."),
        "parameters": {
            "type": "object",
            "properties": {
                "handle": HANDLE_SCHEMA,
                "offset": {"type": "integer", "minimum": 0},
            },
            "required": ["handle"],
        },
    },
    {
        "name": "log_grid",
        "description": (
            "Read a boring log or a test-pit log as the grid it is. Give it "
            "the pages of ONE log (its continuation sheets included, as "
            "document_roles groups them) and it returns: the COLUMNS with "
            "their x bands and what each header calls them (depth, "
            "elevation, sample_id, sample_type, blows, n_value, recovery, "
            "rqd, description, uscs, graphic, water_content, "
            "dry_unit_weight, liquid_limit, plastic_limit, "
            "plasticity_index, fines, qu, pocket_pen, torvane, remarks, "
            "tests, or other keeping the printed header); the depth RULER "
            "fitted to the printed scale, with its unit and the residual of "
            "the fit; the LAYERS the description column is cut into, each "
            "with its top, bottom and text; the SAMPLES where the log draws "
            "each sample as a box in its sample columns: the box's top and "
            "bottom read off the log's own depth scale, with their +/- and "
            "what the sample columns print inside it (number, type, "
            "recovery, blows); every other line of text as a ROW with its "
            "column and depth; and the FIELDS printed outside the body "
            "(boring number, ground surface elevation, dates, hammer type, "
            "driller, total depth, groundwater). Layers and samples always "
            "cover the whole log. Rows are compact, [depth, column, text] "
            "by page, without the lines a layer or a sample already holds "
            "(row_detail=full adds boxes); rows_note says whether every row "
            "is here and, if not, which depths and pages are left and the "
            "offset that returns them. Values are AS PRINTED and never "
            "parsed: a blow record stays \"5-9-12\". A depth read off the "
            "log's own drawn scale is read from the log, as a printed "
            "number is. Depths are in the unit the log prints, which "
            "depth_unit names. A page whose ruler cannot be found returns "
            "its cells with NO depths and says so in warnings - read the "
            "warnings before using anything. Look at the page for what the "
            "geometry cannot say (sample symbols, water-level symbols, "
            "refusal notation). A scanned log is read from its pixels: its "
            "ruled columns and every stratum line, each layer top with its "
            "+/-; where the scan has no text the depth labels are found but "
            "not read, the result carries needs_values with their boxes, "
            "and the call is repeated with values."),
        "parameters": {
            "type": "object",
            "properties": {
                "handle": HANDLE_SCHEMA,
                "pages": {
                    "type": "string",
                    "description": "The pages of one log, 0-based: \"35\" or "
                                   "\"35-37\" or \"35,36,37\". Required in "
                                   "practice - a whole document is not one "
                                   "log.",
                },
                "rows": {"type": "boolean",
                         "description": "Include the rows (default true). "
                                        "false returns only the columns, "
                                        "the ruler, the layers, the samples "
                                        "and the fields."},
                "row_detail": {"type": "string",
                               "enum": ["compact", "full"],
                               "description": "compact (default) or full: "
                                              "each row with its box, "
                                              "numbers and confidence."},
                "offset": {"type": "integer", "minimum": 0},
                "values": {"type": "object",
                           "description": "For needs_values: {page: [label "
                                          "value, ...]}, one per label box "
                                          "in the order listed, null for one "
                                          "that cannot be read (the label "
                                          "as printed, e.g. \"1.0\", or a "
                                          "number)."},
            },
            "required": ["handle"],
        },
    },
    {
        "name": "document_roles",
        "description": (
            "What each page of a report IS, and the work items its pages "
            "make. Roles: narrative, figure, plan, profile, boring_log, "
            "test_pit_log, cpt_log, dcp_log, lab_test, field_test, "
            "calculation, appended_report, photos, divider, cover, letter, "
            "toc, other — each with the evidence that decided it. Items "
            "group the pages a reader takes in together: one per boring or "
            "test pit (its \"Page 2 of 3\" continuation sheets folded in), "
            "one per laboratory sheet or multi-page test, one per "
            "calculation printout, one for the narrative, one per report "
            "bound inside this one. Use it to find every log or every lab "
            "sheet in a long report, and to read one of them at a time. "
            "items_only=true returns the items without the per-page rows. "
            "outline=true adds what the report says about ITSELF: its table "
            "of contents, its lists of figures, tables and appendices (each "
            "entry with the page number as printed, and the PDF page it was "
            "matched to, or nothing when it could not be matched), every "
            "divider page with its text, each figure page's caption, and the "
            "narrative's section headings in order. ledger=true returns one "
            "compact line per page instead of the rows - page, kind, role, "
            "confidence, the rule that fired, heading, running header, "
            "printed page, segment, text characters, whether the text is "
            "reliable and whether it came from Azure - which is the cheapest "
            "way to take a long report in before opening anything."),
        "parameters": {
            "type": "object",
            "properties": {
                "handle": HANDLE_SCHEMA,
                "items_only": {"type": "boolean",
                               "description": "Return only the work items."},
                "outline": {"type": "boolean",
                            "description": "Add the report's contents, "
                                           "lists, dividers, captions and "
                                           "section headings."},
                "ledger": {"type": "boolean",
                           "description": "One line per page instead of the "
                                          "per-page rows."},
                "offset": {"type": "integer", "minimum": 0},
            },
            "required": ["handle"],
        },
    },
    {
        "name": "render_page_thumbnails",
        "description": (
            "Contact sheets of the document: every page as a small thumbnail "
            "with its page number and kind beneath, in a grid like a PDF "
            "viewer's page panel (48 pages per sheet). Look at them to take a "
            "long document in at a glance — spot the plan, the logs, the "
            "tables, the marked-up pages (red frame) — before reading. Pass "
            "pages to sheet only a range (e.g. pages_to_view)."),
        "parameters": {
            "type": "object",
            "properties": {
                "handle": HANDLE_SCHEMA,
                "pages": PAGES_SCHEMA,
                "columns": {"type": "integer", "minimum": 1, "maximum": 12},
            },
            "required": ["handle"],
        },
    },
    {
        "name": "render_page",
        "description": (
            "Render one page to an image file and return its path, so you can "
            "look at the page. Use it for any page the other tools flag with "
            "'! look:' (scans, figures, drawing sheets, forms) and whenever a "
            "text or table result looks incomplete or wrong. The image is in "
            "the displayed-page frame: boxes from read_document and markups "
            "map onto it directly. Resolution is chosen automatically (the "
            "largest your vision model reads without shrinking); leave dpi out "
            "unless you want a smaller, less legible image. The result gives "
            "the image's pixel size; to zoom on "
            "something you see in it, pass its image_path to render_region."),
        "parameters": {
            "type": "object",
            "properties": {
                "handle": HANDLE_SCHEMA,
                "page": {"type": "integer", "minimum": 0},
                "dpi": {"type": "number", "minimum": 36, "maximum": 400},
            },
            "required": ["handle", "page"],
        },
    },
    {
        "name": "find_like",
        "description": (
            "Find EVERY copy of one mark — a tag, a code, a symbol — across "
            "the document, including drawing sheets whose lettering is drawn "
            "as lines and cannot be searched as text. Give the box round ONE "
            "copy (tight round its lettering; a legend row is fine): handle + "
            "page + bbox in PDF points, or image + image_box from an earlier "
            "render. Every page is image-matched at any scale and rotation in "
            "seconds; each hit is labelled callout (a leader is drawn from it; "
            "points_to is where it points), unanchored (on the plan, no "
            "leader) or legend (a legend/schedule row, or the same place on "
            "most sheets — left out unless include_legend). Hits are "
            "CANDIDATES: read the numbered contact sheets it writes to keep "
            "only exact matches. Use it when every occurrence of one "
            "repeated mark across many sheets is wanted."),
        "parameters": {
            "type": "object",
            "properties": {
                "handle": HANDLE_SCHEMA,
                "page": {"type": "integer", "minimum": 0},
                "bbox": {"type": "array", "items": {"type": "number"},
                         "minItems": 4, "maxItems": 4},
                "image": {"type": "string"},
                "image_box": {"type": "array", "items": {"type": "number"},
                              "minItems": 4, "maxItems": 4},
                "box_units": {"type": "string", "enum": ["px", "norm1000"]},
                "pages": PAGES_SCHEMA,
                "threshold": {"type": "number", "minimum": 0.3, "maximum": 0.95},
                "include_legend": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "measure",
        "description": (
            "Measure a position on a page through the page's own scale: a "
            "log's depth or elevation ruler, a plot's axes (linear or log), "
            "a profile's stations and elevations, a plan's scale bar, stated "
            "scale or the scale stored in the PDF. A position read off an "
            "image by eye is approximate; this finds the drawn thing itself "
            "(a line, a symbol, a curve) and converts its position, "
            "returning the value +/- its uncertainty, the scale it used and "
            "what it snapped to. Call it with only handle and page to list "
            "the scales on the page. To measure, give where the thing is: "
            "bbox in PDF points, or image + image_box from an earlier render "
            "(a zoom, so the box is close); and kind: line (a drawn "
            "boundary), lines (every line in the box, e.g. all layer "
            "boundaries in a log's description column), point (a symbol or "
            "marker), edge, curve with at (a curve's value at an axis "
            "value, e.g. {'x': 0.3}), or distance with to (a second box). "
            "When two things fit the box it lists both instead of choosing; "
            "with no scale on the page it returns points and says so. On a "
            "scan with no text layer the label values may be needed: the "
            "result then carries needs_values and the label boxes, and the "
            "call is repeated with values (one per box, in that order)."),
        "parameters": {
            "type": "object",
            "properties": {
                "handle": HANDLE_SCHEMA,
                "page": {"type": "integer", "minimum": 0},
                "bbox": {"type": "array", "items": {"type": "number"},
                         "minItems": 4, "maxItems": 4,
                         "description": "Round the thing, PDF points, "
                                        "displayed page, top-left origin."},
                "image": {"type": "string",
                          "description": "image_path of an earlier render"},
                "image_box": {"type": "array", "items": {"type": "number"},
                              "minItems": 4, "maxItems": 4},
                "box_units": {"type": "string", "enum": ["px", "norm1000"]},
                "kind": {"type": "string",
                         "enum": ["line", "lines", "point", "edge", "curve",
                                  "distance", "text"]},
                "at": {"type": "object",
                       "description": "For curve: {axis: value}; axis is x, "
                                      "y, a scale id or a quantity."},
                "to": {"type": "array", "items": {"type": "number"},
                       "minItems": 4, "maxItems": 4,
                       "description": "For distance: the second box (PDF "
                                      "points), or with image, a second "
                                      "image_box on the same image."},
                "scale": {"type": "string",
                          "description": "A scale id from the listing."},
                "values": {"description": "Label values for a scale waiting "
                                          "for them: a list in the order its "
                                          "label boxes are given, or "
                                          "{scale_id: [...]}; null for one "
                                          "that cannot be read. The label "
                                          "as printed (\"1.0\") keeps the "
                                          "print's resolution.",
                           "anyOf": [{"type": "array"}, {"type": "object"}]},
                "pad": {"type": "number", "minimum": 0,
                        "description": "How far the box may be off, in "
                                       "points (default from the view)."},
                "side": {"type": "string",
                         "enum": ["top", "bottom", "left", "right"]},
            },
            "required": ["handle", "page"],
        },
    },
    {
        "name": "render_region",
        "description": (
            "Render a zoomed-in region of a page to an image file — to read "
            "small lettering, see what a markup points at, or check a "
            "dimension, symbol, curve or detail. Say WHERE one of two ways: "
            "(1) handle + page + bbox = [x0, y0, x1, y1] in PDF points, "
            "displayed page, top-left origin — a box straight from a text "
            "line, table or markup; or (2) image = the image_path of an "
            "earlier render + image_box = [x0, y0, x1, y1] on THAT image, "
            "top-left origin, in box_units ('px' = its pixels, 'norm1000' = "
            "a 0-999 grid over it; the render's note says which to use) — "
            "for something you found by looking. The region is re-drawn "
            "from the PDF as large as your vision model reads, so zooming "
            "twice keeps gaining detail. Optional marks = [[x, y, label], "
            "...] (PDF points) draw numbered circles so you can ask 'what is "
            "at mark 2'. Padded 10%."),
        "parameters": {
            "type": "object",
            "properties": {
                "handle": HANDLE_SCHEMA,
                "page": {"type": "integer", "minimum": 0},
                "bbox": {"type": "array", "items": {"type": "number"},
                         "minItems": 4, "maxItems": 4},
                "image": {"type": "string"},
                "image_box": {"type": "array", "items": {"type": "number"},
                              "minItems": 4, "maxItems": 4},
                "box_units": {"type": "string", "enum": ["px", "norm1000"]},
                "marks": {"type": "array",
                          "items": {"type": "array", "minItems": 2,
                                    "maxItems": 3}},
                "dpi": {"type": "number", "minimum": 36, "maximum": 1200,
                        "description": "Leave out: the region is drawn as "
                                       "large as your vision model reads; "
                                       "a dpi only makes it smaller."},
                "pad_frac": {"type": "number", "minimum": 0, "maximum": 1},
            },
            "required": [],
        },
    },
    {
        "name": "plan_symbols",
        "description": (
            "Exploration locations off a VECTOR plan sheet: every small "
            "symbol (circle, circle-cross, circle-dot, square, diamond, "
            "triangle) with its exact centre from the PDF's own paths, its "
            "size and fill, and the label beside it (B-1, TP-1, CPT-3 ...), "
            "with a confidence for the pairing. Use it instead of reading "
            "locations off an image: a picture read lands on the label, "
            "several metres off the symbol. 'styles' counts each drawn type "
            "and size; one program's symbols usually share one, so say which "
            "program each style is. Centres are PDF points on the displayed "
            "page (top-left origin, y down); page counts from 0. Symbols "
            "with no label, labels with no symbol and labels on two symbols "
            "are reported. Returns nothing useful on a scan."),
        "parameters": {
            "type": "object",
            "properties": {
                "handle": HANDLE_SCHEMA,
                "page": {"type": "integer", "minimum": 0},
                "label_pattern": {"type": "string",
                                  "description": "Regular expression a whole "
                                                 "label must match (default: "
                                                 "exploration IDs like B-1, "
                                                 "BH-2, TP-1, CPT-3A)."},
                "shapes": {"type": "array", "items": {"type": "string"},
                           "description": "Keep only these shapes "
                                          "(\"circle\" keeps circle-cross "
                                          "too)."},
                "min_size": {"type": "number",
                             "description": "Smallest symbol, points "
                                            "across (default 3)."},
                "max_size": {"type": "number",
                             "description": "Largest symbol, points across "
                                            "(default 36)."},
                "max_label_gap": {"type": "number",
                                  "description": "Farthest a label may sit "
                                                 "from its symbol's edge, "
                                                 "points (default 3 symbol "
                                                 "widths, at least 20)."},
                "bbox": {"type": "array", "items": {"type": "number"},
                         "minItems": 4, "maxItems": 4,
                         "description": "Only this part of the page, PDF "
                                        "points, displayed page."},
            },
            "required": ["handle", "page"],
        },
    },
    {
        "name": "plan_grid",
        "description": (
            "Turn page points into local easting / northing, RIGHT-HANDED "
            "(east 90 deg clockwise from north as the page is viewed), and "
            "say so: never write the rotation by hand, since the page's y "
            "runs down and a rotation of it mirrors the map. Give controls "
            "— two or more points with both page position and local "
            "coordinates (grid intersections, coordinate labels, surveyed "
            "points) — or north (the arrow, tail then head, page points) + "
            "scale (local units per point, from the scale bar) + origin. "
            "With three or more controls not in a line it tests handedness: "
            "a mirrored control set (easting and northing swapped, or a y "
            "read downward) is refused unless on_mirror='warn'. Returns the "
            "transform, residuals per control, the check, and each of "
            "points converted; with handle + page it also flags points not "
            "on a plan_symbols symbol (on a label, or two names at one "
            "point)."),
        "parameters": {
            "type": "object",
            "properties": {
                "controls": {"type": "array", "items": {"type": "object"},
                             "description": "[{name, page: [x, y], local: "
                                            "[easting, northing]}]"},
                "north": {"type": "array", "items": {"type": "number"},
                          "minItems": 4, "maxItems": 4,
                          "description": "North arrow [x_tail, y_tail, "
                                         "x_head, y_head], page points."},
                "scale": {"type": "number",
                          "description": "Local units per page point. With "
                                         "controls it is checked against "
                                         "the fit."},
                "origin": {"type": "object",
                           "description": "With north: {page: [x, y], "
                                          "local: [easting, northing]}."},
                "points": {"type": "array", "items": {"type": "object"},
                           "description": "[{name, page: [x, y]}] to "
                                          "convert (plan_symbols centres)."},
                "on_mirror": {"type": "string", "enum": ["refuse", "warn"],
                              "description": "Default refuse."},
                "units": {"type": "string",
                          "description": "Name of the local unit (m, ft)."},
                "handle": HANDLE_SCHEMA,
                "page": {"type": "integer", "minimum": 0,
                         "description": "With handle: check points against "
                                        "this page's symbols."},
            },
            "required": [],
        },
    },
]


#: ``annotate_document`` as a host that asked for the plan markups sees it
#: (``toolkit_options={"plan_marks": True}``, or the toolkit's ``plan_marks``;
#: BACKLOG PL-50, PL-51): the plan kinds, the measurements, ``frames``,
#: ``preview`` and a plan markup's ``target``. Every other host is shown the
#: entry in :data:`TOOL_SPECS`, as before 0.19.0: in 0.19.0 the plan text went
#: to every host and made each call's schema half as large again (0.19.1).
#: The toolkit writes the plan kinds and takes ``frames`` and ``preview``
#: either way.
PLAN_MARK_ANNOTATE_SPEC = {
    "name": "annotate_document",
    "description": (
        "Write your review comments onto a COPY of the PDF as ordinary "
        "annotations — the reviewer opens the result in Bluebeam or "
        "Acrobat and sees notes, highlights, boxes, callouts and replies "
        "in the comments list like anyone else's. Use it to DELIVER a "
        "review, once you have read the pages and know what to say. Each "
        "markup names its kind, its 0-based page, its comment and ONE "
        "anchor. Anchor by quote whenever the comment is about text on "
        "the page — pass the words as printed and they are found for you, "
        "even if a letter was read wrong; that is what puts the mark on "
        "the right words. For a spot on a drawing use box, circle or "
        "callout with a bbox from read_document(with_locations=true) or a "
        "markup — same frame, no conversion — or, for something you found "
        "by LOOKING, the view and the thing's image_box (0-999 grid over "
        "that image) of a ZOOMED look in which the thing is legible, "
        "converted for you. A box read off a whole sheet can be tens of "
        "points off, so a small mark from a view wider than 300 pt, or an "
        "image_box that is the whole view, is skipped with the reason: "
        "zoom on the thing and anchor on the zoom. Never "
        "place a mark at a location you did not get from a tool result "
        "for that page: a box written from memory or estimated by eye "
        "lands in the wrong place. A box or circle can carry a short "
        "label drawn on the page beside it, where it covers the least of "
        "the drawing; on a sheet whose lettering runs up or down the "
        "page, give label_reads so the label runs the same way. Each "
        "kind has a fixed "
        "colour (box, circle and callout red; highlight and note "
        "yellow); there is no colour field. Give target — what the mark "
        "is on, in a few words or as printed — whenever the comment is a "
        "request or a remark rather than the thing's name. Reply to an "
        "existing comment with reply_to and its markup id from "
        "document_markups. Every comment is a DRAFT attributed to the AI "
        "author unless you are told to sign it otherwise, so say what is "
        "unresolved rather than asserting. The source document is never "
        "changed: output_path is a NEW file, and calling again with the "
        "same output_path adds to it. The result lists what went on and "
        "WHAT DID NOT — a markup whose quote is not on the page is "
        "skipped with a reason, not moved somewhere else, so read the "
        "skipped list and re-anchor those comments. PLAN MARKUPS (a "
        "survey plan's investigation points, a footprint, a route): "
        "symbol (a small glyph at one place, with its ID as label and "
        "its meaning as legend), label, line, arrow, polyline, polygon, "
        "cloud and legend, each with an optional color. They follow the "
        "same rule: a place comes from a tool result -- points or bbox "
        "in page points, a zoomed view with image_box / image_points, "
        "or a FRAME: give frames=[{id, units, control: [{page, anchor, "
        "x, y}, ...]}], each control point a page place you found (a "
        "grid intersection, a monument, a surveyed point, zoomed) "
        "with its real coordinates, and the fit reports each control "
        "point's residual, the scale and north, and refuses when they "
        "disagree; then anchor a mark as {frame, x, y} (or {frame, "
        "points}). Check the reported scale against the sheet's own. A "
        "place off the sheet is skipped and said. Labels are placed "
        "clear of each other, with a leader where they had to move; "
        "legend entries 'auto' lists each symbol's legend text. Give a "
        "plan markup a target (what on the sheet it should sit on, run "
        "along or span: 'the drawn manhole symbol MH-3', 'the north face "
        "of the wall') and, where the host has a look, the mark is "
        "looked at on the copy (plan_check); a proposed point with "
        "nothing drawn under it needs none. preview=true draws the marks "
        "on pictures of their pages without writing the copy, to look "
        "and adjust first. MEASUREMENTS: dimension, polylength and area write the PDF's "
        "own measurement markups, which a viewer lists with their "
        "values. Their scale is scale as printed on the sheet, or else "
        "the frame they are placed by (or the page's one fitted frame), "
        "or else the sheet's own calibration in the PDF; with none the "
        "mark is skipped. Each row's measure gives the value and the "
        "scale it used, and notes two scales that disagree. The "
        "result gives check_images: LOOK at them before you report."),
    "parameters": {
        "type": "object",
        "properties": {
            "handle": HANDLE_SCHEMA,
            "output_path": {
                "type": "string",
                "description": "Where to write the marked-up copy, e.g. "
                               "'<document>_marked.pdf'. Never the source."},
            "markups": {
                "type": "array",
                "description": "The comments to write, in order.",
                "items": {
                    "type": "object",
                    "properties": {
                        "kind": {
                            "type": "string",
                            "enum": ["note", "highlight", "box", "circle",
                                     "callout", "reply", "symbol",
                                     "label", "line", "arrow",
                                     "polyline", "polygon", "cloud",
                                     "legend", "dimension",
                                     "polylength", "area"],
                            "description": "note = a sticky note at a "
                                           "spot; highlight = over the "
                                           "words quoted; box = a red "
                                           "rectangle round a region; "
                                           "circle = a red ring round "
                                           "it (drawn round the whole "
                                           "box you give); callout = a "
                                           "text box with a leader "
                                           "pointing at a spot; reply = "
                                           "an answer threaded onto an "
                                           "existing markup. Plan "
                                           "kinds: symbol = a glyph at "
                                           "one place; label = text at "
                                           "one place; line / arrow = "
                                           "two points (the arrow's "
                                           "head at the second); "
                                           "polyline = 2+ points; "
                                           "polygon / cloud = 3+ points "
                                           "or a bbox; legend = a box of "
                                           "glyph + text rows. "
                                           "Measurements: dimension = a "
                                           "measured length between two "
                                           "points; polylength = a "
                                           "measured path, 2+ points; "
                                           "area = a measured area, 3+ "
                                           "points or a bbox."},
                        "page": {"type": "integer", "minimum": 0,
                                 "description": "0-based, as everywhere "
                                                "else."},
                        "comment": {"type": "string",
                                    "description": "What the markup says. "
                                                   "One point per markup."},
                        "quote": {"type": "string",
                                  "description": "Words on that page the "
                                                 "comment is about. "
                                                 "Matched exactly first, "
                                                 "then approximately."},
                        "bbox": {"type": "array",
                                 "items": {"type": "number"},
                                 "minItems": 4, "maxItems": 4,
                                 "description": "[x0,y0,x1,y1] in PDF "
                                                "points, displayed page, "
                                                "top-left origin. For a "
                                                "callout this is where "
                                                "its text box goes."},
                        "view": {"type": "array",
                                 "items": {"type": "number"},
                                 "minItems": 4, "maxItems": 4,
                                 "description": "With image_box, instead "
                                                "of bbox: the PDF-point "
                                                "rect a rendered image "
                                                "shows (its 'view') — "
                                                "the zoom in which the "
                                                "thing is legible."},
                        "image_box": {"type": "array",
                                      "items": {"type": "number"},
                                      "minItems": 4, "maxItems": 4,
                                      "description": "With view: the "
                                                     "thing's box on the "
                                                     "0-999 grid over "
                                                     "that image, as the "
                                                     "look reported it."},
                        "label": {"type": "string",
                                  "description": "Box, circle, "
                                                 "highlight or symbol: a "
                                                 "few words drawn ON the "
                                                 "page beside the mark "
                                                 "(the comment is what "
                                                 "opens in the comments "
                                                 "list); a label kind's "
                                                 "own text."},
                        "frame": {"type": "string",
                                  "description": "Plan kinds: the id of "
                                                 "a frame in frames; x, "
                                                 "y (or points) are then "
                                                 "in its units."},
                        "x": {"type": "number",
                              "description": "With frame: easting (or "
                                             "longitude)."},
                        "y": {"type": "number",
                              "description": "With frame: northing (or "
                                             "latitude)."},
                        "points": {"type": "array",
                                   "items": {"type": "array",
                                             "items": {"type": "number"},
                                             "minItems": 2,
                                             "maxItems": 2},
                                   "description": "Line, arrow, "
                                                  "polyline, polygon, "
                                                  "cloud: [[x, y], ...] "
                                                  "in page points, or "
                                                  "in the frame's units "
                                                  "with frame."},
                        "image_points": {"type": "array",
                                         "items": {"type": "array",
                                                   "items": {
                                                       "type": "number"},
                                                   "minItems": 2,
                                                   "maxItems": 2},
                                         "description": "With view: a "
                                                        "shape's points "
                                                        "on the 0-999 "
                                                        "grid of a "
                                                        "zoomed look."},
                        "glyph": {"type": "string",
                                  "enum": ["circle", "circle-cross",
                                           "half-filled-circle",
                                           "triangle", "square",
                                           "diamond", "star"],
                                  "description": "Symbol only."},
                        "fill": {"type": "boolean",
                                 "description": "Symbol: solid glyph; "
                                                "polygon / cloud: a "
                                                "see-through fill."},
                        "size": {"type": "number",
                                 "description": "Symbol: width in "
                                                "points (default 9)."},
                        "color": {"type": "string",
                                  "description": "Plan kinds only: a "
                                                 "name (red, blue, "
                                                 "green, black, ...) or "
                                                 "'#RRGGBB'. The review "
                                                 "kinds keep their fixed "
                                                 "colours."},
                        "width": {"type": "number",
                                  "description": "Line width in points "
                                                 "(plan kinds)."},
                        "legend": {"type": "string",
                                   "description": "Symbol, line or "
                                                  "cloud: what it means, "
                                                  "for a legend with "
                                                  "entries 'auto' (e.g. "
                                                  "'Proposed manhole')."},
                        "leader": {"type": "boolean",
                                   "description": "Symbol or label: "
                                                  "force (true) or "
                                                  "forbid (false) a "
                                                  "leader; left out, one "
                                                  "is drawn when the "
                                                  "label had to move "
                                                  "away."},
                        "entries": {"type": "array",
                                    "items": {"type": "object"},
                                    "description": "Legend only: [{glyph, "
                                                   "fill, color, text}] "
                                                   "(kind line or cloud "
                                                   "for a line's or a "
                                                   "cloud's row). Left "
                                                   "out: every mark of "
                                                   "this call that has a "
                                                   "legend text."},
                        "position": {"type": "string",
                                     "enum": ["free-area", "top-left",
                                              "top-right", "bottom-left",
                                              "bottom-right"],
                                     "description": "Legend only: "
                                                    "'free-area' "
                                                    "(default: the "
                                                    "clearest place) or "
                                                    "a corner; a bbox "
                                                    "puts it there "
                                                    "instead."},
                        "scale": {"type": "string",
                                  "description": "Measurements: the "
                                                 "scale as the sheet "
                                                 "prints it ('1:500', "
                                                 "'1 in = 20 ft'). Left "
                                                 "out: the mark's frame, "
                                                 "then the sheet's own "
                                                 "calibration."},
                        "units": {"type": "string",
                                  "enum": ["m", "cm", "mm", "ft", "in",
                                           "yd"],
                                  "description": "Measurements: the unit "
                                                 "the value is stated "
                                                 "in."},
                        "offset": {"type": "number",
                                   "description": "Dimension only: how "
                                                  "far (points) the "
                                                  "dimension line stands "
                                                  "off its two points; "
                                                  "negative for the "
                                                  "other side."},
                        "target": {"type": "string",
                                   "description": "What the mark is ON, "
                                                  "in a few words or as "
                                                  "printed (the tag, the "
                                                  "line of text, the "
                                                  "dimension). Not drawn; "
                                                  "it is what a check of "
                                                  "the mark's place "
                                                  "compares with. For a "
                                                  "plan markup: what on "
                                                  "the sheet it should "
                                                  "sit on, run along or "
                                                  "span."},
                        "label_reads": {
                            "type": "string",
                            "enum": ["across", "up", "down",
                                     "upside_down"],
                            "description": "With label only: which way "
                                           "the label reads as the page "
                                           "is shown — up (bottom to "
                                           "top) or down (top to "
                                           "bottom) where the drawing's "
                                           "own lettering runs that "
                                           "way. Left out, it follows "
                                           "the page's text beside the "
                                           "mark (across where the "
                                           "lettering is not text)."},
                        "point": {"type": "array",
                                  "items": {"type": "number"},
                                  "minItems": 2, "maxItems": 2,
                                  "description": "[x,y] in the same "
                                                 "frame."},
                        "points_at": {"type": "array",
                                      "items": {"type": "number"},
                                      "minItems": 2, "maxItems": 2,
                                      "description": "Callout only: the "
                                                     "spot its leader "
                                                     "aims at."},
                        "reply_to": {"type": "string",
                                     "description": "Reply only: the "
                                                    "markup id from "
                                                    "document_markups "
                                                    "(e.g. 'p3.m1')."},
                        "author": {"type": "string",
                                   "description": "Overrides the author "
                                                  "for this one markup."},
                        "min_score": {"type": "integer", "minimum": 50,
                                      "maximum": 100,
                                      "description": "Lowest fuzzy score "
                                                     "a quote may match "
                                                     "at (default 80; "
                                                     "about 75 for a "
                                                     "short quote)."},
                    },
                    "required": ["kind", "page", "comment"],
                },
            },
            "author": {"type": "string",
                       "description": "Who every markup is signed by. "
                                      "Defaults to the host's AI author."},
            "append": {"type": "boolean",
                       "description": "Default true: an output_path that "
                                      "already exists is added to. false "
                                      "starts the marked-up copy again "
                                      "from the source."},
            "frames": {"type": "array",
                       "items": {"type": "object"},
                       "description": "Survey frames for plan markups: "
                                      "[{id, units ('m', 'ft', 'usft' or "
                                      "'deg' for lon/lat), transform "
                                      "('similarity' default, or "
                                      "'affine'), tolerance_pt (default "
                                      "5), control: [{page, anchor: "
                                      "{bbox | point | view + "
                                      "image_box}, x, y}, ...]}]. Two "
                                      "control points fix a similarity "
                                      "exactly, with no check; give "
                                      "three or more, spread out."},
            "check_images": {"type": "boolean",
                             "description": "Default true: a PNG of "
                                            "each page plan markups went "
                                            "on, to look at."},
            "preview": {"type": "boolean",
                        "description": "Draw the marks on pictures of "
                                       "their pages WITHOUT writing the "
                                       "copy (check_images), to look and "
                                       "adjust first; call again without "
                                       "it to write."},
        },
        "required": ["handle", "output_path", "markups"],
    },
}


def annotate_spec(plan_marks=False):
    """``annotate_document``'s spec: the one every host is shown, or, with
    ``plan_marks``, :data:`PLAN_MARK_ANNOTATE_SPEC`."""
    if plan_marks:
        return PLAN_MARK_ANNOTATE_SPEC
    return next(s for s in TOOL_SPECS if s["name"] == "annotate_document")

#: The sheet tools: a toolkit offers them only when it is built with
#: ``sheet_tools=True``, so the tools above are what every host has had and
#: these are a host's choice. Kept out of :data:`TOOL_SPECS` for that
#: reason: a host that reads the list gets no new tool it did not ask for.
SHEET_TOOL_SPECS = [
    {
        "name": "sheet_index",
        "description": (
            "The drawing set's sheets, read from their title blocks: for "
            "each sheet its page, its sheet number, its title, scale and "
            "latest revision as the title block prints them, and the view "
            "marks recognised on it. Use it to turn a sheet number into a page "
            "(\"the callouts on S-201\") and to check the document against "
            "the index printed on its cover sheet. A row with from was not "
            "read from the place the set's title blocks print the number "
            "(from says how it was found); a row marked duplicate shares "
            "its number with another page. A sheet whose number could not "
            "be read (no text layer, or none found in its text) is listed "
            "under not_indexed with the reason, unless the PDF's page label "
            "names it (from: page label): read its title block by viewing "
            "it. Continues via next_offset."),
        "parameters": {
            "type": "object",
            "properties": {
                "handle": HANDLE_SCHEMA,
                "offset": {"type": "integer", "minimum": 0},
            },
            "required": ["handle"],
        },
    },
    {
        "name": "check_cross_references",
        "description": (
            "The callouts it can read in the text layer of the drawing "
            "set, checked against the sheet index and against the view "
            "marks recognised on the sheet each names. It reads a bubble "
            "whose view number and sheet number are separate pieces of "
            "upright text, the view number centred over a sheet number "
            "shaped like the document's own, and \"view/sheet\" written in "
            "a note. It misses a bubble lettered as one piece of text or "
            "drawn as lines, a turned callout, an elevation marker's "
            "views other than its top one, and a bubble whose sheet half "
            "reads \"-\" or \"SIM\". A view mark is a bubble naming its "
            "own sheet with a title beside it. Each status is one fact (the "
            "why gives the detail). resolved: the sheet is in this document "
            "and a mark for that view was recognised on it. unresolved: the "
            "sheet is in this document and view marks were recognised on "
            "it, none for that view. not_in_document: no sheet with that "
            "number was read in this document, and the text of no sheet "
            "that could not be indexed holds that number (one whose number "
            "is drawn as lines may still be it: the why names those pages). "
            "cannot_tell: the text cannot show which "
            "(a sheet that could not be indexed may be it, a sheet number "
            "is read on two pages, or the sheet has no text layer, no "
            "recognised view mark, or a lone number with words beside it "
            "that may be that view's title). not_in_document is a finding "
            "only if this file is the whole set: compare the drawing index "
            "on the cover sheet; in a file that is part of a set it is "
            "expected. Flagged callouts come first, each with the box it is "
            "drawn in: view it before you comment. Callouts on a sheet with "
            "no text layer are not listed (n_sheets_without_text says how "
            "many sheets that is). Whether a detail suits the place it is "
            "called from is yours to judge. Filter by pages or by status. "
            "Continues via next_offset."),
        "parameters": {
            "type": "object",
            "properties": {
                "handle": HANDLE_SCHEMA,
                "pages": PAGES_SCHEMA,
                "status": {"type": "string",
                           "enum": ["unresolved", "not_in_document",
                                    "cannot_tell", "resolved"]},
                "offset": {"type": "integer", "minimum": 0},
            },
            "required": ["handle"],
        },
    },
    {
        "name": "check_schedule_marks",
        "description": (
            "The schedules it can read in the text layer of this "
            "document (a drawing set), and the marks drawn on its sheets "
            "checked against them both ways. A schedule is a table titled "
            "SCHEDULE, or one with a column headed MARK, TAG, NO., NUMBER "
            "or ID and three columns or more; a legend, keynote list, "
            "revision block or sheet index is not one, and a schedule "
            "printed over two sheets is one. Each schedule's mark form is "
            "learnt from its own rows (W-1, EF-2, FCU-1-1, LP-4A, 101; a "
            "cell \"EF-3, EF-4\" gives both): a mark is drawn where a "
            "piece of text, or of hidden CAD text, is that mark alone, on "
            "any sheet, outside the schedules. Each item is one fact (the "
            "why gives the detail). no_row: a mark drawn on a sheet fits a "
            "schedule's form and no schedule of that form has a row for "
            "it. no_mark: a row of a schedule titled SCHEDULE whose mark is "
            "drawn on no sheet and named in no note or range. "
            "may_be_on_unread_sheet: a row not found, or a mark with no row "
            "(a part of the schedule may be there), where some sheets' "
            "drawing is not read: no usable text (listed under "
            "unread_sheets), the drawing in an image, or no text outside "
            "the title block (lettered as lines; see notes). cannot_tell: "
            "the text does not settle it (a row named only in a note or a "
            "range; a row of a table with no SCHEDULE title; rows of a "
            "schedule mostly found in no sheet's text, as where its marks "
            "are drawn as lines, or whose marks found are hidden CAD text "
            "only while a sheet that could show them has none; a plain "
            "number whose lettering does not tell it from "
            "room numbers or dimensions; more marks of a form with no row "
            "than its rows found; a mark with no row where a cell of the "
            "schedule could not be read). A plain number (101) is taken as "
            "a mark only in the lettering the schedule's other marks are "
            "drawn in on that sheet, where it shows two or more of them; on "
            "a sheet showing fewer, one in the lettering they have on other "
            "sheets is cannot_tell. A mark of one or two characters (A, 3, "
            "12) with no row is not looked for; a row of one drawn on no "
            "sheet is cannot_tell. It misses a turned schedule and a table "
            "with no SCHEDULE title and no mark heading. View an item at its "
            "bbox, and the schedule's row, before you comment. Each item "
            "has its sheet, page (0-based) and pdf_page (1-based) and its "
            "schedule; filter by pages or status. Continues via "
            "next_offset."),
        "parameters": {
            "type": "object",
            "properties": {
                "handle": HANDLE_SCHEMA,
                "pages": PAGES_SCHEMA,
                "status": {"type": "string",
                           "enum": ["no_row", "no_mark",
                                    "may_be_on_unread_sheet",
                                    "cannot_tell"]},
                "offset": {"type": "integer", "minimum": 0},
            },
            "required": ["handle"],
        },
    },
]

#: The drawing tools (BACKLOG DR-44): a toolkit offers them only when it is
#: built with ``drawing_tools=True``. Kept out of :data:`TOOL_SPECS` for the
#: reason :data:`SHEET_TOOL_SPECS` is: a host that reads the list gets no
#: new tool it did not ask for.
DRAWING_TOOL_SPECS = [
    {
        "name": "drawing_geometry",
        "description": (
            "Read one page's DRAWN GEOMETRY (the PDF's own vector lines and "
            "text, not a picture of it) for drafting constructs: dimensions "
            "(the value and the two points it spans), leaders (the note and "
            "the point its arrow touches), callout bubbles, revision clouds "
            "and the title block. A fallback for a CAD drawing whose text "
            "and look have not settled a question (a dense or old sheet, "
            "lettering drawn as lines), not a first step. Each item is "
            "found by its shape: exact where it is drawn, but confirm one "
            "on a render before relying on it. The result says what the "
            "sheet is: a vector drawing, one whose lettering is drawn as "
            "lines (values then come back empty), or mostly a picture. A "
            "scan has no drawn geometry and is refused: read it by looking. "
            "Points are PDF points on the displayed page (top-left origin, "
            "y down), as render_region and annotate_document take them; "
            "page counts from 0."),
        "parameters": {
            "type": "object",
            "properties": {
                "handle": HANDLE_SCHEMA,
                "page": {"type": "integer", "minimum": 0},
                "find": {"type": "array",
                         "items": {"type": "string",
                                   "enum": ["dimensions", "leaders",
                                            "callouts", "revision_clouds",
                                            "title_block"]},
                         "description": "Which constructs (default all)."},
                "bbox": {"type": "array", "items": {"type": "number"},
                         "minItems": 4, "maxItems": 4,
                         "description": "Only items touching this part of "
                                        "the page, PDF points, displayed "
                                        "page."},
            },
            "required": ["handle", "page"],
        },
    },
]
