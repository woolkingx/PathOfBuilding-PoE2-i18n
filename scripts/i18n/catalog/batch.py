"""Pure PO batch export, protected batch validation, and placeholder utilities (`i18n.catalog.batch`)."""

from __future__ import annotations

import re

from i18n.codec.po import PoSyntaxError, parse_po_blocks, parse_po_entries, po_quote
from i18n.codec.tokens import color_counter, placeholder_counter
from i18n.contracts import PoEntry, err, ok

INTERNAL_TOKEN_RE = re.compile(r"^[A-Za-z0-9_]+$")
FORMAT_ONLY_RE = re.compile(r"^[%+\-\.0-9dfs: ]+$")
INTERNAL_KEY_RE = re.compile(r"^[A-Za-z]+:[A-Za-z0-9_]+$")
INTERNAL_DOTTED_KEY_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+$")
SYNTHETIC_FRAGMENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*-$")
BRACED_TOKEN_RE = re.compile(r"\{[^{}]+\}")
PRINTF_TOKEN_RE = re.compile(r"%[sdif]|%\.[0-9]+f|%[0-9]+\$[sdif]")
COLOR_TOKEN_RE = re.compile(r"\^(?:x[0-9A-Fa-f]{6}|.)")
FORMULA_REMAINDER_RE = re.compile(r"^[%+*/xX().,:; <>=\-\s]*$")
UI_SINGLE_WORDS = {"Search", "Level", "Label"}


def looks_formula_only(text: str) -> bool:
    remainder = BRACED_TOKEN_RE.sub("", text)
    remainder = PRINTF_TOKEN_RE.sub("", remainder)
    remainder = COLOR_TOKEN_RE.sub("", remainder)
    return not remainder.strip() or bool(FORMULA_REMAINDER_RE.match(remainder))


def looks_translatable_ui(text: str) -> bool:
    if text in UI_SINGLE_WORDS:
        return True
    if looks_formula_only(text):
        return False
    if FORMAT_ONLY_RE.match(text):
        return False
    if INTERNAL_KEY_RE.match(text):
        return False
    if INTERNAL_DOTTED_KEY_RE.match(text):
        return False
    if SYNTHETIC_FRAGMENT_RE.match(text):
        return False
    if INTERNAL_TOKEN_RE.match(text) and not text.endswith(":"):
        return False
    if " .. " in text or "[[" in text or "]]" in text:
        return False
    if text.startswith(("%^", "^x")):
        return False
    if re.match(r"^\^[A-Za-z]", text):
        return False
    if text in {"(%l)(%u)", "-label"}:
        return False
    return True


