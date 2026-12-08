"""Pure UI msgid candidate extractor (`i18n.extractor.ui`)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from i18n.codec.lua import LUA_STRING_RE, decode_lua_string, lua_block_delta
from i18n.codec.po import PoSyntaxError, parse_po_entries, po_quote
from i18n.contracts import err, ok

SCAN_DIRS = ("src/Classes/", "src/Modules/")
CONFIG_OPTIONS_FILE = "src/Modules/ConfigOptions.lua"
SKIP_FILES = {
    "src/Modules/BuildDisplayStats.lua",
    "src/Modules/BuildSiteTools.lua",
    "src/Modules/CalcBase.lua",
    "src/Modules/CalcDefence.lua",
    "src/Modules/CalcOffence.lua",
    "src/Modules/CalcSections.lua",
    "src/Modules/CalcSetup.lua",
    "src/Modules/CalcTriggers.lua",
    CONFIG_OPTIONS_FILE,
    "src/Modules/Data.lua",
    "src/Modules/Lang.lua",
    "src/Modules/Utils.lua",
}
CONTROL_CLASSES = {
    "ButtonControl",
    "CheckBoxControl",
    "DropDownControl",
    "EditControl",
    "LabelControl",
    "ListControl",
    "SectionControl",
}
SKIP_STRINGS = CONTROL_CLASSES | {
    "", " ", "LEFT", "RIGHT", "CENTER", "CENTER_X", "CENTER_Y", "TOP", "TOPLEFT", "TOPRIGHT",
    "BOTTOM", "BOTTOMLEFT", "BOTTOMRIGHT", "VAR", "VAR BOLD", "FIXED", "FIXED BOLD", "FONTIN SC",
    "FONTIN ITALIC", "FONTIN SC ITALIC", "cancel", "close", "confirm", "create", "edit", "label",
    "open", "save", "tooltip", "enabled", "visible", "font", "x", "y", "width", "height", "^x",
}
REVIEWED_NON_UI_MSGIDS = {
    "Abberath's Horn", "Distilled", "Evasion", "Goat's Horn", "Radius", "Rarity: %w+",
    "Scholar's Platinum Kris of Joy", "True", "Ward",
}
CALC_LABEL_FILES = ("src/Modules/CalcSections.lua", "src/Modules/BuildDisplayStats.lua")
LUA_LONG_STRING_START_RE = re.compile(r"\[(=*)\[")
CONFIG_FIELD_RE = re.compile(r"\b(section|label|tooltip|inactiveText)\s*=\s*")
WORD_RE = re.compile(r"[A-Za-z]")
COLOR_PREFIX_RE = re.compile(r"^(\^(?:x[0-9A-Fa-f]{6}|[0-9]))+")
FORMAT_FRAGMENT_RE = re.compile(r"^[%0-9+\-.,: ]*[cdfgiosuxXqEG][%0-9+\-.,: cdfgiosuxXqEG]*$")
INTERNAL_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
CAMEL_INTERNAL_RE = re.compile(r"(?:[a-z][A-Z]|[A-Z][a-z]+[A-Z])")
DATA_KEY_RE = re.compile(r"^(?:\d+[A-Za-z]|[A-Za-z]+:[A-Za-z0-9_:]+|\{[^}]+:)")
CONTROL_KEY_FRAGMENT_RE = re.compile(r"controls\s*\[[^\]]*$")


@dataclass
class Candidate:
    msgid: str
    refs: set[tuple[str, int, str]] = field(default_factory=set)


def strip_color_prefix(text: str) -> str:
    return COLOR_PREFIX_RE.sub("", text.strip()).strip()


def classify_line(line: str, include_tooltips: bool = False) -> str | None:
    if "TranslateUI(" in line or "FormatUI(" in line:
        return "translate-ui"
    if any(f'new("{name}"' in line or f"new('{name}'" in line for name in CONTROL_CLASSES):
        return "control-constructor"
    if re.search(r"\b(label|variantName)\s*=", line):
        return "label-field"
    if re.search(r"\b(defaultText|noMatchesText|NO_MATCH_TEXT)\s*=", line):
        return "control-default-text"
    if re.search(r"\bSet(?:Placeholder|Text)\s*\(", line):
        return "control-set-text"
    if re.search(r"\b(?:stateText|statusText|noticeText)\s*=", line):
        return "status-text"
    if re.search(r"\bOpen(?:Popup|ConfirmPopup|MessagePopup)\s*\(", line):
        return "popup"
    if "DrawString(" in line:
        return "draw-string"
    if include_tooltips and re.search(r"\btooltipText\s*=", line):
        return "tooltip-text"
    if include_tooltips and "AddLine(" in line:
        return "tooltip-line"
    if include_tooltips and "addTooltipLine(" in line:
        return "tooltip-helper-line"
    if include_tooltips and "AddStatComparesToTooltip(" in line:
        return "stat-compare-tooltip-header"
    return None


def is_candidate(text: str) -> bool:
    if text in SKIP_STRINGS or text in REVIEWED_NON_UI_MSGIDS:
        return False
    if FORMAT_FRAGMENT_RE.fullmatch(text) or DATA_KEY_RE.match(text):
        return False
    if text.startswith(("]] ..", "%^", "^The", "-")) or text.endswith("-") or text.startswith("%"):
        return False
    if INTERNAL_IDENTIFIER_RE.fullmatch(text) and (
        text[0].islower() or text.isupper() or CAMEL_INTERNAL_RE.search(text)
    ):
        return False
    if not WORD_RE.search(text) or len(text.strip()) < 2:
        return False
    if text.startswith(("Metadata/", "Art/", "https://", "http://")):
        return False
    if "/" in text and not text.startswith("<"):
        return False
    if text.endswith((".lua", ".xml", ".png", ".jpg", ".otf", ".ttf")) or text.count("%") > 4:
        return False
    return True


def is_config_options_candidate(text: str) -> bool:
    if text in SKIP_STRINGS or text in REVIEWED_NON_UI_MSGIDS or FORMAT_FRAGMENT_RE.fullmatch(text):
        return False
    if text.startswith(("]] ..", "%^", "^The", "-")) or text.endswith("-") or text.startswith("%"):
        return False
    if not WORD_RE.search(text) or len(text.strip()) < 2:
        return False
    if text.startswith(("Metadata/", "Art/", "https://", "http://")):
        return False
    if "/" in text and not text.startswith("<"):
        return False
    if text.endswith((".lua", ".xml", ".png", ".jpg", ".otf", ".ttf")) or text.count("%") > 4:
        return False
    return True


def _extract_config_field_value(lines: list[str], line_index: int, start: int) -> tuple[str | None, int]:
    line = lines[line_index]
    pos = start
    while pos < len(line) and line[pos].isspace():
        pos += 1
    string_match = LUA_STRING_RE.match(line, pos)
    if string_match:
        tail = line[string_match.end() :].lstrip()
        if tail.startswith(".."):
            return None, line_index
        return decode_lua_string(string_match.group(0)), line_index
    long_match = LUA_LONG_STRING_START_RE.match(line, pos)
    if not long_match:
        return None, line_index
    close = "]" + long_match.group(1) + "]"
    start_pos = long_match.end()
    end = line.find(close, start_pos)
    if end >= 0:
        return line[start_pos:end], line_index
    long_lines = [line[start_pos:]]
    cur_index = line_index + 1
    while cur_index < len(lines):
        next_line = lines[cur_index]
        end = next_line.find(close)
        if end >= 0:
            long_lines.append(next_line[:end])
            return "\n".join(long_lines), cur_index
        long_lines.append(next_line)
        cur_index += 1
    return None, line_index


def collect_candidates(files: dict[str, str], known: set[str], include_tooltips: bool = False) -> dict[str, Candidate]:
    candidates: dict[str, Candidate] = {}
    known_norm = known | {strip_color_prefix(m) for m in known}
    for rel in sorted(files):
        if not (rel.startswith(SCAN_DIRS) and rel.endswith(".lua")) or rel in SKIP_FILES:
            continue
        lines = files[rel].splitlines()
        line_index = 0
        label_function_depth = 0
        while line_index < len(lines):
            line_no = line_index + 1
            line = lines[line_index]
            line_index += 1
            if line.lstrip().startswith("--"):
                continue
            in_label_function = label_function_depth > 0
            reason = "label-function-body" if in_label_function else classify_line(line, include_tooltips)
            if not in_label_function and re.search(r"\blabel\s*=\s*function\s*\(", line):
                label_function_depth = lua_block_delta(line)
            if not reason:
                continue
            raw_msgids: list[str] = []
            long_match = LUA_LONG_STRING_START_RE.search(line)
            if long_match:
                close = "]" + long_match.group(1) + "]"
                start = long_match.end()
                end = line.find(close, start)
                if end >= 0:
                    raw_msgids.append(line[start:end])
                else:
                    long_lines = [line[start:]]
                    while line_index < len(lines):
                        next_line = lines[line_index]
                        line_index += 1
                        end = next_line.find(close)
                        if end >= 0:
                            long_lines.append(next_line[:end])
                            break
                        long_lines.append(next_line)
                    raw_msgids.append("\n".join(long_lines))
            else:
                for match in LUA_STRING_RE.finditer(line):
                    if CONTROL_KEY_FRAGMENT_RE.search(line[: match.start()]):
                        continue
                    raw_msgids.append(decode_lua_string(match.group(0)))
            for raw_msgid in raw_msgids:
                msgid = strip_color_prefix(raw_msgid)
                if msgid in known_norm or not is_candidate(msgid):
                    continue
                candidates.setdefault(msgid, Candidate(msgid)).refs.add((rel, line_no, reason))
            if in_label_function:
                label_function_depth += lua_block_delta(line)
    return dict(sorted(candidates.items(), key=lambda item: item[0].lower()))


def collect_calc_label_candidates(files: dict[str, str], known: set[str]) -> dict[str, Candidate]:
    candidates: dict[str, Candidate] = {}
    known_norm = known | {strip_color_prefix(m) for m in known}
    label_re = re.compile(r"\blabel\s*=\s*(['\"])(.*?)(?<!\\)\1")
    for rel in CALC_LABEL_FILES:
        text = files.get(rel)
        if not text:
            continue
        for match in label_re.finditer(text):
            msgid = decode_lua_string(match.group(1) + match.group(2) + match.group(1))
            if msgid in known_norm or msgid in SKIP_STRINGS or not WORD_RE.search(msgid) or len(msgid.strip()) < 2:
                continue
            line_no = text[: match.start()].count("\n") + 1
            candidates.setdefault(msgid, Candidate(msgid)).refs.add((rel, line_no, "calc-label"))
    return dict(sorted(candidates.items(), key=lambda item: item[0].lower()))


def collect_config_options_candidates(files: dict[str, str], known: set[str]) -> dict[str, Candidate]:
    candidates: dict[str, Candidate] = {}
    known_norm = known | {strip_color_prefix(m) for m in known}
    text = files.get(CONFIG_OPTIONS_FILE)
    if not text:
        return candidates
    lines = text.splitlines()
    for line_index, line in enumerate(lines):
        if line.lstrip().startswith("--"):
            continue
        for match in CONFIG_FIELD_RE.finditer(line):
            raw_msgid, _ = _extract_config_field_value(lines, line_index, match.end())
            if raw_msgid is None:
                continue
            msgid = strip_color_prefix(raw_msgid.strip())
            if msgid in known_norm or not is_config_options_candidate(msgid):
                continue
            candidates.setdefault(msgid, Candidate(msgid)).refs.add(
                (CONFIG_OPTIONS_FILE, line_index + 1, f"config-options-{match.group(1)}")
            )
    return dict(sorted(candidates.items(), key=lambda item: item[0].lower()))


def collect_config_options_dropdown_candidates(files: dict[str, str], entries: dict[str, str]) -> dict[str, Candidate]:
    candidates: dict[str, Candidate] = {}
    translated = {msgid for msgid, msgstr in entries.items() if msgstr and msgstr != msgid}
    translated_norm = translated | {strip_color_prefix(m) for m in translated}
    text = files.get(CONFIG_OPTIONS_FILE)
    if not text:
        return candidates
    lines = text.splitlines()
    in_list = False
    depth = 0
    for line_index, line in enumerate(lines):
        if line.lstrip().startswith("--"):
            continue
        scan_from = 0
        if re.search(r"\blist\s*=", line):
            in_list = True
            scan_from = line.find("list")
            depth = 0
        elif not in_list:
            continue
        search_line = line[scan_from:]
        for match in re.finditer(r"\blabel\s*=\s*", search_line):
            raw_msgid, _ = _extract_config_field_value(lines, line_index, scan_from + match.end())
            if raw_msgid is None:
                continue
            msgid = strip_color_prefix(raw_msgid.strip())
            if msgid in translated_norm or not is_config_options_candidate(msgid):
                continue
            candidates.setdefault(msgid, Candidate(msgid)).refs.add(
                (CONFIG_OPTIONS_FILE, line_index + 1, "config-options-dropdown-label")
            )
        depth += line.count("{") - line.count("}")
        if in_list and depth <= 0:
            in_list = False
    return dict(sorted(candidates.items(), key=lambda item: item[0].lower()))


def format_candidates_po(candidates: dict[str, Candidate]) -> str:
    lines = [
        "# Review-only UI msgid candidates.",
        "# Generated by scripts/extract-ui-msgids.py; merge into locale/*.po after review.",
        "",
    ]
    for candidate in candidates.values():
        for rel, line_no, reason in sorted(candidate.refs):
            lines.append(f"#: {rel}:{line_no} {reason}")
        lines.append(f"msgid {po_quote(candidate.msgid)}")
        lines.append('msgstr ""')
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def extract(payload: dict) -> dict:
    files = payload.get("files")
    if not isinstance(files, dict):
        return err("INVALID_INPUT", "payload['files'] must be dict[str, str]")
    try:
        known_po_text: str = payload.get("known_po_text") or ""
        parsed = parse_po_entries(known_po_text, source_name="<existing-po>") if known_po_text else []
    except PoSyntaxError as exc:
        return err("PO_SYNTAX_ERROR", str(exc))

    known = {e.msgid for e in parsed}
    entries = {e.msgid: e.msgstr for e in parsed}
    include_tooltips = bool(payload.get("include_tooltips", False))
    include_config_options = bool(payload.get("include_config_options", False))

    candidates = collect_candidates(files, known, include_tooltips)
    candidates.update(collect_calc_label_candidates(files, known))
    if include_config_options:
        candidates.update(collect_config_options_candidates(files, known))
        candidates.update(collect_config_options_dropdown_candidates(files, entries))
        candidates = dict(sorted(candidates.items(), key=lambda item: item[0].lower()))

    return ok(
        {
            "msgids": list(candidates.keys()),
            "candidates": {k: sorted(v.refs) for k, v in candidates.items()},
            "count": len(candidates),
            "po_text": format_candidates_po(candidates),
        }
    )
