# planlens.draw: a drawing sheet from a typed description

BACKLOG PL-53 (the app's repository). The engine came from the
GeotechStaffEngineer app's drawing layer of 5.36.0 (`dxf_export/`, MIT, the
same owner), so Document Review can draw too. The app's sheets come out the
same: nine descriptions, four of them full wall sections, drawn by both
engines on 2026-12-26 gave the same entities and the same picture, pixel for
pixel (`module_work/dxf_drawing_sets/compare_port.py` in the app's
repository).

## What it is

- **Data in, no code.** A description (`drawing_sheet/1`; `/2` for a plan)
  holds outlines with a hatch, lines, bars, dimensions, callouts, notes, one
  table, the title block and the sheet; a plan has symbols too. Fixed code draws it. An unknown key, or a value
  over a limit, is refused by name.
- **One file, three views.** The DXF is the drawing. The PDF page and the
  PNG are drawn from that same document, so they cannot drift from it.
- **What a description cannot set.** Layers, colours, line weights, text
  heights, the border, the scale bar, the stamp and file paths are the
  code's or the host's. A dimension's number is measured from its two
  points; there is no field to type one.
- **Nothing in it is a fixed kind of drawing.** Sections, details, boring
  plans and pile layouts are combinations of the same parts. A symbol set
  has the name and the mark its description gives it; the engine does not
  know what a boring is.
- **Repeatable.** ezdxf nudges each hatch pattern's origin by a random
  hair; the page is drawn from the same starting point every time, so the
  same description gives the same picture on every host. The lettering is
  DejaVu Sans, shipped in `fonts/` with its licence, so a host with no
  fonts letters the same sheet.

## Plans (`"view": "plan"`)

- **The site's own metres.** Coordinates are easting, northing, as the
  source gives them; the DXF's model space is the same metres
  (`$INSUNITS` 6), so it lies over a survey file. North is up. The sheet
  (border, title block, lettering) is drawn round the site at N / 1000
  metres to a printed millimetre (`SheetInfo.k`).
- **Symbols are blocks** at their coordinates, on their layer, with the ID,
  the set and any `data` as hidden attributes, so a CAD user can list them.
  The shapes are the plan markups' (`plan_marks.GLYPHS`). One differs: a
  filled `circle-cross` has two opposite quarters black, since a sheet has
  no white to cross a black disc with.
- **Labels are placed by the code** (`plan.place_labels`): beside the symbol
  where it is clear, else further out with a thin leader. A place costs most
  for covering a text or a symbol, then for crossing another leader, then for
  a line of the drawing behind it. Labels that found no clear place move
  again with the others where they stand, and the best arrangement found is
  kept. What is still not clear, the `labels` check says.
- **The legend** is made from what is drawn: each symbol set used, then each
  kind of outline and line, once. General, hidden and centre lines are not
  in it.
- **Existing and new** (`status`): the standard's status code on the layer
  (`-E`, `-N`; an excavation has layers of its own), and existing things
  drawn lighter.
- **The grid** is crosses at round eastings and northings, numbered along
  the left and lower edges; a cross that would run through a number or a
  callout is left out.
- **What the coordinates are** is the first note, in the words given; a plan
  that names no coordinate system says so, and `title_block` reports it.
- Base plans are not read yet: a plan is drawn from coordinates. A user's
  DXF as the background is meant to come in as an external reference or a
  copied block under this same model space.

## Layers

`layers.py` holds the US National CAD Standard's names, each read from
print: ERDC/ITL TR-12-6, A/E/C CAD Standard, Release 6.0 (August 2015),
Appendix A, with its page. That standard follows the NCS layer guidelines;
its Release 6.1 (ERDC/ITL TR-19-7, 2019) was not read. The colours, weights
and line types are this engine's: the standard recommends its own and lets a
drawing change them for clarity (section 4.2.1). Two choices to know:

- a section's ground line is `C-GRAD-FNSH` (finished grade), since the
  sections drawn today are designs;
- centre lines and general lines share `S-DETL-GRPH` (`B-DETL-GRPH` on a
  plan): the standard has no general centre-line layer.

## The host's part

`SheetStyle` (or `toolkit_options={"draw_sheets": {...}}` in the host
layer): the stamp's words (never empty), the sheet size a description that
names none gets, and title-block fields the host fills, which win over the
description's.

`draw_dxf_sheet` in `planlens.review` is offered only to a host that asks.
Files go into the working folder under the first free name, never over one
already there. `preview` draws the picture into the host's scratch folder
and writes nothing else.

## Checks

`checks.py` reads the finished DXF back from its own bytes and compares it
with what was asked for, part by part; its texts are read a second time by
planlens' own drawing reader. A failed `audit`, `layers`, `text_height`,
`read_back`, `scale_bar`, `inside`, `legend` or `picture` stops the sheet.
`picture` reads the PNG, not the DXF: the first plan drawn passed every other
check and its page was blank. `labels` (text on text or on a symbol, or a line
through a label) and `title_block` (an empty field) are said and the sheet is
handed over. A slanted dimension's
number is not checked against lines: its box is wider than the number.

The checks say nothing about whether the drawing is right for its purpose.
That is the look's job, and the engineer's.

## Limits

2,000 items, 20,000 points in all, 300 characters a note or callout, 40
notes, a table of 40 rows by 8 columns, coordinates within 10 km (a plan's
within 20,000 km, any grid's), 12 symbol sets and 500 symbols. One sheet
per call, metric ratio scales, landscape. A sheet that takes longer than 60 s
to draw is refused (hundreds of full-sheet hatches would; a wall section
takes about 1 s). Text heights are 2.5 mm, and 3.5
for the title and the stamp.

## Not built yet

Profiles and sets of sheets (PL-53, phase 3); a user's base plan as the
background.
