"""Canonical gettext PO codec (`i18n.codec.po`)."""

from __future__ import annotations

import ast
from typing import Iterable

from i18n.contracts import PoBlock, PoEntry


class PoSyntaxError(ValueError):
    """Raised when a PO catalog violates PO syntax or uniqueness invariants."""


def po_quote(text: str) -> str:
    escaped = (
        text.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )
    return f'"{escaped}"'


def po_unquote(text: str, *, source_name: str = "<memory>", line_no: int = 0) -> str:
    try:
        value = ast.literal_eval(text)
    except (SyntaxError, ValueError) as exc:
        raise PoSyntaxError(f"{source_name}:{line_no}: invalid PO string literal: {text}") from exc
    if not isinstance(value, str):
        raise PoSyntaxError(f"{source_name}:{line_no}: expected string literal, got {type(value).__name__}")
    return value


def parse_po_entries(
    text: str,
    *,
    source_name: str = "<memory>",
    reject_duplicates: bool = False,
    include_header: bool = False,
    require_msgstr: bool = False,
) -> list[PoEntry]:
    entries: list[PoEntry] = []
    seen_msgids: set[str] = set()
    comments: list[str] = []
    msgctxt: str | None = None
    msgid: str | None = None
    msgstr: str | None = None
    active: str | None = None
    entry_start = 0

    def flush() -> None:
        nonlocal comments, msgctxt, msgid, msgstr, active, entry_start
        if msgid is None:
            comments = []
            msgctxt = None
            active = None
            entry_start = 0
            return
        if require_msgstr and msgstr is None:
            raise PoSyntaxError(f"{source_name}:{entry_start}: msgid has no msgstr")
        if msgid != "" or include_header:
            if reject_duplicates and msgid in seen_msgids:
                raise PoSyntaxError(f"{source_name}:{entry_start}: duplicate msgid {msgid!r}")
            seen_msgids.add(msgid)
            entries.append(
                PoEntry(
                    msgid=msgid,
                    msgstr=msgstr or "",
                    comments=tuple(comments),
                    line_no=entry_start,
                    msgctxt=msgctxt or "",
                )
            )
        comments = []
        msgctxt = None
        msgid = None
        msgstr = None
        active = None
        entry_start = 0

    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            flush()
            continue
        if line.startswith("#"):
            if msgid is not None:
                flush()
            comments.append(raw_line)
            continue
        if line.startswith("msgctxt "):
            flush()
            entry_start = line_no
            msgctxt = po_unquote(line[8:].strip(), source_name=source_name, line_no=line_no)
            active = "msgctxt"
            continue
        if line.startswith("msgid "):
            if active != "msgctxt":
                flush()
                entry_start = line_no
            msgid = po_unquote(line[6:].strip(), source_name=source_name, line_no=line_no)
            active = "msgid"
            continue
        if line.startswith("msgstr "):
            if msgid is None:
                raise PoSyntaxError(f"{source_name}:{line_no}: msgstr before msgid")
            msgstr = po_unquote(line[7:].strip(), source_name=source_name, line_no=line_no)
            active = "msgstr"
            continue
        if line.startswith('"') and active == "msgctxt":
            msgctxt = (msgctxt or "") + po_unquote(line, source_name=source_name, line_no=line_no)
            continue
        if line.startswith('"') and active == "msgid":
            msgid = (msgid or "") + po_unquote(line, source_name=source_name, line_no=line_no)
            continue
        if line.startswith('"') and active == "msgstr":
            msgstr = (msgstr or "") + po_unquote(line, source_name=source_name, line_no=line_no)
            continue
        raise PoSyntaxError(f"{source_name}:{line_no}: unsupported PO line: {raw_line}")

    flush()
    return entries


def parse_po_blocks(text: str, *, source_name: str = "<memory>") -> list[PoBlock]:
    blocks: list[PoBlock] = []
    comments: list[str] = []
    raw_lines: list[str] = []
    msgid: str | None = None
    msgstr: str | None = None
    active: str | None = None

    def flush() -> None:
        nonlocal comments, raw_lines, msgid, msgstr, active
        if comments or raw_lines or msgid is not None:
            blocks.append(
                PoBlock(
                    header_comments=tuple(comments),
                    msgid=msgid,
                    msgstr=msgstr,
                    raw_lines=tuple(raw_lines),
                )
            )
        comments = []
        raw_lines = []
        msgid = None
        msgstr = None
        active = None

    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            flush()
            continue
        if line.startswith("#") and msgid is None:
            comments.append(raw_line)
            raw_lines.append(raw_line)
            continue
        raw_lines.append(raw_line)
        if line.startswith("msgid "):
            msgid = po_unquote(line[6:].strip(), source_name=source_name, line_no=line_no)
            active = "msgid"
            continue
        if line.startswith("msgstr ") and msgid is not None:
            msgstr = po_unquote(line[7:].strip(), source_name=source_name, line_no=line_no)
            active = "msgstr"
            continue
        if line.startswith('"') and msgid is not None:
            piece = po_unquote(line, source_name=source_name, line_no=line_no)
            if active == "msgid":
                msgid = (msgid or "") + piece
            elif active == "msgstr":
                msgstr = (msgstr or "") + piece
            continue

    flush()
    return blocks


def format_po_entry(msgid: str, msgstr: str, comments: Iterable[str] = ()) -> list[str]:
    lines = list(comments)
    lines.append(f"msgid {po_quote(msgid)}")
    lines.append(f"msgstr {po_quote(msgstr)}")
    return lines


def serialize_po_entries(entries: Iterable[PoEntry], header_lines: Iterable[str] = ()) -> str:
    out: list[str] = [line for line in header_lines]
    if out and out[-1] != "":
        out.append("")
    for entry in entries:
        out.extend(format_po_entry(entry.msgid, entry.msgstr, entry.comments))
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def serialize_po_blocks(blocks: Iterable[PoBlock]) -> str:
    out: list[str] = []
    for block in blocks:
        out.extend(block.raw_lines)
        out.append("")
    return "\n".join(out).rstrip() + "\n"
