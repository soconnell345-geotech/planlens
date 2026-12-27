"""
A sheet's DXF document drawn as a PDF page and a PNG, checked and written.

The page is drawn from the ezdxf document itself, by ezdxf's drawing add-on
with its PyMuPDF backend, at the sheet's size and at exactly 1:N; the PNG is
that PDF page rasterised. So the picture IS the DXF an engineer opens, not a
second drawing that could drift from it. The PDF is vector; its lettering is
drawn as outlines, so it is not selectable text.
"""

from __future__ import annotations

import io
import os
import random
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, Optional

from planlens.draw.checks import check_picture, check_sheet, failed
from planlens.draw.description import Drawing, DrawingError
from planlens.draw.lettering import ensure_fonts
from planlens.draw.sheet import SheetInfo, build_dxf
from planlens.draw.style import SheetStyle

#: The PNG's resolution: a letter sheet is 2,200 x 1,700 px.
PNG_DPI = 200

#: A sheet that takes longer than this to draw is refused: a description
#: within every limit can still ask for hundreds of hatches over the whole
#: sheet. Measured 2026-12-26 on a laptop: a wall section about 1 s, 40
#: full-sheet hatches 14 to 19 s, 1,000 callouts 58 s.
MAX_SECONDS = 60.0

#: The three files of a sheet.
KINDS = ("dxf", "pdf", "png")


def dxf_bytes(doc) -> bytes:
    """The document as DXF text, in the DXF's own encoding."""
    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode(doc.output_encoding, errors="replace")


@contextmanager
def _same_every_time() -> Iterator[None]:
    """ezdxf moves each hatch pattern's origin by a small random amount (so
    its lines miss the outline's corners); started from the same place, the
    same description draws the same page every time. The caller's own
    random numbers go on where they were."""
    state = random.getstate()
    random.seed(0)
    try:
        yield
    finally:
        random.setstate(state)


def pdf_page_bytes(doc, info: SheetInfo,
                   deadline: Optional[float] = None) -> bytes:
    """``doc``'s model space as a one-page vector PDF of the sheet's size,
    black on white, at 1:``info.scale``. Raises :class:`~planlens.draw.
    description.DrawingError` past ``deadline`` (``time.monotonic``;
    default: :data:`MAX_SECONDS` from now)."""
    try:
        from ezdxf.addons.drawing import (Frontend, RenderContext, config,
                                          layout)
    except ImportError as exc:
        # ezdxf's drawing add-on imports Pillow, which planlens does not
        # require
        raise DrawingError(
            "drawing a sheet needs the Pillow package (ezdxf's drawing "
            "add-on imports it), which is not installed here: pip install "
            f"planlens[draw] ({exc})") from None
    from ezdxf.math import BoundingBox2d

    from planlens.dxf.plot import timed_backend

    if deadline is None:
        deadline = time.monotonic() + MAX_SECONDS

    def in_time() -> None:
        if time.monotonic() > deadline:
            raise DrawingError(
                f"The sheet took longer than {MAX_SECONDS:g} s to draw. "
                "Give fewer hatched outlines, bars or callouts, or split it "
                "into two sheets.")

    class TimedFrontend(Frontend):
        def draw_entity(self, entity, properties):
            in_time()
            super().draw_entity(entity, properties)

    ensure_fonts()
    backend = timed_backend(in_time)()
    cfg = config.Configuration(
        background_policy=config.BackgroundPolicy.WHITE,
        color_policy=config.ColorPolicy.BLACK,
        lineweight_policy=config.LineweightPolicy.ABSOLUTE,
    )
    with _same_every_time():
        TimedFrontend(RenderContext(doc), backend, config=cfg).draw_layout(
            doc.modelspace())
    page = layout.Page(info.sheet_width_mm, info.sheet_height_mm,
                       layout.Units.mm, margins=layout.Margins.all(0.0))
    # The page is the sheet's own rectangle in model space, whatever the
    # content holds: centring on the content's box instead would let one
    # over-long word slide the whole sheet, stamp and all, off the page.
    x0, y0 = info.origin
    n = info.k                  # model units to a millimetre of the sheet
    sheet_box = BoundingBox2d([(x0, y0), (x0 + n * info.sheet_width_mm,
                                          y0 + n * info.sheet_height_mm)])
    settings = layout.Settings(fit_page=False, scale=1.0 / n)
    return backend.get_pdf_bytes(page, settings=settings,
                                 render_box=sheet_box)


def png_bytes(pdf: bytes, dpi: int = PNG_DPI) -> bytes:
    """The PDF page as a PNG."""
    import pymupdf

    with pymupdf.open(stream=pdf, filetype="pdf") as document:
        return document[0].get_pixmap(dpi=dpi, alpha=False).tobytes("png")


