"""Pure PoeCharm CSV translation mapping (`i18n.catalog.poecharm`)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from i18n.catalog.store import validate_translation_tokens
from i18n.codec.po import PoSyntaxError, parse_po_blocks, parse_po_entries, po_quote
from i18n.contracts import PoEntry, err, ok

COLOR_RE = re.compile(r"\^(?:x[0-9A-Fa-f]{6}|.)")


@dataclass(frozen=True)
class CsvTranslation:
    source: str
    target: str
    origin: str


def normalize_ui_key(text: str) -> str:
    stripped = COLOR_RE.sub("", text).strip()
    if stripped.endswith(":"):
        stripped = stripped[:-1].strip()
    return stripped


def import_exact_csv(payload: dict) -> dict:
    try:
        po_text: str = payload["po_text"]
        csv_rows: list[CsvTranslation] = payload["csv_rows"]
        allow_normalized: bool = bool(payload.get("allow_normalized", False))

        exact_map: dict[str, str] = {}
        normalized_map: dict[str, str | None] = {}
        for item in csv_rows:
            exact_map.setdefault(item.source, item.target)
            norm = normalize_ui_key(item.source)
            if norm:
                if norm not in normalized_map:
                    normalized_map[norm] = item.target
                elif normalized_map[norm] != item.target:
                    normalized_map[norm] = None

        blocks = parse_po_blocks(po_text, source_name="<po>")
        out_lines: list[str] = []
        exact_updates = 0
        normalized_updates = 0
        skipped_invalid = 0

        for block in blocks:
            cur = block.msgstr or ""
            if block.msgid and (cur == "" or cur == block.msgid):
                candidate = exact_map.get(block.msgid)
                match_kind = "exact"
                if candidate is None and allow_normalized:
                    candidate = normalized_map.get(normalize_ui_key(block.msgid))
                    match_kind = "normalized"
                if candidate and candidate != cur:
                    if validate_translation_tokens(block.msgid, candidate) is not None:
                        skipped_invalid += 1
                        out_lines.extend(block.raw_lines)
                    else:
                        replaced = []
                        skip_cont = False
                        for line in block.raw_lines:
                            st = line.strip()
                            if st.startswith("msgstr "):
                                replaced.append(f"msgstr {po_quote(candidate)}")
                                skip_cont = True
                                continue
                            if skip_cont:
                                if st.startswith('"'):
                                    continue
                                skip_cont = False
                            replaced.append(line)
                        out_lines.extend(replaced)
                        if match_kind == "exact":
                            exact_updates += 1
                        else:
                            normalized_updates += 1
                else:
                    out_lines.extend(block.raw_lines)
            else:
                out_lines.extend(block.raw_lines)
            out_lines.append("")

        return ok(
            {
                "po_text": "\n".join(out_lines).rstrip() + "\n",
                "exact_updates": exact_updates,
                "normalized_updates": normalized_updates,
                "skipped_invalid": skipped_invalid,
            }
        )
    except (KeyError, PoSyntaxError) as exc:
        return err("PO_SYNTAX_ERROR", str(exc))


def build_ui_po_from_csv(payload: dict) -> dict:
    try:
        candidate_po_text: str = payload["candidate_po_text"]
        csv_map: dict[str, tuple[str, str]] = payload["csv_map"]
        language: str = payload.get("language", "zh_CN")

        msgids = [e.msgid for e in parse_po_entries(candidate_po_text, source_name="<candidate>")]
        lines = [
            f"# Path of Building UI catalog ({language}).",
            f"# Imported exact matches from PoeCharm {language} CSV.",
            'msgid ""',
            'msgstr ""',
            '"Project-Id-Version: Path of Building PoE2 UI\\n"',
            '"Content-Type: text/plain; charset=UTF-8\\n"',
            '"Content-Transfer-Encoding: 8bit\\n"',
            f'"Language: {language}\\n"',
            "",
        ]
        translated = 0
        for msgid in msgids:
            match = csv_map.get(msgid)
            if match:
                msgstr, source_name = match
                lines.append(f"#. Imported from PoeCharm: {source_name}")
                lines.append(f"msgid {po_quote(msgid)}")
                lines.append(f"msgstr {po_quote(msgstr)}")
                translated += 1
            else:
                lines.append(f"msgid {po_quote(msgid)}")
                lines.append('msgstr ""')
            lines.append("")

        return ok(
            {
                "po_text": "\n".join(lines).rstrip() + "\n",
                "total": len(msgids),
                "translated": translated,
                "untranslated": len(msgids) - translated,
            }
        )
    except (KeyError, PoSyntaxError) as exc:
        return err("PO_SYNTAX_ERROR", str(exc))
