"""Draw, then look: the host's look checks plan markups on the copy
(BACKLOG PL-51).

:mod:`planlens.review.markup_check` checks the review kinds (a box, a circle,
a callout, a highlight, a note) against the thing each names. A plan markup
(a symbol, a line, a cloud, a dimension) is placed differently: by survey
coordinates through a fitted frame, or by points a tool gave, so what can go
wrong is a misread control point, a coordinate in the wrong column, or the
wrong feature chosen. The owner, 2026-12-09: "draw a line with known
coordinates and then take a look at it".

So a plan markup that names its ``target`` (what on the sheet it should sit
on, run along, enclose or span: "the drawn boring symbol B-3", "the north
face of the wall") is looked at the way a person would: a crop of the copy
around the mark is rendered, and the host's look is asked one narrow
question about it. planlens renders and asks; it never calls a model (the
look is the host's, as in :mod:`~planlens.review.markup_check`).

A mark with no target is not checked, and the result says how many: a
proposed boring has nothing drawn under it to compare with, and a check
would only report blank paper. The agent still has the check pictures of
the whole page (``check_images``).
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional, Sequence

#: The plan kinds a look can check against a named target (a label and a
#: legend are text the agent wrote, with nothing on the sheet to sit on).
CHECK_PLAN_KINDS = ("symbol", "line", "arrow", "polyline", "polygon",
                    "cloud", "dimension", "polylength", "area")

#: At most this many marks are looked at in one call; the rest are counted.
PLAN_MAX_CHECKS = 40

#: Parallel looks.
WORKERS = 4

#: Paper shown round the mark, in points, so the look sees what is there.
CONTEXT_PT = 48.0

_WHAT = {
    "symbol": "a {c} symbol (a plan markup just placed) near the middle",
    "line": "a {c} line (a plan markup just placed)",
    "arrow": "a {c} arrow (a plan markup just placed)",
    "polyline": "a {c} line through several points (a plan markup just "
                "placed)",
    "polygon": "a {c} outline (a plan markup just placed)",
    "cloud": "a {c} revision cloud (a plan markup just placed)",
    "dimension": "a {c} dimension line with an arrow at each end and its "
                 "length written along it (a measurement just placed)",
    "polylength": "a {c} measured line through several points, its length "
                  "written beside it (a measurement just placed)",
    "area": "a {c} shaded outline, its area written inside (a measurement "
            "just placed)",
}

_ASK = {
    "symbol": "Is the symbol centred on {t}?",
    "line": "Does the line run along {t}?",
    "arrow": "Does the arrow point at {t}?",
    "polyline": "Does the line follow {t}?",
    "polygon": "Does the outline enclose {t}?",
    "cloud": "Does the cloud enclose {t}?",
    "dimension": "Does it measure {t}: do its two ends sit on the things "
                 "named?",
    "polylength": "Does it follow {t}, from end to end?",
    "area": "Does the outline enclose {t}, following its edge?",
}

NO_LOOK_NOTE = ("the host has no look, so no plan markup was checked: LOOK "
                "at check_images yourself")
MISPLACED_NOTE = (
    "a plan markup is not on what it names: look at its check image, then "
    "fix the cause (a frame's residuals say which control point disagrees; "
    "a coordinate pair may be swapped), take the mark out (remove) and "
    "write it again")
NO_TARGET_NOTE = (
    "plan markups without a target were not checked: give one (what on the "
    "sheet the mark should sit on, run along or span) to have it checked; a "
    "proposed point with nothing drawn under it needs none")


def _colour(spec: Dict[str, Any]) -> str:
    c = spec.get("color", spec.get("colour"))
    if isinstance(c, str) and c.strip() and not c.strip().startswith("#"):
        return c.strip().lower()
    return "red" if c is None else "coloured"


def question(kind: str, target: str, colour: str, size: Sequence[int]
             ) -> str:
    """The one question the look is asked about a plan markup's crop."""
    w, h = int(size[0]), int(size[1])
    return (
        f"This {w} x {h} pixel picture is a crop of a drawing sheet. On it "
        f"is {_WHAT[kind].format(c=colour)}. Look past the markup to the "
        f"drawing under it. {_ASK[kind].format(t=target)} Answer with JSON "
        'only: {"seen": "the drawn thing under or at the markup, in a few '
        'words, or blank paper", "on_target": true or false, "sure": true '
        "or false}")


def _crop(bbox: Sequence[float], page_size: Sequence[float]) -> List[float]:
    x0, y0, x1, y1 = (float(v) for v in bbox)
    w, h = float(page_size[0]), float(page_size[1])
    return [max(0.0, x0 - CONTEXT_PT), max(0.0, y0 - CONTEXT_PT),
            min(w, x1 + CONTEXT_PT), min(h, y1 + CONTEXT_PT)]


