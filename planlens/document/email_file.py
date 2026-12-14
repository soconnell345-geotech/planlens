"""An email file read as text, its attachments taken out (app BACKLOG PL-52).

A message reaches a review as a ``.eml`` file (the internet's own format:
what most mail programs save, and what a browser download of a message is)
or as Outlook's ``.msg`` (a Microsoft compound file). :func:`read_email`
reads either into an :class:`EmailMessage`: who sent it, to whom, when, the
subject, the body as plain text (an HTML-only body is turned into text),
and each attachment's name, type and bytes. The review layer reads it the
way it reads a Word file (lines, no pages) and saves the attachments where
the agent can open each as a document of its own
(:mod:`planlens.review.conversation`).

``.eml`` needs nothing beyond Python. ``.msg`` needs the ``olefile`` package
(``pip install planlens[email]``: pure Python, BSD licence); without it,
:func:`read_email` raises :class:`EmailReadError` saying so and what to do.

Not read: a body stored only as RTF (an old Outlook message; the result
says so), an Outlook message attached inside an Outlook message (named in
``notes``), and pictures shown inside an HTML body without a file name of
their own (a signature's logo).
"""

from __future__ import annotations

import datetime as _dt
import email
import email.policy
import mimetypes
import os
import re
import struct
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import List, Optional, Sequence, Tuple, Union

#: The file types read here.
EMAIL_EXTENSIONS = (".eml", ".msg")

#: The first bytes of a Microsoft compound file (an Outlook ``.msg``).
OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

#: Characters a file name may not hold on Windows, or anywhere.
#: Characters a file name may not hold, and the direction marks that can
#: make one read as another ("report\u202efdp.exe").
_BAD_NAME = re.compile('[<>:"/\\\\|?*\x00-\x1f\u200e\u200f\u202a-\u202e'
                       '\u2066-\u2069]')


class EmailReadError(ValueError):
    """An email file that cannot be read; ``hint`` says what to do."""

    def __init__(self, message: str, hint: str = ""):
        super().__init__(message)
        self.hint = hint


@dataclass
class EmailAttachment:
    """One attached file: its name (made safe for a file system), its MIME
    type and its bytes."""

    name: str
    content_type: str
    data: bytes = field(repr=False)

    @property
    def size(self) -> int:
        return len(self.data)


@dataclass
class EmailMessage:
    """A message as read: ``body_from`` is ``"text"``, ``"html"`` (an
    HTML-only body, turned into text), ``"rtf"`` (a body stored only as
    RTF, not read) or ``"none"``."""

    subject: str = ""
    sender: str = ""
    to: str = ""
    cc: str = ""
    date: str = ""
    body: str = ""
    body_from: str = "none"
    attachments: List[EmailAttachment] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)


def read_email(source: Union[str, bytes, bytearray],
               name: Optional[str] = None) -> EmailMessage:
    """Read an email file (a path, or its bytes with its ``name``)."""
    if isinstance(source, (bytes, bytearray)):
        data = bytes(source)
    else:
        with open(source, "rb") as fh:
            data = fh.read()
        name = name or os.path.basename(source)
    if data[:8] == OLE_MAGIC:
        return _read_msg(data)
    if str(name or "").lower().endswith(".msg"):
        raise EmailReadError(
            "this .msg file is not an Outlook message",
            hint="save the message again from Outlook, or as a PDF")
    return _read_eml(data)


# -- .eml ----------------------------------------------------------------------

def _one_line(value) -> str:
    try:
        return " ".join(str(value or "").split())
    except Exception:  # noqa: BLE001 - a header that will not decode
        return ""


def _part_text(part) -> str:
    try:
        content = part.get_content()
    except Exception:  # noqa: BLE001 - an unknown or wrong charset
        raw = part.get_payload(decode=True) or b""
        content = raw.decode("utf-8", "replace")
    return content if isinstance(content, str) else ""


