"""A made-up Outlook ``.msg`` file, for tests (app BACKLOG PL-52).

An Outlook message is a Microsoft compound file (CFB, version 3): a FAT of
512-byte sectors, a directory of storages and streams, and a mini stream of
64-byte sectors for every stream under 4096 bytes. :func:`build_cfb` writes
one from ``{path: bytes}``; :func:`build_msg` lays out a message's MAPI
properties in it the way Outlook does (``__substg1.0_<id><type>`` streams,
one ``__attach_version1.0_#NNNNNNNN`` storage per attachment). planlens
reads the container with ``olefile``, an independent implementation, so a
file written here that reads back checks both.
"""

from __future__ import annotations

import datetime as _dt
import struct
from typing import Dict, Iterable, Optional, Sequence, Tuple

SECTOR, MINI, CUTOFF = 512, 64, 4096
FREE, END, FATSECT, NOSTREAM = 0xFFFFFFFF, 0xFFFFFFFE, 0xFFFFFFFD, 0xFFFFFFFF
MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


class _Node:
    def __init__(self, name: str, kind: int, data: bytes = b""):
        self.name, self.kind, self.data = name, kind, data
        self.kids: Dict[str, "_Node"] = {}
        self.left = self.right = self.child = NOSTREAM
        self.start, self.size, self.id = END, 0, 0


