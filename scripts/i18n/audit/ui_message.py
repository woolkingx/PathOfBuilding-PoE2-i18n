"""Protected UI/message i18n audit (`i18n.audit.ui_message`)."""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from dataclasses import dataclass

from i18n.catalog.store import PoCatalog
from i18n.codec.lua import LUA_STRING_RE, decode_lua_string, lua_block_delta, strip_lua_comment
from i18n.codec.po import PoSyntaxError
from i18n.contracts import err, ok

SCAN_DIRS = ("src/Classes/", "src/Modules/")
CONFIG_OPTIONS_FILE = "src/Modules/ConfigOptions.lua"
SKIP_FILES = {
    "src/Classes/Item.lua", "src/Classes/ModDB.lua", "src/Classes/ModList.lua",
    "src/Classes/PoEAPI.lua", "src/Classes/TradeQueryGenerator.lua", "src/Classes/TradeQueryRequests.lua",
    "src/Modules/BuildDisplayStats.lua", "src/Modules/BuildSiteTools.lua", "src/Modules/CalcBase.lua",
    "src/Modules/CalcDefence.lua", "src/Modules/CalcOffence.lua", "src/Modules/CalcSections.lua",
    "src/Modules/CalcSetup.lua", "src/Modules/CalcTriggers.lua", "src/Modules/Data.lua",
    "src/Modules/DataLegionLookUpTableHelper.lua", "src/Modules/Lang.lua",
    "src/Modules/ModParser.lua", "src/Modules/Utils.lua",
}
CONTROL_CLASSES = {"ButtonControl", "CheckBoxControl", "DropDownControl", "EditControl", "LabelControl", "ListControl", "SectionControl"}
SKIP_STRINGS = CONTROL_CLASSES | {
    "", " ", "LEFT", "RIGHT", "CENTER", "CENTER_X", "CENTER_Y", "TOP", "TOPLEFT", "TOPRIGHT",
    "BOTTOM", "BOTTOMLEFT", "BOTTOMRIGHT", "VAR", "VAR BOLD", "FIXED", "FIXED BOLD", "FONTIN SC",
    "FONTIN ITALIC", "FONTIN SC ITALIC", "cancel", "close", "confirm", "create", "edit", "enabled",
    "font", "height", "IPv4", "IPv6", "label", "open", "save", "tooltip", "visible", "width", "x", "y", "^x",
}
REVIEWED_RAW = {
    "Abberath's Horn", "Distilled", "Evasion", "Glimpse of Chaos", "Goat's Horn",
    "Radius", "Rarity: %w+", "Scholar's Platinum Kris of Joy", "True", "Ward",
}
LUA_LONG_STRING_START_RE = re.compile(r"\[(=*)\[")
DISPLAY_FIELD_RE = re.compile(r"\b(label|tooltip|tooltipText|inactiveText|defaultText|noMatchesText|statusText|stateText|noticeText|detail|title)\s*=\s*")
CONFIG_FIELD_RE = re.compile(r"\b(section|label|tooltip|inactiveText)\s*=\s*")
CONTROL_NEW_RE = re.compile(r"\bnew\s*\(\s*['\"](" + "|".join(sorted(CONTROL_CLASSES)) + r")['\"]")
DISPLAY_CALL_RE = re.compile(r"\b(DrawString|AddLine|addTooltipLine|AddStatComparesToTooltip|OpenPopup|OpenMessagePopup|OpenConfirmPopup|SetText|SetPlaceholder)\s*\(")
WORD_RE = re.compile(r"[A-Za-z]")
COLOR_PREFIX_RE = re.compile(r"^(\^(?:x[0-9A-Fa-f]{6}|[0-9]))+")
FORMAT_FRAGMENT_RE = re.compile(r"^[%0-9+\-.,: ]*[cdfgiosuxXqEG][%0-9+\-.,: cdfgiosuxXqEG]*$")
LUA_PATTERN_RE = re.compile(r"[%^$*+?.\[\]-]")
INTERNAL_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
CAMEL_INTERNAL_RE = re.compile(r"(?:[a-z][A-Z]|[A-Z][a-z]+[A-Z])")
DATA_KEY_RE = re.compile(r"^(?:\d+[A-Za-z]|[A-Za-z]+:[A-Za-z0-9_:]+|\{[^}]+:)")
RAW_FIELD_RE = re.compile(r"\b(ifSkill|ifFlag|ifCond|ifOption|ifMod|ifStat|ifEnemyCond|flag|var|val|stat|source|apply|protocol|scheme|theme|locale|sortMode|sortVal|sortDir|type|base|id|key|name)\s*=\s*$")
CONTROL_KEY_FRAGMENT_RE = re.compile(r"controls\s*\[[^\]]*$")