def _read_eml(data: bytes) -> EmailMessage:
    msg = email.message_from_bytes(data, policy=email.policy.default)
    out = EmailMessage(subject=_one_line(msg.get("subject")),
                       sender=_one_line(msg.get("from")),
                       to=_one_line(msg.get("to")),
                       cc=_one_line(msg.get("cc")),
                       date=_one_line(msg.get("date")))
    if not (out.subject or out.sender or out.to or out.date):
        raise EmailReadError(
            "this is not an email: it has no From, To, Subject or Date line",
            hint="open it as the file it is, or ask the user for the message")
    try:
        part = msg.get_body(preferencelist=("plain", "html"))
    except Exception:  # noqa: BLE001 - a broken structure: no body
        part = None
    if part is not None:
        text = _part_text(part)
        if part.get_content_type() == "text/html":
            out.body, out.body_from = html_to_text(text), "html"
        else:
            out.body, out.body_from = text, "text"
    out.body = _tidy(out.body)
    for n, part in enumerate(msg.iter_attachments(), 1):
        ctype = part.get_content_type()
        filename = part.get_filename()
        if ctype == "message/rfc822":
            try:
                inner = part.get_content()
                blob = inner.as_bytes()
                subject = _one_line(inner.get("subject"))
            except Exception:  # noqa: BLE001 - kept as it came
                blob, subject = part.as_bytes(), ""
            filename = filename or f"{subject or 'attached message'}.eml"
        else:
            blob = part.get_payload(decode=True) or b""
            if not filename:
                if part.get_content_disposition() != "attachment":
                    continue        # a nameless inline part: a logo
                filename = (f"attachment {n}"
                            f"{mimetypes.guess_extension(ctype) or ''}")
        out.attachments.append(
            EmailAttachment(safe_file_name(filename), ctype, blob))
    return out


# -- .msg ----------------------------------------------------------------------

class _OleStore:
    """The streams of an Outlook file, by path (``olefile``)."""

    def __init__(self, ole):
        self.ole = ole

    def exists(self, path: Sequence[str]) -> bool:
        return bool(self.ole.exists("/".join(path)))

    def read(self, path: Sequence[str]) -> Optional[bytes]:
        if not self.exists(path):
            return None
        return self.ole.openstream(list(path)).read()

    def children(self, path: Sequence[str] = ()) -> List[str]:
        names = set()
        for entry in self.ole.listdir(streams=True, storages=True):
            if (len(entry) == len(path) + 1
                    and [e.lower() for e in entry[:len(path)]]
                    == [p.lower() for p in path]):
                names.add(entry[-1])
        return sorted(names)


def _read_msg(data: bytes) -> EmailMessage:
    try:
        import olefile
    except ImportError:
        raise EmailReadError(
            "an Outlook .msg file needs the olefile package, which is not "
            "installed here",
            hint="install planlens[email] (olefile, pure Python), or save the "
                 "message as a PDF (Print, Microsoft Print to PDF) and open "
                 "that") from None
    try:
        ole = olefile.OleFileIO(data)
    except Exception as exc:  # noqa: BLE001 - a damaged file
        raise EmailReadError(
            f"this .msg file could not be read ({type(exc).__name__})",
            hint="save the message again from Outlook, or as a PDF") from None
    try:
        return read_msg_store(_OleStore(ole))
    except EmailReadError:
        raise
    except Exception as exc:  # noqa: BLE001 - a damaged message inside
        raise EmailReadError(
            f"this .msg file is damaged and could not be read "
            f"({type(exc).__name__})",
            hint="save the message again from Outlook, or as a PDF") from None
    finally:
        ole.close()


def _prop(store, base: Tuple[str, ...], tag: str) -> Optional[str]:
    """A string property (Unicode, else 8-bit)."""
    raw = store.read(base + (f"__substg1.0_{tag}001F",))
    if raw is not None:
        return raw.decode("utf-16-le", "replace").rstrip("\x00")
    raw = store.read(base + (f"__substg1.0_{tag}001E",))
    if raw is not None:
        return raw.decode("cp1252", "replace").rstrip("\x00")
    return None


def _binary(store, base: Tuple[str, ...], tag: str) -> Optional[bytes]:
    return store.read(base + (f"__substg1.0_{tag}0102",))