def render_sheet(drawing: Drawing, style: Optional[SheetStyle] = None, *,
                 png_dpi: int = PNG_DPI) -> Dict[str, Any]:
    """``drawing`` as its three files, in memory, with its checks.

    Returns ``{"dxf", "pdf", "png": bytes, "info": SheetInfo, "checks":
    [...]}``; the PDF and the PNG are drawn from the DXF document. Raises
    :class:`~planlens.draw.description.DrawingError` for a drawing that
    does not fit its sheet, or whose finished file fails a check that
    refuses it."""
    if not isinstance(drawing, Drawing):
        raise DrawingError("render_sheet takes a Drawing "
                           "(Drawing.from_dict(description)).")
    deadline = time.monotonic() + MAX_SECONDS
    doc, info = build_dxf(drawing, style)
    data = dxf_bytes(doc)
    checks = check_sheet(data, drawing, info)
    _refuse(checks)
    pdf = pdf_page_bytes(doc, info, deadline)
    png = png_bytes(pdf, png_dpi)
    checks.append(check_picture(png, info))
    _refuse(checks)
    return {"dxf": data, "pdf": pdf, "png": png, "info": info,
            "checks": checks}


def _refuse(checks: List[Dict[str, Any]]) -> None:
    """Raise for the checks that refuse the sheet."""
    bad = failed(checks)
    if bad:
        raise DrawingError(
            "The finished sheet failed its own checks and is not handed "
            "over: " + " ".join(f"{c['name']}: {c['detail']}." for c in bad))


@dataclass
class SheetResult:
    """What :func:`write_sheet` wrote: one drawing as a DXF, a PDF page and
    a PNG, with its checks."""
    dxf_path: str = ""
    pdf_path: str = ""
    png_path: str = ""
    sheet: str = "letter"
    sheet_width_mm: float = 0.0
    sheet_height_mm: float = 0.0
    scale: int = 1
    scale_chosen_by: str = "code"
    stamp: str = ""
    counts: Dict[str, int] = field(default_factory=dict)
    layers: List[str] = field(default_factory=list)
    n_entities: int = 0
    checks: List[Dict[str, Any]] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        out = {k: getattr(self, k) for k in (
            "dxf_path", "pdf_path", "png_path", "sheet", "sheet_width_mm",
            "sheet_height_mm")}
        out.update(scale=f"1:{self.scale}", scale_n=self.scale,
                   scale_chosen_by=self.scale_chosen_by, stamp=self.stamp,
                   counts=dict(self.counts), layers=list(self.layers),
                   n_entities=self.n_entities,
                   checks=[{k: c[k] for k in ("name", "passed", "detail")}
                           for c in self.checks],
                   warnings=list(self.warnings))
        return out


def _stem(path: str) -> str:
    root, ext = os.path.splitext(path)
    return root if ext.lower().lstrip(".") in KINDS else path


def _free_stem(stem: str) -> str:
    """``stem``, else ``"<stem> (2)"`` and on: the first none of whose
    three files exists. A file already there is never written over."""
    for k in range(1, 1001):
        name = stem if k == 1 else f"{stem} ({k})"
        if not any(os.path.exists(f"{name}.{ext}") for ext in KINDS):
            return name
    raise DrawingError(f"1,000 files are already named like {stem!r}; give "
                       "another name.")


def write_sheet(drawing: Drawing, path: str,
                style: Optional[SheetStyle] = None, *,
                png_dpi: int = PNG_DPI) -> SheetResult:
    """Write ``drawing`` as ``<name>.dxf``, ``<name>.pdf`` and
    ``<name>.png`` (``path`` with or without one of those endings), under
    the first free name: never over a file already there.

    Raises :class:`~planlens.draw.description.DrawingError` for a drawing
    the engine refuses; nothing is written then."""
    files = render_sheet(drawing, style, png_dpi=png_dpi)
    info: SheetInfo = files["info"]
    stem = _free_stem(os.path.abspath(_stem(path)))
    os.makedirs(os.path.dirname(stem) or ".", exist_ok=True)
    paths = {}
    for ext in KINDS:
        paths[ext] = f"{stem}.{ext}"
        with open(paths[ext], "xb") as handle:
            handle.write(files[ext])
    said = [f"Check {c['name']}: {c['detail']}." for c in
            failed(files["checks"], refusing=False)]
    return SheetResult(
        dxf_path=paths["dxf"], pdf_path=paths["pdf"], png_path=paths["png"],
        sheet=info.sheet, sheet_width_mm=info.sheet_width_mm,
        sheet_height_mm=info.sheet_height_mm, scale=info.scale,
        # a builder that chose the scale itself says so on the drawing
        scale_chosen_by=getattr(drawing, "scale_chosen_by",
                                info.scale_chosen_by),
        stamp=info.stamp, counts=dict(info.counts), layers=list(info.layers),
        n_entities=info.n_entities, checks=files["checks"],
        # a builder's own warnings (drawing.layout_warnings) come first
        warnings=(list(getattr(drawing, "layout_warnings", []))
                  + list(info.warnings) + said))


__all__ = ["PNG_DPI", "MAX_SECONDS", "KINDS", "dxf_bytes", "pdf_page_bytes", "png_bytes",
           "render_sheet", "SheetResult", "write_sheet"]