def plan_marks_to_check(result: Dict[str, Any], specs: Sequence[Any]
                        ) -> List[Dict[str, Any]]:
    """Every written plan markup of a checkable kind, paired with its spec
    (rows come back in spec order), each with its target or ``None``."""
    from planlens.review.markup_check import _rows_with_specs
    out = []
    for item in _rows_with_specs(result, specs):
        row, spec = item["row"], item["spec"]
        if row.get("kind") not in CHECK_PLAN_KINDS:
            continue
        target = spec.get("target")
        item["target"] = (" ".join(str(target).split())[:160]
                          if target and str(target).strip() else None)
        out.append(item)
    return out


def _check_one(pdf_bytes: bytes, item: Dict[str, Any],
               page_sizes: Dict[int, Sequence[float]], look
               ) -> Dict[str, Any]:
    from planlens.review.markup_check import _bool, _parse, _render_crop
    row, spec = item["row"], item["spec"]
    page = int(row.get("page") or 0)
    out = {"index": item["index"], "page": page, "pdf_page": page + 1,
           "kind": row.get("kind"), "target": item["target"],
           "bbox": row.get("bbox")}
    try:
        crop = _crop(row["bbox"], page_sizes[page])
        image, info = _render_crop(pdf_bytes, page, crop)
        size = (int(info["width_px"]), int(info["height_px"]))
        answer = look(image, question(row["kind"], item["target"],
                                      _colour(spec), size), "check")
    except Exception as exc:  # noqa: BLE001 - a failed check is reported
        out.update(verdict="not_checked",
                   reason=f"{type(exc).__name__}: {str(exc)[:160]}")
        return out
    got = _parse(answer)
    if got is None:
        out.update(verdict="unsure", seen=str(answer)[:160])
        return out
    on, sure = _bool(got.get("on_target")), _bool(got.get("sure"))
    out["seen"] = str(got.get("seen") or "")[:160]
    if on is True and sure is not False:
        out["verdict"] = "confirmed"
    elif on is False and sure is not False:
        out["verdict"] = "misplaced"
    else:
        out["verdict"] = "unsure"
    return out


def check_plan_marks(pdf_path: str, result: Dict[str, Any],
                     specs: Sequence[Any], look) -> Optional[Dict[str, Any]]:
    """Look at each written plan markup that names a target, on the copy
    at ``pdf_path``. ``None`` when the call wrote no checkable plan
    markup; otherwise the block the result carries as ``plan_check``."""
    items = plan_marks_to_check(result, specs)
    if not items:
        return None
    with_target = [i for i in items if i["target"]]
    block: Dict[str, Any] = {"checked": 0, "confirmed": 0}
    notes = []
    if len(with_target) < len(items):
        block["without_target"] = len(items) - len(with_target)
        notes.append(NO_TARGET_NOTE)
    if not with_target:
        block["note"] = " ".join(notes)
        return block
    if look is None:
        block["note"] = " ".join([NO_LOOK_NOTE] + notes)
        return block
    if len(with_target) > PLAN_MAX_CHECKS:
        block["over_the_limit"] = len(with_target) - PLAN_MAX_CHECKS
        notes.append(f"only the first {PLAN_MAX_CHECKS} were looked at: "
                     f"check the rest on check_images")
        with_target = with_target[:PLAN_MAX_CHECKS]
    import pymupdf
    with open(pdf_path, "rb") as fh:
        pdf_bytes = fh.read()
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        page_sizes = {p: (doc[p].rect.width, doc[p].rect.height)
                      for p in {int(i["row"].get("page") or 0)
                                for i in with_target}
                      if 0 <= p < doc.page_count}
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        checks = list(pool.map(
            lambda i: _check_one(pdf_bytes, i, page_sizes, look),
            with_target))
    block["checked"] = sum(c["verdict"] != "not_checked" for c in checks)
    block["confirmed"] = sum(c["verdict"] == "confirmed" for c in checks)
    for verdict in ("misplaced", "unsure", "not_checked"):
        rows = [c for c in checks if c["verdict"] == verdict]
        if rows:
            block[verdict] = rows
    if block.get("misplaced"):
        notes.insert(0, MISPLACED_NOTE)
    if notes:
        block["note"] = " ".join(notes)
    return block


__all__ = ["CHECK_PLAN_KINDS", "PLAN_MAX_CHECKS", "question",
           "plan_marks_to_check", "check_plan_marks"]