def _serialize_batch(
    entries: list[PoEntry],
    *,
    domain: str,
    language: str,
    batch_index: int,
    total_batches: int,
    mode: str,
) -> str:
    if mode == "diff_missing":
        header = [
            "# Translation batch for Path of Building UI.",
            "# Fill msgstr only. Do not change msgid, comments, ordering, placeholders, or color escapes.",
            "# Keep PoB placeholders such as {0}, {0:output:Stat}, %s, ^7, and ^xRRGGBB intact.",
            f"# Batch {batch_index} of {total_batches}.",
            'msgid ""',
            'msgstr ""',
            '"Project-Id-Version: Path of Building PoE2 UI translation batch\\n"',
            '"Content-Type: text/plain; charset=UTF-8\\n"',
            '"Content-Transfer-Encoding: 8bit\\n"',
            f'"Language: {language}\\n"',
            "",
        ]
    else:
        kind = "placeholder" if mode == "same_only" else "untranslated"
        header = [
            f"# {kind.title()} batch for Path of Building PoE2 ({domain}).",
            "# Translate msgstr in this file. Keep msgid, comments, order, placeholders, and ^x colors unchanged.",
            f"# Batch {batch_index} of {total_batches}.",
            'msgid ""',
            'msgstr ""',
            f'"Project-Id-Version: Path of Building PoE2 {domain} {kind} batch\\n"',
            '"Content-Type: text/plain; charset=UTF-8\\n"',
            '"Content-Transfer-Encoding: 8bit\\n"',
            f'"Language: {language}\\n"',
            "",
        ]
    lines = list(header)
    for entry in entries:
        lines.extend(entry.comments)
        lines.append(f"msgid {po_quote(entry.msgid)}")
        lines.append('msgstr ""')
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def export_batches(payload: dict) -> dict:
    """Split untranslated, placeholder-same, or candidate-diff entries into PO batch payloads."""
    try:
        domain: str = payload["domain"]
        po_text: str = payload["po_text"]
        mode: str = payload.get("mode", "empty_or_same")
        language: str = payload.get("language", "zh_TW")
        batch_size: int = int(payload.get("batch_size", 100))
        existing_po_text: str | None = payload.get("existing_po_text")
        filter_ui: bool = bool(payload.get("filter_ui", False))
        limit: int = int(payload.get("limit", 0))

        entries = parse_po_entries(po_text, source_name=f"<{domain}>")
        if mode == "same_only":
            selected = [e for e in entries if e.msgstr == e.msgid]
        elif mode == "empty_or_same":
            selected = [e for e in entries if e.msgstr == "" or e.msgstr == e.msgid]
        elif mode == "diff_missing":
            known = {e.msgid for e in parse_po_entries(existing_po_text or "", source_name="<existing>")}
            selected = [e for e in entries if e.msgid and e.msgid not in known]
            if filter_ui:
                selected = [e for e in selected if looks_translatable_ui(e.msgid)]
            if limit > 0:
                selected = selected[:limit]
        else:
            return err("INVALID_MODE", f"unknown batch export mode: {mode}")

        chunks = [selected[i : i + batch_size] for i in range(0, len(selected), batch_size)]
        total = len(chunks)
        prefix = "ui" if mode == "diff_missing" else (f"{domain}-placeholder" if mode == "same_only" else f"{domain}-untranslated")
        batch_files = []
        for idx, chunk in enumerate(chunks, start=1):
            filename = f"{prefix}-{language}-{idx:03d}.po"
            batch_files.append(
                {
                    "filename": filename,
                    "batch_index": idx,
                    "entry_count": len(chunk),
                    "po_text": _serialize_batch(
                        chunk,
                        domain=domain,
                        language=language,
                        batch_index=idx,
                        total_batches=total,
                        mode=mode,
                    ),
                }
            )
        return ok(
            {
                "domain": domain,
                "mode": mode,
                "total_selected": len(selected),
                "batch_count": total,
                "batches": batch_files,
            }
        )
    except (KeyError, ValueError, PoSyntaxError) as exc:
        return err("PO_SYNTAX_ERROR", str(exc))


def validate_batch(payload: dict) -> dict:
    """PROTECTED GATE: Verify translated batch preserves msgids, order, placeholders, and colors."""
    try:
        source_text: str = payload["source_po_text"]
        translated_text: str = payload["translated_po_text"]
        source_entries = parse_po_entries(source_text, source_name="<source-po>")
        translated_entries = parse_po_entries(translated_text, source_name="<translated-po>")
    except (KeyError, PoSyntaxError) as exc:
        return err("PO_SYNTAX_ERROR", str(exc))

    errors: list[str] = []
    if [e.msgid for e in translated_entries] != [e.msgid for e in source_entries]:
        errors.append("msgid order or content differs from source batch")
        return ok({"valid": False, "entry_count": len(source_entries), "errors": errors})

    for index, (src, tr) in enumerate(zip(source_entries, translated_entries), start=1):
        if not tr.msgstr:
            errors.append(f"entry {index} has empty msgstr for {src.msgid!r}")
        src_ph = placeholder_counter(src.msgid)
        tr_ph = placeholder_counter(tr.msgstr)
        if tr_ph != src_ph:
            errors.append(
                f"entry {index} placeholder tokens differ for {src.msgid!r}: "
                f"expected {dict(src_ph)!r}, got {dict(tr_ph)!r}"
            )
        src_col = color_counter(src.msgid)
        tr_col = color_counter(tr.msgstr)
        if tr_col != src_col:
            errors.append(
                f"entry {index} color escapes differ for {src.msgid!r}: "
                f"expected {dict(src_col)!r}, got {dict(tr_col)!r}"
            )
    return ok({"valid": len(errors) == 0, "entry_count": len(source_entries), "errors": errors})


def fill_placeholders(payload: dict) -> dict:
    """Fill empty msgstr entries with source msgid text (deprecated workflow compatibility)."""
    try:
        po_text: str = payload["po_text"]
        blocks = parse_po_blocks(po_text, source_name="<po>")
        out_lines: list[str] = []
        filled = 0
        for block in blocks:
            if block.msgid and block.msgstr == "":
                for line in block.raw_lines:
                    if line.strip().startswith("msgstr "):
                        out_lines.append(f"msgstr {po_quote(block.msgid)}")
                    else:
                        out_lines.append(line)
                filled += 1
            else:
                out_lines.extend(block.raw_lines)
            out_lines.append("")
        return ok({"po_text": "\n".join(out_lines).rstrip() + "\n", "filled": filled})
    except (KeyError, PoSyntaxError) as exc:
        return err("PO_SYNTAX_ERROR", str(exc))