@dataclass(frozen=True)
class SourceCandidate:
    surface: str
    path: str
    line: int
    msgid: str
    reason: str


@dataclass(frozen=True)
class Finding:
    id: str
    surface: str
    status: str
    domain: str
    path: str
    line: int
    msgid: str
    msgstr: str | None
    reason: str


def _clean_text(text: str) -> str:
    return COLOR_PREFIX_RE.sub("", text.strip()).strip()


def _field_value(lines: list[str], line_index: int, start: int) -> tuple[str | None, int]:
    line = lines[line_index]
    pos = start
    while pos < len(line) and line[pos].isspace():
        pos += 1
    string_match = LUA_STRING_RE.match(line, pos)
    if string_match:
        if line[string_match.end() :].lstrip().startswith(".."):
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


def _is_candidate(text: str) -> bool:
    if text in SKIP_STRINGS or text in REVIEWED_RAW or not WORD_RE.search(text) or len(text) < 2:
        return False
    if FORMAT_FRAGMENT_RE.fullmatch(text) or DATA_KEY_RE.match(text):
        return False
    if text.startswith(("]] ..", "%", "^The", "-", "Metadata/", "Art/", "https://", "http://", "file://")):
        return False
    if text.endswith(("-", ".lua", ".xml", ".png", ".jpg", ".otf", ".ttf")):
        return False
    if ("/" in text and not text.startswith("<")) or text.count("%") > 4:
        return False
    if LUA_PATTERN_RE.search(text) and text.count("%") + text.count("[") + text.count("^") >= 2:
        return False
    if INTERNAL_IDENTIFIER_RE.fullmatch(text) and (text[0].islower() or text.isupper() or CAMEL_INTERNAL_RE.search(text)):
        return False
    if text.endswith(("Control", "Tab", "Class", "List", "Lib")) and " " not in text:
        return False
    return True


def _skip_position(line: str, match: re.Match[str]) -> bool:
    before = line[: match.start()]
    if RAW_FIELD_RE.search(before) or CONTROL_KEY_FRAGMENT_RE.search(before):
        return True
    return bool(re.search(r"\b(?:LoadModule|require|PCall|string\.(?:match|gsub|find)|s_(?:match|gsub|find))\s*\([^)]*$", before))


def _domain_for(candidate: SourceCandidate) -> str:
    if candidate.path in {"src/Classes/TreeTab.lua", "src/Classes/TimelessJewelListControl.lua"} and candidate.surface == "dropdown-label":
        return "domain-review"
    if candidate.surface in {"config-dropdown-label", "dropdown-label", "display-field", "display-call", "control-constructor", "label-function-body"}:
        return "ui"
    return "domain-review"


def _add_candidate(rows: list[SourceCandidate], rel: str, line_no: int, reason: str, surface: str, raw_msgid: str | None) -> None:
    if raw_msgid is None:
        return
    msgid = _clean_text(raw_msgid)
    if _is_candidate(msgid):
        rows.append(SourceCandidate(surface=surface, path=rel, line=line_no, msgid=msgid, reason=reason))


def _scan_config_options(lines: list[str]) -> list[SourceCandidate]:
    rows: list[SourceCandidate] = []
    in_list = False
    depth = 0
    for index, raw_line in enumerate(lines):
        line = strip_lua_comment(raw_line)
        if not line.strip():
            continue
        for match in CONFIG_FIELD_RE.finditer(line):
            raw_msgid, _ = _field_value(lines, index, match.end())
            _add_candidate(rows, CONFIG_OPTIONS_FILE, index + 1, f"config-options-{match.group(1)}", "display-field", raw_msgid)
        scan_from = 0
        if re.search(r"\blist\s*=", line):
            in_list = True
            depth = 0
            scan_from = line.find("list")
        elif not in_list:
            continue
        search_line = line[scan_from:]
        for match in re.finditer(r"\blabel\s*=\s*", search_line):
            raw_msgid, _ = _field_value(lines, index, scan_from + match.end())
            _add_candidate(rows, CONFIG_OPTIONS_FILE, index + 1, "config-options-dropdown-label", "config-dropdown-label", raw_msgid)
        depth += line.count("{") - line.count("}")
        if in_list and depth <= 0:
            in_list = False
    return rows


