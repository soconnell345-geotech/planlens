"""An email through the review layer (app BACKLOG PL-52): read as text, its
attachments saved beside it and opened as documents of their own. Every
message is made up."""

import json

import pytest

pytest.importorskip("pymupdf")

from planlens import review  # noqa: E402
from planlens.document.tests.test_pl52_email import made_up_eml  # noqa: E402


@pytest.fixture
def host(tmp_path):
    review.configure(review.ReviewHost(working_folder=lambda: str(tmp_path)))
    return tmp_path


def test_an_email_opens_as_text_with_its_attachments_saved(host):
    att = {"note.eml": made_up_eml()}
    opened = json.loads(review.call("open_document", {"source": "note.eml"},
                                    attachments=att))
    assert "error" not in opened, opened
    text = json.dumps(opened)
    assert "Subject: Zorvex Ridge: revised wall plan" in text
    assert "moved 2 m north" in text
    rows = opened["attachments"]
    assert [r["name"] for r in rows] == ["wall plan.pdf", "Earlier note.eml"]
    saved = host / "note - wall plan.pdf"
    assert saved.read_bytes().startswith(b"%PDF")
    assert (host / "note - Earlier note.eml").is_file()
    # the attachment is a document of its own, with pages
    pdf = json.loads(review.call("open_document",
                                 {"source": rows[0]["source"]},
                                 attachments=att))
    assert "error" not in pdf, pdf
    assert pdf.get("n_pages") == 1 or '"n_pages": 1' in json.dumps(pdf)
    # and the attached message opens as an email in turn
    inner = json.loads(review.call("open_document",
                                   {"source": rows[1]["source"]},
                                   attachments=att))
    assert "blorite fill" in json.dumps(inner)


def test_an_email_is_searched_and_has_no_pages(host):
    att = {"note.eml": made_up_eml(attach=False, forward=False)}
    review.call("open_document", {"source": "note.eml"}, attachments=att)
    hits = json.loads(review.call("search_document", {
        "handle": "note.eml", "pattern": "W-3"}, attachments=att))
    assert hits["n_hits"] == 1, hits
    paged = json.loads(review.call("render_page_thumbnails", {
        "handle": "note.eml", "pages": "1"}, attachments=att))
    assert "email" in paged["error"] and "no pages" in paged["error"]


def test_opening_it_again_keeps_the_saved_attachment(host):
    att = {"note.eml": made_up_eml(forward=False)}
    review.call("open_document", {"source": "note.eml"}, attachments=att)
    review.call("open_document", {"source": "note.eml"}, attachments=att)
    assert sorted(p.name for p in host.iterdir()
                  if p.name.startswith("note")) == ["note - wall plan.pdf"]


def test_a_file_named_eml_that_is_not_an_email_says_so(host):
    out = json.loads(review.call("open_document", {"source": "x.eml"},
                                 attachments={"x.eml": b"Just words."}))
    assert "not an email" in out["error"]
