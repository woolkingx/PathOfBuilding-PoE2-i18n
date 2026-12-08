"""Protected dropdown display graph static audit (`i18n.audit.dropdown_graph`)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from i18n.catalog.store import PoCatalog
from i18n.codec.lua import LUA_STRING_RE, decode_lua_string, strip_lua_comment
from i18n.codec.po import PoSyntaxError
from i18n.contracts import err, ok

SCAN_DIRS = ("src/Classes/", "src/Modules/")
SKIP_FILES = {
    "src/Classes/Item.lua", "src/Classes/ModDB.lua", "src/Classes/ModList.lua",
    "src/Modules/BuildDisplayStats.lua", "src/Modules/CalcBase.lua", "src/Modules/CalcDefence.lua",
    "src/Modules/CalcOffence.lua", "src/Modules/CalcSections.lua", "src/Modules/CalcSetup.lua",
    "src/Modules/CalcTriggers.lua", "src/Modules/Data.lua", "src/Modules/Lang.lua",
    "src/Modules/ModParser.lua", "src/Modules/Utils.lua",
}
TABLE_START_RE = re.compile(r"^\s*(?:local\s+)?([\w.:\[\]\"']+)\s*=\s*\{\s*(?:--.*)?$")
LABEL_RE = re.compile(r"\blabel\s*=\s*(?:(?P<func>[\w.:]+)\s*\(\s*)?(?P<string>\"(?:\\.|[^\"])*\"|'(?:\\.|[^'])*')")
INLINE_DROPDOWN_RE = re.compile(r"new\s*\(\s*['\"]DropDownControl['\"]")
TRANSLATOR_NAMES = {
    "tr": "ui", "ui": "ui", "translateUI": "ui", "TranslateUI": "ui", "formatUI": "ui-format",
    "FormatUI": "ui-format", "lang:Pob": "ui", "trItem": "items", "TranslateItem": "items",
    "trSkill": "skills", "TranslateSkill": "skills", "trStat": "stats", "TranslateStat": "stats",
    "trPassive": "passives", "TranslatePassive": "passives",
}
COMMON_DISPLAY_TOKENS = {"PoE2", "IPv4", "IPv6", "HTTP", "SOCKS", "SOCKS5H", "100%", "125%", "150%", "175%", "200%", "225%", "250%"}


@dataclass(frozen=True)
class LabelNode:
    source_id: str
    path: str
    line: int
    msgid: str
    route: str
    snippet: str


@dataclass(frozen=True)
class ListSource:
    source_id: str
    path: str
    line: int
    kind: str
    snippet: str
    labels: tuple[LabelNode, ...]


@dataclass(frozen=True)
class DropdownNode:
    control_id: str
    path: str
    line: int
    snippet: str
    list_refs: tuple[str, ...]


def _compact(text: str, limit: int = 120) -> str:
    s = " ".join(text.split())
    return s if len(s) <= limit else s[: limit - 3] + "..."


def _brace_delta(line: str) -> int:
    stripped = LUA_STRING_RE.sub('""', strip_lua_comment(line))
    return stripped.count("{") - stripped.count("}")


def _collect_block(lines: list[str], start_index: int, paren: bool) -> tuple[str, int]:
    depth = 0
    chunks: list[str] = []
    for index in range(start_index, len(lines)):
        line = lines[index]
        chunks.append(line)
        depth += _brace_delta(line)
        if paren:
            stripped = LUA_STRING_RE.sub('""', strip_lua_comment(line))
            depth += stripped.count("(") - stripped.count(")")
        if index > start_index and depth <= 0:
            return "\n".join(chunks), index
    return "\n".join(chunks), len(lines) - 1


def _labels_from_block(source_id: str, rel: str, start_line: int, kind: str, block: str) -> ListSource:
    labels: list[LabelNode] = []
    for offset, line in enumerate(block.splitlines()):
        match = LABEL_RE.search(line)
        if not match or line[: match.start()].rstrip().endswith("."):
            continue
        msgid = decode_lua_string(match.group("string"))
        route = TRANSLATOR_NAMES.get(match.group("func") or "", "raw")
        labels.append(LabelNode(source_id, rel, start_line + offset, msgid, route, _compact(line)))
    return ListSource(source_id, rel, start_line, kind, _compact(block.splitlines()[0]), tuple(labels))


def _scan_files(files: dict[str, str]) -> tuple[list[ListSource], list[DropdownNode]]:
    sources: list[ListSource] = []
    dropdowns: list[DropdownNode] = []
    for rel in sorted(files):
        if not (rel.startswith(SCAN_DIRS) and rel.endswith(".lua")) or rel in SKIP_FILES:
            continue
        lines = files[rel].splitlines()
        index = 0
        while index < len(lines):
            line = lines[index]
            if INLINE_DROPDOWN_RE.search(line):
                block, end_index = _collect_block(lines, index, paren=True)
                control_id = f"{rel}:{index + 1}"
                inline_source = _labels_from_block(control_id + ":inline", rel, index + 1, "inline-dropdown", block)
                if inline_source.labels:
                    sources.append(inline_source)
                refs = tuple(sorted(set(re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", block))))
                dropdowns.append(DropdownNode(control_id, rel, index + 1, _compact(line), refs))
                index = end_index + 1
                continue
            start = TABLE_START_RE.match(line)
            if start:
                block, end_index = _collect_block(lines, index, paren=False)
                if "label" in block:
                    source_id = f"{rel}:{start.group(1)}:{index + 1}"
                    source = _labels_from_block(source_id, rel, index + 1, "table", block)
                    if source.labels:
                        sources.append(source)
                index = end_index + 1
                continue
            index += 1
    return sources, dropdowns


def _risk(route: str, po_status: str) -> tuple[str, str]:
    if route != "raw":
        if po_status == "missing":
            return "medium", "routed label has no UI PO entry"
        if po_status in {"empty", "same"}:
            return "medium", "routed label has untranslated UI PO entry"
        return "ok", "translated route"
    if po_status == "translated":
        return "high", "PO translation exists but dropdown label is not routed"
    if po_status in {"empty", "same"}:
        return "high", "dropdown label is raw and PO entry is untranslated"
    return "medium", "dropdown label is raw and missing from UI PO"


def run(payload: dict) -> dict:
    files = payload.get("files")
    po_text = payload.get("po_text")
    include_common = bool(payload.get("include_common_tokens", False))
    if not isinstance(files, dict) or not isinstance(po_text, str):
        return err("MISSING_INPUT", "payload requires 'files' and 'po_text'")
    try:
        catalog = PoCatalog.from_text(po_text, source_name="pob.po")
    except PoSyntaxError as exc:
        return err("PO_SYNTAX_ERROR", str(exc))

    sources, dropdowns = _scan_files(files)
    inline_map = {d.control_id + ":inline": d for d in dropdowns}
    findings: list[dict] = []
    graph: list[dict] = []

    for source in sources:
        if source.kind == "inline-dropdown":
            linked = [inline_map[source.source_id]] if source.source_id in inline_map else []
        else:
            name = source.source_id.split(":")[-2].split(".")[-1]
            linked = [d for d in dropdowns if name in d.list_refs]

        for label in source.labels:
            po_status = catalog.status(label.msgid)
            msgstr = catalog.entries.get(label.msgid)
            route = label.route if label.route != "raw" else ("dropdown-render-ui" if linked else "raw")
            severity, risk = _risk(route, po_status)
            graph.append(
                {
                    "source": source.source_id,
                    "source_kind": source.kind,
                    "dropdowns": [d.control_id for d in linked],
                    "path": label.path,
                    "line": label.line,
                    "msgid": label.msgid,
                    "source_route": label.route,
                    "effective_route": route,
                    "po_status": po_status,
                    "msgstr": msgstr,
                    "common_token": label.msgid in COMMON_DISPLAY_TOKENS,
                    "severity": severity,
                    "risk": risk,
                }
            )
            if (not linked and source.kind != "inline-dropdown") or (not include_common and label.msgid in COMMON_DISPLAY_TOKENS):
                continue
            if severity != "ok":
                findings.append(
                    {
                        "severity": severity,
                        "risk": risk,
                        "path": label.path,
                        "line": label.line,
                        "dropdown": ", ".join(d.control_id for d in linked) or "(list source not linked)",
                        "source": source.source_id,
                        "msgid": label.msgid,
                        "route": route,
                        "po_status": po_status,
                        "msgstr": msgstr,
                    }
                )

    order = {"high": 0, "medium": 1, "low": 2, "ok": 3}
    findings.sort(key=lambda r: (order.get(r["severity"], 9), r["path"], r["line"], r["msgid"]))
    summary: dict[str, int] = {"findings": len(findings)}
    for f in findings:
        summary[f"severity:{f['severity']}"] = summary.get(f"severity:{f['severity']}", 0) + 1
        summary[f"risk:{f['risk']}"] = summary.get(f"risk:{f['risk']}", 0) + 1

    return ok({"summary": summary, "findings": findings, "graph": graph})