def _scan_display_file(rel: str, lines: list[str]) -> list[SourceCandidate]:
    rows: list[SourceCandidate] = []
    label_function_depth = 0
    dropdown_depth = 0
    for index, raw_line in enumerate(lines):
        line = strip_lua_comment(raw_line)
        if not line.strip():
            continue
        in_label_function = label_function_depth > 0
        in_dropdown = dropdown_depth > 0
        if CONTROL_NEW_RE.search(line):
            for m in LUA_STRING_RE.finditer(line):
                if not _skip_position(line, m):
                    _add_candidate(rows, rel, index + 1, "control-constructor", "control-constructor", decode_lua_string(m.group(0)))
        if DISPLAY_CALL_RE.search(line):
            for m in LUA_STRING_RE.finditer(line):
                if not _skip_position(line, m):
                    _add_candidate(rows, rel, index + 1, "display-call", "display-call", decode_lua_string(m.group(0)))
        for match in DISPLAY_FIELD_RE.finditer(line):
            raw_msgid, _ = _field_value(lines, index, match.end())
            surface = "dropdown-label" if in_dropdown and match.group(1) == "label" else "display-field"
            _add_candidate(rows, rel, index + 1, f"{match.group(1)}-field", surface, raw_msgid)
        if in_label_function:
            for m in LUA_STRING_RE.finditer(line):
                if not _skip_position(line, m):
                    _add_candidate(rows, rel, index + 1, "label-function-body", "label-function-body", decode_lua_string(m.group(0)))
        elif re.search(r"\blabel\s*=\s*function\s*\(", line):
            label_function_depth = max(0, lua_block_delta(line))
        if "DropDownControl" in line:
            dropdown_depth = max(1, line.count("{") - line.count("}"))
        elif in_dropdown:
            dropdown_depth += line.count("{") - line.count("}")
            if dropdown_depth <= 0:
                dropdown_depth = 0
        if in_label_function and label_function_depth > 0:
            label_function_depth += lua_block_delta(line)
            if label_function_depth <= 0:
                label_function_depth = 0
    return rows


def run(payload: dict) -> dict:
    files = payload.get("files")
    po_text = payload.get("po_text")
    if not isinstance(files, dict) or not isinstance(po_text, str):
        return err("MISSING_INPUT", "payload requires 'files' and 'po_text'")
    try:
        catalog = PoCatalog.from_text(po_text, source_name="pob.po")
    except PoSyntaxError as exc:
        return err("PO_SYNTAX_ERROR", str(exc))

    surfaces = set(payload.get("surfaces") or [])
    domains = set(payload.get("domains") or [])
    statuses = set(payload.get("statuses") or [])

    findings: dict[str, Finding] = {}
    for rel in sorted(files):
        if not (rel.startswith(SCAN_DIRS) and rel.endswith(".lua")) or rel in SKIP_FILES:
            continue
        lines = files[rel].splitlines()
        cands = _scan_config_options(lines) if rel == CONFIG_OPTIONS_FILE else _scan_display_file(rel, lines)
        for cand in cands:
            status = catalog.status(cand.msgid)
            if status == "translated":
                continue
            domain = _domain_for(cand)
            if surfaces and cand.surface not in surfaces:
                continue
            if domains and domain not in domains:
                continue
            if statuses and status not in statuses:
                continue
            fid = "UIMSG-" + hashlib.sha1(f"{cand.path}:{cand.line}:{cand.surface}:{cand.msgid}".encode("utf-8")).hexdigest()[:10].upper()
            findings[fid] = Finding(
                id=fid,
                surface=cand.surface,
                status=status,
                domain=domain,
                path=cand.path,
                line=cand.line,
                msgid=cand.msgid,
                msgstr=catalog.entries.get(cand.msgid),
                reason=cand.reason,
            )

    ordered = sorted(findings.values(), key=lambda item: (item.domain, item.path, item.line, item.msgid))
    return ok(
        {
            "open_count": len(ordered),
            "by_domain": dict(sorted(Counter(f.domain for f in ordered).items())),
            "by_surface": dict(sorted(Counter(f.surface for f in ordered).items())),
            "by_status": dict(sorted(Counter(f.status for f in ordered).items())),
            "findings": [f.__dict__ for f in ordered],
        }
    )
