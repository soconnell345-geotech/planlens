"""Email files read as text (app BACKLOG PL-52); every message is made up."""

import datetime as dt
import email
import email.message
import email.policy
import sys

import pytest

pymupdf = pytest.importorskip("pymupdf")

from planlens.document.email_file import (EmailReadError,  # noqa: E402
                                          html_to_text, read_email,
                                          safe_file_name)
from planlens.testing.msg_fixtures import build_msg  # noqa: E402


def _pdf(text):
    d = pymupdf.open()
    d.new_page().insert_text((72, 72), text)
    data = d.tobytes()
    d.close()
    return data


def made_up_eml(html_only=False, attach=True, forward=True):
    m = email.message.EmailMessage()
    m["From"] = "Ora Quillfen <ora@example.com>"
    m["To"] = "Desk Zorvex <desk@example.org>"
    m["Cc"] = "Blorite Team <team@example.org>"
    m["Date"] = "Mon, 07 Dec 2026 09:30:00 -0500"
    m["Subject"] = "Zorvex Ridge: revised wall plan"
    if html_only:
        m.set_content(
            "<html><head><style>p {color: red}</style></head><body>"
            "<p>Please see the <b>revised</b> plan.</p><table><tr>"
            "<td>Wall</td><td>W-3</td></tr></table><script>x()</script>"
            "</body></html>", subtype="html")
    else:
        m.set_content("Please see the revised plan.\n"
                      "The wall W-3 moved 2 m north.\n")
    if attach:
        m.add_attachment(_pdf("Zorvex wall plan W-3"), maintype="application",
                         subtype="pdf", filename="wall plan.pdf")
    if forward:
        inner = email.message.EmailMessage()
        inner["From"] = "Pell Arbor <pell@example.com>"
        inner["Subject"] = "Earlier note"
        inner.set_content("The earlier note about blorite fill.")
        m.add_attachment(inner)
    return m.as_bytes()


def test_an_eml_reads_its_fields_body_and_attachments():
    mail = read_email(made_up_eml(), "note.eml")
    assert mail.subject == "Zorvex Ridge: revised wall plan"
    assert mail.sender == "Ora Quillfen <ora@example.com>"
    assert mail.to == "Desk Zorvex <desk@example.org>"
    assert mail.cc == "Blorite Team <team@example.org>"
    assert mail.date == "Mon, 07 Dec 2026 09:30:00 -0500"
    assert mail.body_from == "text"
    assert mail.body == ("Please see the revised plan.\n"
                         "The wall W-3 moved 2 m north.")
    assert [a.name for a in mail.attachments] == ["wall plan.pdf",
                                                  "Earlier note.eml"]
    pdf, inner = mail.attachments
    assert pdf.content_type == "application/pdf"
    assert pdf.data.startswith(b"%PDF")
    assert read_email(inner.data, inner.name).body == (
        "The earlier note about blorite fill.")


def test_an_html_only_body_is_read_as_text():
    mail = read_email(made_up_eml(html_only=True, attach=False,
                                  forward=False), "note.eml")
    assert mail.body_from == "html"
    assert mail.body.splitlines() == ["Please see the revised plan.",
                                      "", "Wall | W-3"]
    assert "x()" not in mail.body and "color" not in mail.body
    assert mail.attachments == []


def test_a_file_that_is_not_an_email_is_refused():
    with pytest.raises(EmailReadError) as got:
        read_email(b"Just some words about blorite.", "note.eml")
    assert "not an email" in str(got.value)
    with pytest.raises(EmailReadError):
        read_email(b"Just some words.", "note.msg")


def test_attachment_names_are_safe_file_names():
    assert safe_file_name("..\\..\\secret/plan:v2?.pdf") == "plan_v2_.pdf"
    assert safe_file_name("") == "attachment"
    assert len(safe_file_name("x" * 300 + ".pdf")) == 120
    assert html_to_text("a<br>b") == "a\nb"


def test_an_outlook_msg_is_read():
    pytest.importorskip("olefile")
    plan = _pdf("Zorvex wall plan W-3") * 3     # above the mini stream's 4 KB
    data = build_msg(
        subject="Zorvex Ridge: revised wall plan",
        body="Please see the revised plan.\r\nThe wall W-3 moved 2 m north.",
        sender_name="Ora Quillfen", sender_email="ora@example.com",
        to="Desk Zorvex", cc="Blorite Team",
        sent=dt.datetime(2026, 12, 7, 14, 30, tzinfo=dt.timezone.utc),
        attachments=[("wall plan.pdf", "application/pdf", plan),
                     ("notes.txt", "text/plain", b"short")],
        attached_messages=["Earlier note"])
    mail = read_email(data, "note.msg")
    assert mail.subject == "Zorvex Ridge: revised wall plan"
    assert mail.sender == "Ora Quillfen <ora@example.com>"
    assert (mail.to, mail.cc) == ("Desk Zorvex", "Blorite Team")
    assert mail.date == "2026-12-07 14:30 UTC"
    assert mail.body == ("Please see the revised plan.\n"
                         "The wall W-3 moved 2 m north.")
    assert [(a.name, a.content_type) for a in mail.attachments] == [
        ("wall plan.pdf", "application/pdf"), ("notes.txt", "text/plain")]
    assert mail.attachments[0].data == plan
    assert mail.attachments[1].data == b"short"
    assert any("Earlier note" in n and "not taken out" in n
               for n in mail.notes)


def test_an_outlook_msg_with_only_an_html_or_rtf_body():
    pytest.importorskip("olefile")
    mail = read_email(build_msg(subject="S", html="<p>One</p><p>Two</p>"),
                      "a.msg")
    assert (mail.body_from, mail.body) == ("html", "One\n\nTwo")
    mail = read_email(build_msg(subject="S", rtf_only=True), "b.msg")
    assert mail.body_from == "rtf" and mail.body == ""
    assert any("RTF" in n for n in mail.notes)


def test_without_olefile_a_msg_says_what_to_do(monkeypatch):
    monkeypatch.setitem(sys.modules, "olefile", None)
    with pytest.raises(EmailReadError) as got:
        read_email(build_msg(subject="S", body="B"), "note.msg")
    assert "olefile" in str(got.value) and "PDF" in got.value.hint


def test_a_direction_mark_cannot_disguise_a_name():
    assert safe_file_name("report" + chr(0x202E) + "fdp.exe") == "report_fdp.exe"


def test_a_damaged_msg_says_so(monkeypatch):
    pytest.importorskip("olefile")
    from planlens.document import email_file

    def broken(store):
        raise OSError("this file is not a stream")
    monkeypatch.setattr(email_file, "read_msg_store", broken)
    data = build_msg(subject="Zorvex", body="W-3", sender_name="Ora",
                     sender_email="ora@example.com", to="desk@example.org")
    with pytest.raises(EmailReadError, match="damaged"):
        read_email(data, "x.msg")