def _sectors(nbytes: int) -> int:
    return -(-nbytes // SECTOR)


def build_cfb(streams: Dict[Tuple[str, ...], bytes]) -> bytes:
    """A compound file holding ``streams`` (``{path: bytes}``; the storages
    on each path are made as needed)."""
    root = _Node("Root Entry", 5)
    for path, data in streams.items():
        node = root
        for part in path[:-1]:
            node = node.kids.setdefault(part, _Node(part, 1))
        node.kids[path[-1]] = _Node(path[-1], 2, bytes(data))
    entries = []

    def number(node):
        node.id = len(entries)
        entries.append(node)
        for kid in node.kids.values():
            number(kid)
    number(root)

    def tree(nodes):                  # a balanced search tree of siblings
        if not nodes:
            return NOSTREAM
        mid = len(nodes) // 2
        nodes[mid].left = tree(nodes[:mid])
        nodes[mid].right = tree(nodes[mid + 1:])
        return nodes[mid].id
    for node in entries:
        if node.kids:
            node.child = tree(sorted(node.kids.values(),
                                     key=lambda n: (len(n.name),
                                                    n.name.upper())))
    mini, minifat, big = bytearray(), [], []
    for node in entries:
        if node.kind != 2:
            continue
        node.size = len(node.data)
        if node.size == 0:
            continue
        if node.size < CUTOFF:
            count = -(-node.size // MINI)
            node.start = len(mini) // MINI
            minifat += [node.start + i + 1 for i in range(count - 1)] + [END]
            mini += node.data + b"\0" * (count * MINI - node.size)
        else:
            big.append(node)
    n_dir = _sectors(len(entries) * 128)
    n_minifat = _sectors(len(minifat) * 4)
    n_mini = _sectors(len(mini))
    n_big = sum(_sectors(n.size) for n in big)
    n_fat = 1
    while -(-(n_fat + n_dir + n_minifat + n_mini + n_big) // 128) > n_fat:
        n_fat += 1
    assert n_fat <= 109, "too large for a header-only DIFAT"
    fat = [FREE] * (n_fat * 128)
    sec = 0
    for _ in range(n_fat):
        fat[sec] = FATSECT
        sec += 1

    def chain(count):
        nonlocal sec
        if not count:
            return END
        start = sec
        for i in range(count):
            fat[sec] = sec + 1 if i < count - 1 else END
            sec += 1
        return start
    dir_start = chain(n_dir)
    minifat_start = chain(n_minifat)
    mini_start = chain(n_mini)
    for node in big:
        node.start = chain(_sectors(node.size))
    root.start, root.size = (mini_start if mini else END), len(mini)

    def dirent(n):
        name = n.name.encode("utf-16-le") + b"\0\0"
        return (name.ljust(64, b"\0") + struct.pack("<HBB", len(name),
                                                    n.kind, 1)
                + struct.pack("<III", n.left, n.right, n.child)
                + b"\0" * 36 + struct.pack("<IQ", n.start, n.size))
    empty = (b"\0" * 68 + struct.pack("<III", NOSTREAM, NOSTREAM, NOSTREAM)
             + b"\0" * 48)
    directory = b"".join(dirent(n) for n in entries)
    directory += empty * ((n_dir * SECTOR - len(directory)) // 128)

    def padded(blob, n):
        return bytes(blob) + b"\0" * (n * SECTOR - len(blob))
    minifat_bytes = struct.pack(f"<{len(minifat)}I", *minifat)
    minifat_bytes += struct.pack("<I", FREE) * (
        (n_minifat * SECTOR - len(minifat_bytes)) // 4)
    header = (MAGIC + b"\0" * 16
              + struct.pack("<HHHHH", 0x3E, 3, 0xFFFE, 9, 6) + b"\0" * 6
              + struct.pack("<9I", 0, n_fat, dir_start, 0, CUTOFF,
                            minifat_start, n_minifat, END, 0)
              + struct.pack("<109I", *(list(range(n_fat))
                                       + [FREE] * (109 - n_fat))))
    assert len(header) == SECTOR
    return (header + struct.pack(f"<{len(fat)}I", *fat) + directory
            + minifat_bytes + padded(mini, n_mini)
            + b"".join(padded(n.data, _sectors(n.size)) for n in big))


def _u(text: str) -> bytes:
    return text.encode("utf-16-le")


def _filetime(when: _dt.datetime) -> int:
    epoch = _dt.datetime(1601, 1, 1, tzinfo=_dt.timezone.utc)
    return int((when - epoch).total_seconds() * 10_000_000)


def build_msg(subject: str = "", body: Optional[str] = None,
              sender_name: str = "", sender_email: str = "",
              to: str = "", cc: str = "",
              sent: Optional[_dt.datetime] = None,
              html: Optional[str] = None, rtf_only: bool = False,
              attachments: Iterable[Tuple[str, str, bytes]] = (),
              attached_messages: Sequence[str] = ()) -> bytes:
    """A made-up Outlook message: its fields, a body as text or only as
    HTML (or only as RTF), attached files ``(name, type, bytes)`` and
    Outlook messages attached inside it (by name)."""
    s: Dict[Tuple[str, ...], bytes] = {}

    def put(base, tag, value):
        if value is None or value == "":
            return
        if isinstance(value, str):
            s[base + (f"__substg1.0_{tag}001F",)] = _u(value)
        else:
            s[base + (f"__substg1.0_{tag}0102",)] = bytes(value)
    top: Tuple[str, ...] = ()
    put(top, "0037", subject)
    put(top, "1000", body)
    put(top, "0C1A", sender_name)
    put(top, "0C1F", sender_email)
    put(top, "0E04", to)
    put(top, "0E03", cc)
    if html is not None:
        put(top, "1013", html.encode("utf-8"))
    if rtf_only:
        put(top, "1009", b"LZFu made-up compressed RTF")
    props = b"\0" * 32
    if sent is not None:
        props += struct.pack("<IIQ", (0x0039 << 16) | 0x0040, 6,
                             _filetime(sent))
    s[("__properties_version1.0",)] = props
    n = 0
    for name, ctype, data in attachments:
        base = (f"__attach_version1.0_#{n:08X}",)
        put(base, "3707", name)
        put(base, "370E", ctype)
        put(base, "3701", data)
        s[base + ("__properties_version1.0",)] = b"\0" * 8
        n += 1
    for name in attached_messages:
        base = (f"__attach_version1.0_#{n:08X}",)
        put(base, "3707", name)
        s[base + ("__substg1.0_3701000D", "__substg1.0_0037001F")] = _u(
            "an attached message")
        n += 1
    return build_cfb(s)


__all__ = ["build_cfb", "build_msg"]
