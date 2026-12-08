"""Pure in-memory PO catalog store, TM backfill, and merge operations (`i18n.catalog.store`)."""

from __future__ import annotations

from typing import Iterable

from i18n.codec.po import (
    PoSyntaxError,
    format_po_entry,
    parse_po_blocks,
    parse_po_entries,
    po_quote,
    serialize_po_blocks,
)
from i18n.codec.tokens import color_counter, placeholder_counter
from i18n.contracts import CatalogReport, PoBlock, PoEntry, err, ok


class PoCatalog:
    """Pure in-memory PO catalog indexed by msgid."""

    def __init__(self, entries: list[PoEntry], source_name: str = "<memory>") -> None:
        self.source_name = source_name
        self.entries_list = list(entries)
        self.entries: dict[str, str] = {entry.msgid: entry.msgstr for entry in entries}

    @classmethod
    def from_text(
        cls,
        text: str,
        *,
        source_name: str = "<memory>",
        reject_duplicates: bool = False,
    ) -> "PoCatalog":
        entries = parse_po_entries(text, source_name=source_name, reject_duplicates=reject_duplicates)
        return cls(entries, source_name=source_name)

    def status(self, msgid: str) -> str:
        msgstr = self.entries.get(msgid)
        if msgstr is None:
            return "missing"
        if msgstr == "":
            return "empty"
        if msgstr == msgid:
            return "same"
        return "translated"

    def progress(self, domain: str, path_label: str) -> CatalogReport:
        total = len(self.entries_list)
        empty = sum(1 for entry in self.entries_list if entry.msgstr == "")
        same = sum(1 for entry in self.entries_list if entry.msgstr and entry.msgstr == entry.msgid)
        changed = sum(1 for entry in self.entries_list if entry.msgstr and entry.msgstr != entry.msgid)
        return CatalogReport(
            path=path_label,
            domain=domain,
            total=total,
            empty=empty,
            same=same,
            changed=changed,
        )


def _rewrite_block_msgstr(block: PoBlock, new_msgstr: str) -> list[str]:
    out: list[str] = []
    skip_msgstr_cont = False
    replaced = False
    for line in block.raw_lines:
        stripped = line.strip()
        if stripped.startswith("msgstr "):
            out.append(f"msgstr {po_quote(new_msgstr)}")
            skip_msgstr_cont = True
            replaced = True
            continue
        if skip_msgstr_cont:
            if stripped.startswith('"'):
                continue
            skip_msgstr_cont = False
        out.append(line)
    if not replaced:
        out.append(f"msgstr {po_quote(new_msgstr)}")
    return out


def backfill_tm(payload: dict) -> dict:
    """Carry over matching translated entries from TM PO texts into target PO text."""
    try:
        target_text: str = payload["target_po_text"]
        tm_texts: list[str] = payload["tm_po_texts"]
        overwrite_same: bool = bool(payload.get("overwrite_same", False))
        source_name: str = payload.get("source_name", "<target>")

        tm_map: dict[str, str] = {}
        for idx, tm_text in enumerate(tm_texts):
            for entry in parse_po_entries(tm_text, source_name=f"<tm:{idx}>"):
                if entry.msgstr and entry.msgstr != entry.msgid and entry.msgid not in tm_map:
                    tm_map[entry.msgid] = entry.msgstr

        blocks = parse_po_blocks(target_text, source_name=source_name)
        new_lines: list[str] = []
        carried_over = 0
        untouched = 0
        still_empty = 0

        for block in blocks:
            if block.msgid is None or block.msgid == "":
                new_lines.extend(block.raw_lines)
                new_lines.append("")
                continue
            cur = block.msgstr or ""
            tm_val = tm_map.get(block.msgid)
            can_fill = cur == "" or (overwrite_same and cur == block.msgid)
            if can_fill and tm_val:
                new_lines.extend(_rewrite_block_msgstr(block, tm_val))
                carried_over += 1
            else:
                new_lines.extend(block.raw_lines)
                if cur == "":
                    still_empty += 1
                else:
                    untouched += 1
            new_lines.append("")

        return ok(
            {
                "po_text": "\n".join(new_lines).rstrip() + "\n",
                "carried_over": carried_over,
                "untouched": untouched,
                "still_empty": still_empty,
            }
        )
    except (KeyError, PoSyntaxError) as exc:
        return err("PO_SYNTAX_ERROR", str(exc))