def _filetime(store, ids: Sequence[int]) -> Optional[str]:
    """The first of the time properties ``ids`` the message's property
    stream holds, as ``YYYY-MM-DD HH:MM UTC``."""
    raw = store.read(("__properties_version1.0",)) or b""
    found = {}
    for off in range(32, len(raw) - 15, 16):    # after the message's header
        tag, _flags, value = struct.unpack_from("<IIQ", raw, off)
        if tag & 0xFFFF == 0x0040 and (tag >> 16) in ids and value:
            found[tag >> 16] = value
    for pid in ids:
        if pid in found:
            try:
                when = (_dt.datetime(1601, 1, 1, tzinfo=_dt.timezone.utc)
                        + _dt.timedelta(microseconds=found[pid] // 10))
            except OverflowError:
                return None
            return when.strftime("%Y-%m-%d %H:%M UTC")
    return None


def read_msg_store(store) -> EmailMessage:
    """An Outlook message from its compound file's streams (``store``:
    ``exists(path)``, ``read(path)``, ``children(path)``; paths are tuples
    of names)."""
    top: Tuple[str, ...] = ()
    name, address = _prop(store, top, "0C1A"), (
        _prop(store, top, "5D01") or _prop(store, top, "0C1F"))
    if address and address.startswith("/"):
        address = None                       # an Exchange address, not mail
    sender = (f"{name} <{address}>" if name and address
              else name or address or "")
    date = None
    headers = _prop(store, top, "007D")
    if headers:
        m = re.search(r"^Date:[ \t]*(.+)$", headers, re.M | re.I)
        date = m.group(1).strip() if m else None
    out = EmailMessage(subject=_one_line(_prop(store, top, "0037")),
                       sender=_one_line(sender),
                       to=_one_line(_prop(store, top, "0E04")),
                       cc=_one_line(_prop(store, top, "0E03")),
                       date=date or _filetime(store, (0x0039, 0x0E06)) or "")
    body = _prop(store, top, "1000")
    if body and body.strip():
        out.body, out.body_from = body, "text"
    else:
        html = _binary(store, top, "1013")
        text = None
        if html is not None:
            try:
                text = html.decode("utf-8")
            except UnicodeDecodeError:
                text = html.decode("cp1252", "replace")
        text = text or _prop(store, top, "1013")
        if text:
            out.body, out.body_from = html_to_text(text), "html"
        elif _binary(store, top, "1009") is not None:
            out.body_from = "rtf"
            out.notes.append("the body is stored only as RTF, which is not "
                             "read here: ask for the message as a PDF")
    out.body = _tidy(out.body)
    for n, child in enumerate(
            [c for c in store.children(top)
             if c.lower().startswith("__attach_version1.0_#")], 1):
        base = (child,)
        title = (_prop(store, base, "3707") or _prop(store, base, "3704")
                 or _prop(store, base, "3001") or f"attachment {n}")
        blob = _binary(store, base, "3701")
        if blob is None:
            if store.exists(base + ("__substg1.0_3701000D",)):
                out.notes.append(
                    f"'{title}' is an Outlook message attached inside this "
                    f"one and is not taken out: ask for it on its own, or "
                    f"as a PDF")
            else:
                out.notes.append(f"'{title}' holds no file (a link or an "
                                 f"embedded object) and is not taken out")
            continue
        ctype = (_prop(store, base, "370E") or mimetypes.guess_type(title)[0]
                 or "application/octet-stream")
        out.attachments.append(
            EmailAttachment(safe_file_name(title), ctype, blob))
    return out


# -- text ----------------------------------------------------------------------

class _HTMLText(HTMLParser):
    BLOCK = {"p", "div", "tr", "li", "table", "ul", "ol", "blockquote", "hr",
             "h1", "h2", "h3", "h4", "h5", "h6", "pre", "section",
             "article", "header", "footer", "dl", "dt", "dd"}
    SKIP = {"script", "style", "head", "title"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: List[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag == "br" or tag in self.BLOCK:
            self.out.append("\n")
        elif tag in ("td", "th"):
            self.out.append(" | ")

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def html_to_text(html: str) -> str:
    """An HTML body as plain text: one line per block, a table's cells
    joined by ``|``, scripts and styles dropped."""
    parser = _HTMLText()
    try:
        parser.feed(html or "")
        parser.close()
    except Exception:  # noqa: BLE001 - what was read so far stands
        pass
    lines = [re.sub(r"^\|\s*", "", " ".join(line.split()))
             for line in "".join(parser.out).splitlines()]
    return _tidy("\n".join(lines))


def _tidy(text: str) -> str:
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def safe_file_name(name: str) -> str:
    """An attachment's name as a file name: no folders, no characters a
    file system refuses, at most 120 characters."""
    base = str(name or "").replace("\\", "/").rsplit("/", 1)[-1]
    base = " ".join(_BAD_NAME.sub("_", base).split()).strip(". ")
    if len(base) > 120:
        stem, ext = os.path.splitext(base)
        base = stem[:120 - len(ext)] + ext
    return base or "attachment"


__all__ = ["EMAIL_EXTENSIONS", "EmailAttachment", "EmailMessage",
           "EmailReadError", "html_to_text", "read_email", "read_msg_store",
           "safe_file_name"]
