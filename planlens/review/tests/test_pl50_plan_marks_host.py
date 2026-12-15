"""PL-50 through the host layer: plan markups and a survey frame passed by
``planlens.review``'s ``annotate_document``, written onto the final copy,
signed by the host, not sent to the look's placement check (it checks the
review kinds), with the check picture drawn from the final copy.

Made-up plan: three crosses at made-up coordinates at 1:1000.
"""

import json
import os

import pytest

pymupdf = pytest.importorskip("pymupdf")

from planlens import review  # noqa: E402

S = 72.0 / 0.0254 / 1000.0
CONTROL = [(20.0, 20.0), (100.0, 80.0), (60.0, 110.0)]


def _place(e, n):
    return (100.0 + e * S, 560.0 - n * S)


def _plan() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=792, height=612)
    for e, n in CONTROL:
        x, y = _place(e, n)
        page.draw_line((x - 4, y), (x + 4, y))
        page.draw_line((x, y - 4), (x, y + 4))
    data = doc.tobytes()
    doc.close()
    return data


class CountingLook:
    def __init__(self):
        self.calls = 0

    def __call__(self, image, question, kind):
        self.calls += 1
        return json.dumps({"inside": "", "same_thing": False,
                           "encloses": False, "sure": False})


def test_plan_marks_and_a_frame_go_through_the_host(tmp_path):
    look = CountingLook()
    review.configure(review.ReviewHost(
        look=look, working_folder=lambda: str(tmp_path),
        signer="Test Reviewer (AI draft)",
        toolkit_options={"plan_marks": True}))
    att = {"plan.pdf": _plan()}
    opened = json.loads(review.call("open_document", {"source": "plan.pdf"},
                                    attachments=att))
    control = []
    for e, n in CONTROL:
        x, y = _place(e, n)
        control.append({"page": 0, "anchor": {"bbox": [x - 2, y - 2,
                                                         x + 2, y + 2]},
                        "x": 1000.0 + e, "y": 2000.0 + n})
    marked = json.loads(review.call("annotate_document", {
        "handle": opened["handle"], "output_path": "plan_marked.pdf",
        "frames": [{"id": "site", "units": "m", "control": control}],
        "markups": [
            {"kind": "symbol", "page": 0, "glyph": "circle-cross",
             "comment": "existing boring", "label": "B-1",
             "legend": "Existing boring", "frame": "site",
             "x": 1050.0, "y": 2050.0},
            {"kind": "legend", "page": 0, "comment": ""}]},
        attachments=att))
    assert "error" not in marked, marked
    assert marked["n_written"] == 2
    assert marked["author"] == "Test Reviewer (AI draft)"
    assert marked["frames"][0]["status"] == "fitted"
    final = tmp_path / "plan_marked.pdf"
    assert final.is_file()
    (img,) = marked["check_images"]
    assert os.path.isfile(img["path"])
    # in the host's scratch folder, not among the user's files
    assert os.path.dirname(img["path"]) == str(tmp_path / ".scratch")
    assert "plan_marked" in os.path.basename(img["path"])
    assert sorted(p.name for p in tmp_path.iterdir() if p.is_file()) == [
        "plan_marked.pdf"]
    assert look.calls == 0
    symbol = next(r for r in marked["written"] if r["kind"] == "symbol")
    x0, y0, x1, y1 = symbol["bbox"]
    ex, ey = _place(50.0, 50.0)
    assert abs((x0 + x1) / 2 - ex) < 1.0 and abs((y0 + y1) / 2 - ey) < 1.0


def test_plan_marks_on_an_image_are_refused(tmp_path):
    pytest.importorskip("PIL")
    from io import BytesIO
    from PIL import Image
    buf = BytesIO()
    Image.new("RGB", (400, 300), "white").save(buf, format="PNG")
    review.configure(review.ReviewHost(
        look=CountingLook(), working_folder=lambda: str(tmp_path),
        signer="Test Reviewer (AI draft)",
        toolkit_options={"plan_marks": True}))
    att = {"photo.png": buf.getvalue()}
    opened = json.loads(review.call("open_document", {"source": "photo.png"},
                                    attachments=att))
    if "error" in opened:
        pytest.skip("this planlens build does not open images")
    marked = json.loads(review.call("annotate_document", {
        "handle": opened["handle"], "output_path": "photo_marked.pdf",
        "markups": [{"kind": "symbol", "page": 0, "comment": "x",
                     "point": [10, 10]}]}, attachments=att))
    assert "error" in marked and "image" in marked["error"]


def test_only_a_host_that_asks_is_shown_the_plan_markups(tmp_path):
    from planlens.review import tools as rtools
    review.configure(review.ReviewHost(working_folder=lambda: str(tmp_path)))
    (spec,) = [s for s in rtools.specs() if s["name"] == "annotate_document"]
    assert "frames" not in spec["input_schema"]["properties"]
    refused = json.loads(review.call("annotate_document", {
        "handle": "h", "markups": [], "frames": []}))
    assert "takes no argument" in refused["error"]
    review.configure(review.ReviewHost(
        working_folder=lambda: str(tmp_path),
        toolkit_options={"plan_marks": True}))
    (spec,) = [s for s in rtools.specs() if s["name"] == "annotate_document"]
    assert {"frames", "preview"} <= set(spec["input_schema"]["properties"])


def test_a_preview_leaves_no_file_among_the_users(tmp_path):
    review.configure(review.ReviewHost(
        look=CountingLook(), working_folder=lambda: str(tmp_path),
        toolkit_options={"plan_marks": True}))
    att = {"plan.pdf": _plan()}
    opened = json.loads(review.call("open_document", {"source": "plan.pdf"},
                                    attachments=att))
    x, y = _place(*CONTROL[0])
    got = json.loads(review.call("annotate_document", {
        "handle": opened["handle"], "output_path": "plan_marked.pdf",
        "preview": True,
        "markups": [{"kind": "symbol", "page": 0, "glyph": "circle-cross",
                     "comment": "made-up boring", "label": "B-9",
                     "bbox": [x - 3, y - 3, x + 3, y + 3]}]},
        attachments=att))
    assert got.get("preview") is True, got
    assert got["check_images"]
    for img in got["check_images"]:
        assert os.path.dirname(img["path"]) == str(tmp_path / ".scratch")
    assert [p.name for p in tmp_path.iterdir() if p.is_file()] == []