def append_missing_entries(
    existing_po_text: str,
    candidate_msgids: Iterable[str],
    *,
    source_comment: str,
    source_name: str = "<existing>",
    refs_by_msgid: dict[str, list[tuple[str, int, str]]] | None = None,
) -> tuple[str, int]:
    existing = {entry.msgid for entry in parse_po_entries(existing_po_text, source_name=source_name)}
    missing = sorted(set(candidate_msgids) - existing, key=str.lower)
    if not missing:
        return existing_po_text, 0
    lines = [existing_po_text.rstrip(), ""] if existing_po_text.strip() else []
    for msgid in missing:
        refs = (refs_by_msgid or {}).get(msgid)
        if refs:
            comments = [f"#: {rel}:{line_no} {reason}" for rel, line_no, reason in refs]
        else:
            comments = [f"#. Source: {source_comment}"]
        lines.extend(format_po_entry(msgid, "", comments))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n", len(missing)


def validate_translation_tokens(msgid: str, msgstr: str) -> str | None:
    expected_ph = placeholder_counter(msgid)
    actual_ph = placeholder_counter(msgstr)
    if actual_ph != expected_ph:
        return (
            f"placeholder tokens differ for {msgid!r}: "
            f"expected {dict(expected_ph)!r}, got {dict(actual_ph)!r}"
        )
    expected_col = color_counter(msgid)
    actual_col = color_counter(msgstr)
    if actual_col != expected_col:
        return (
            f"color escapes differ for {msgid!r}: "
            f"expected {dict(expected_col)!r}, got {dict(actual_col)!r}"
        )
    return None


def merge_batch(payload: dict) -> dict:
    """Merge translated batch PO texts into canonical PO text."""
    try:
        canonical_text: str = payload["canonical_po_text"]
        batch_texts: list[str] = payload["batch_po_texts"]
        update_empty_or_same: bool = bool(payload.get("update_empty_or_same", False))
        disallow_additions: bool = bool(payload.get("disallow_additions", False))

        batch_entries: list[PoEntry] = []
        for idx, btext in enumerate(batch_texts):
            batch_entries.extend(parse_po_entries(btext, source_name=f"<batch:{idx}>"))

        translated: dict[str, PoEntry] = {}
        for entry in batch_entries:
            if not entry.msgstr:
                continue
            token_err = validate_translation_tokens(entry.msgid, entry.msgstr)
            if token_err:
                return err("PLACEHOLDER_MISMATCH", token_err, msgid=entry.msgid)
            translated[entry.msgid] = entry

        blocks = parse_po_blocks(canonical_text, source_name="<canonical>")
        canonical_msgids = {block.msgid for block in blocks if block.msgid}

        updates = 0
        out_lines: list[str] = []
        for block in blocks:
            if block.msgid and block.msgid in translated:
                cur = block.msgstr or ""
                can_update = (cur == "") or (update_empty_or_same and cur == block.msgid)
                new_val = translated[block.msgid].msgstr
                if can_update and new_val != cur:
                    out_lines.extend(_rewrite_block_msgstr(block, new_val))
                    updates += 1
                else:
                    out_lines.extend(block.raw_lines)
            else:
                out_lines.extend(block.raw_lines)
            out_lines.append("")

        additions = [entry for msgid, entry in translated.items() if msgid not in canonical_msgids]
        if additions and disallow_additions:
            return err(
                "ADDITIONS_DISALLOWED",
                f"refusing to append {len(additions)} unknown msgids; pass disallow_additions=False to append",
                count=len(additions),
            )
        for entry in additions:
            out_lines.extend(entry.comments)
            out_lines.append(f"msgid {po_quote(entry.msgid)}")
            out_lines.append(f"msgstr {po_quote(entry.msgstr)}")
            out_lines.append("")

        return ok(
            {
                "po_text": "\n".join(out_lines).rstrip() + "\n",
                "additions": len(additions),
                "updates": updates,
            }
        )
    except (KeyError, PoSyntaxError) as exc:
        return err("PO_SYNTAX_ERROR", str(exc))
