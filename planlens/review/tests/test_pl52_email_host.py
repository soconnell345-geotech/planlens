"""An email through the review layer (app BACKLOG PL-52): read as text, its
attachments saved beside it and opened as documents of their own. Every
message is made up."""

import json
import os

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


def _eml(attachments):
    """A made-up email with ``attachments``: ``(name, maintype, subtype,
    bytes)`` each (a name of ``None`` is sent with none)."""
    import email.message
    import email.policy
    msg = email.message.EmailMessage(policy=email.policy.default)
    msg["From"] = "Ora Quillfen <ora@example.com>"
    msg["To"] = "desk@example.org"
    msg["Subject"] = "Zorvex files"
    msg.set_content("See the files.")
    for fname, main, sub, data in attachments:
        kw = {"filename": fname} if fname else {"disposition": "attachment"}
        msg.add_attachment(data, maintype=main, subtype=sub, **kw)
    return msg.as_bytes()


def test_only_documents_are_saved_and_the_rest_are_named(host):
    pdf = made_up_eml(forward=False)
    from planlens.document.email_file import read_email
    plan = read_email(pdf, "n.eml").attachments[0].data
    att = {"files.eml": _eml([
        ("tool.exe", "application", "octet-stream", b"MZ made up"),
        ("log.csv", "text", "csv", b"depth,n\n1,12\n"),
        (None, "application", "pdf", plan)])}
    out = json.loads(review.call("open_document", {"source": "files.eml"},
                                 attachments=att))
    rows = {r["name"]: r for r in out["attachments"]}
    assert "source" not in rows["tool.exe"]
    assert "not a document" in rows["tool.exe"]["not_saved"]
    assert "not saved, a .exe file" in out["text"]
    assert (host / "files - log.csv").is_file()
    assert not any(p.suffix == ".exe" for p in host.iterdir())
    named = [r for r in out["attachments"] if r["content_type"] ==
             "application/pdf"]
    assert named[0]["source"].endswith(".pdf")


def test_a_file_already_there_is_never_written_over(host):
    (host / "note - wall plan.pdf").write_bytes(b"the user's own file")
    att = {"note.eml": made_up_eml(forward=False)}
    first = json.loads(review.call("open_document", {"source": "note.eml"},
                                   attachments=att))
    assert (host / "note - wall plan.pdf").read_bytes() == \
        b"the user's own file"
    name = os.path.basename(first["attachments"][0]["source"])
    assert name == "note - wall plan (2).pdf"
    # read again (other bytes, so not the cached read): the same file
    att2 = {"note.eml": att["note.eml"] + b"\r\n"}
    again = json.loads(review.call("open_document", {"source": "note.eml"},
                                   attachments=att2))
    assert os.path.basename(again["attachments"][0]["source"]) == name
    assert sorted(p.name for p in host.iterdir() if p.suffix == ".pdf") == [
        "note - wall plan (2).pdf", "note - wall plan.pdf"]


def test_at_most_fifty_attachments_are_saved(host):
    from planlens.review.conversation import MAX_SAVED_ATTACHMENTS
    att = {"many.eml": _eml([(f"n{i}.txt", "text", "plain", b"x%d" % i)
                             for i in range(MAX_SAVED_ATTACHMENTS + 3)])}
    out = json.loads(review.call("open_document", {"source": "many.eml"},
                                 attachments=att))
    rows = out["attachments"]
    assert sum(1 for r in rows if "source" in r) == MAX_SAVED_ATTACHMENTS
    assert "only the first" in rows[-1]["not_saved"]
    assert sum(1 for p in host.iterdir() if p.suffix == ".txt") == \
        MAX_SAVED_ATTACHMENTS
