# planlens.draw: a drawing sheet from a typed description

BACKLOG PL-53 (the app's repository). The engine came from the
GeotechStaffEngineer app's drawing layer of 5.36.0 (`dxf_export/`, MIT, the
same owner), so Document Review can draw too. The app's sheets come out the
same: nine descriptions, four of them full wall sections, drawn by both
engines on 2026-12-26 gave the same entities and the same picture, pixel for
pixel (`module_work/dxf_drawing_sets/compare_port.py` in the app's
repository).

## What it is

- **Data in, no code.** A description (`drawing_sheet/1`) holds outlines
  with a hatch, lines, bars, dimensions, callouts, notes, one table, the
  title block and the sheet. Fixed code draws it. An unknown key, or a value
  over a limit, is refused by name.
- **One file, three views.** The DXF is the drawing. The PDF page and the
  PNG are drawn from that same document, so they cannot drift from it.
- **What a description cannot set.** Layers, colours, line weights, text
  heights, the border, the scale bar, the stamp and file paths are the
  code's or the host's. A dimension's number is measured from its two
  points; there is no field to type one.
- **Nothing in it is a fixed kind of drawing.** Sections, details and
  layouts are combinations of the same parts.
- **Repeatable.** ezdxf nudges each hatch pattern's origin by a random
  hair; the page is drawn from the same starting point every time, so the
  same description gives the same picture on every host. The lettering is
  DejaVu Sans, shipped in `fonts/` with its licence, so a host with no
  fonts letters the same sheet.

## Layers

`layers.py` holds the US National CAD Standard's names, each read from
print: ERDC/ITL TR-12-6, A/E/C CAD Standard, Release 6.0 (August 2015),
Appendix A, with its page. That standard follows the NCS layer guidelines;
its Release 6.1 (ERDC/ITL TR-19-7, 2019) was not read. The colours, weights
and line types are this engine's: the standard recommends its own and lets a
drawing change them for clarity (section 4.2.1). Two choices to know:

- a ground line is `C-GRAD-FNSH` (finished grade), since the sections drawn
  today are designs; existing and new ground come with the plans;
- centre lines and general lines share `S-DETL-GRPH`: the standard has no
  general centre-line layer.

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
`read_back`, `scale_bar` or `inside` stops the sheet. `labels` (text on text,
or a line through a callout's or a dimension's text) and `title_block` (an
empty field) are said and the sheet is handed over. A slanted dimension's
number is not checked against lines: its box is wider than the number.

The checks say nothing about whether the drawing is right for its purpose.
That is the look's job, and the engineer's.

## Limits

2,000 items, 20,000 points in all, 300 characters a note or callout, 40
notes, a table of 40 rows by 8 columns, coordinates within 10 km. One sheet
per call, metric ratio scales, landscape. A sheet that takes longer than 60 s
to draw is refused (hundreds of full-sheet hatches would; a wall section
takes about 1 s). Text heights are 2.5 mm, and 3.5
for the title and the stamp.

## Not built yet

Plans (site coordinates, symbols, a north arrow, a legend, existing and new),
profiles, and sets of sheets: PL-53 phases 2 and 3.
