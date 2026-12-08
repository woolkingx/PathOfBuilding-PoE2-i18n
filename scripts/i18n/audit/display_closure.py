"""Protected zh_TW display closure audit (`i18n.audit.display_closure`)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from i18n.catalog.store import PoCatalog
from i18n.codec.lua import decode_lua_string
from i18n.codec.po import PoSyntaxError
from i18n.contracts import err, ok

LABEL_RE = re.compile(r"\blabel\s*=\s*([\"'])(.*?)(?<!\\)\1")
TREE_NAME_RE = re.compile(r"\bname\s*=\s*([\"'])(.*?)(?<!\\)\1")


@dataclass(frozen=True)
class Finding:
    surface: str
    category: str
    path: str
    line: int
    msgid: str
    detail: str

    def row(self) -> dict[str, Any]:
        return {
            "surface": self.surface,
            "category": self.category,
            "path": self.path,
            "line": self.line,
            "msgid": self.msgid,
            "detail": self.detail,
        }


def _scan_calc_labels(files: dict[str, str], pob_catalog: PoCatalog) -> list[Finding]:
    findings: list[Finding] = []
    for rel in ("src/Modules/CalcSections.lua", "src/Modules/BuildDisplayStats.lua"):
        text = files.get(rel, "")
        for match in LABEL_RE.finditer(text):
            msgid = match.group(2)
            status = pob_catalog.status(msgid)
            if status in {"missing", "empty", "same"}:
                findings.append(
                    Finding(
                        surface="calcs_table",
                        category=f"po_{status}",
                        path=rel,
                        line=text[: match.start()].count("\n") + 1,
                        msgid=msgid,
                        detail="calc label must be present and translated in pob.po",
                    )
                )
    return findings


def _scan_tree_msgids(files: dict[str, str], passive_catalog: PoCatalog, stats_catalog: PoCatalog) -> list[Finding]:
    findings: list[Finding] = []
    for rel, text in sorted(files.items()):
        if not (rel.startswith("src/TreeData/") and rel.endswith("/tree.lua")):
            continue
        for match in TREE_NAME_RE.finditer(text):
            msgid = decode_lua_string(match.group(1) + match.group(2) + match.group(1))
            if msgid and passive_catalog.status(msgid) == "missing":
                findings.append(
                    Finding(
                        surface="passive_tree",
                        category="passive_msgid_missing",
                        path=rel,
                        line=text[: match.start()].count("\n") + 1,
                        msgid=msgid,
                        detail="tree node/class display name must exist in passives.po",
                    )
                )
        in_stats = False
        depth = 0
        for line_no, line in enumerate(text.splitlines(), 1):
            stripped = line.strip()
            if not in_stats and stripped.startswith("stats={"):
                in_stats = True
                depth = stripped.count("{") - stripped.count("}")
                continue
            if not in_stats:
                continue
            depth += stripped.count("{") - stripped.count("}")
            for match in re.finditer(r"([\"'])(?:\\.|(?!\1).)*\1", stripped):
                msgid = decode_lua_string(match.group(0))
                if msgid and stats_catalog.status(msgid) == "missing":
                    findings.append(
                        Finding(
                            surface="passive_tree",
                            category="stat_msgid_missing",
                            path=rel,
                            line=line_no,
                            msgid=msgid,
                            detail="tree stat display text must exist in stats.po",
                        )
                    )
            if depth <= 0:
                in_stats = False
                depth = 0
    return findings


def _scan_raw_display_routes(files: dict[str, str]) -> list[Finding]:
    checks = [
        (
            "passive_tree",
            "src/Classes/TreeTab.lua",
            re.compile(r"\blabel\s*=\s*addition\.dn|\bdescriptions\s*=\s*copyTable\(addition\.sd\)"),
            "tree timeless/search display should translate dn/sd",
        ),
        (
            "passive_tree",
            "src/Classes/ItemsTab.lua",
            re.compile(r"tooltip:AddLine\([^,\n]+,\s*(?:colorCodes\.MAGIC\s*\.\.\s*node\.dn|['\"]\^x7F7F7F['\"]\s*\.\.\s*stat)"),
            "cluster node tooltip should translate node name/stat text",
        ),
        (
            "items_list",
            "src/Classes/ItemListControl.lua",
            re.compile(r"trItem\(item\.name\)"),
            "item list display should use component-aware TranslateItemDisplay(item)",
        ),
        (
            "items_list",
            "src/Classes/ItemDBControl.lua",
            re.compile(r"trItem\(item\.name\)|itemSearchText\(item\.name\)"),
            "item DB display/search should use item object helpers",
        ),
        (
            "items_list",
            "src/Classes/ItemSlotControl.lua",
            re.compile(r"trItem\(item\.name\)"),
            "item slot dropdown should use component-aware TranslateItemDisplay(item)",
        ),
    ]
    findings: list[Finding] = []
    for surface, rel, pattern, detail in checks:
        text = files.get(rel, "")
        for line_no, line in enumerate(text.splitlines(), 1):
            if pattern.search(line):
                findings.append(Finding(surface, "raw_display_route", rel, line_no, "", detail))
            if surface == "passive_tree" and "nodeSlider" in line and ".sd[" in line and "trStat(" not in line:
                findings.append(Finding(surface, "raw_display_route", rel, line_no, "", detail))

    skills_text = files.get("src/Classes/SkillsTab.lua", "")
    if ":SetDisplayGem(" not in skills_text or "nameSpec:SetText(gemInstance.nameSpec)" in skills_text:
        findings.append(
            Finding(
                surface="skills_selected",
                category="raw_display_route",
                path="src/Classes/SkillsTab.lua",
                line=0,
                msgid="",
                detail="GemSelectControl selected field must use SetDisplayGem (no raw nameSpec:SetText overwrite)",
            )
        )
    return findings


def run(payload: dict) -> dict:
    files = payload.get("files")
    po_texts = payload.get("po_texts")
    if not isinstance(files, dict) or not isinstance(po_texts, dict):
        return err("MISSING_INPUT", "payload requires 'files' and 'po_texts'")
    try:
        pob = PoCatalog.from_text(po_texts["pob"], source_name="pob.po")
        passives = PoCatalog.from_text(po_texts["passives"], source_name="passives.po")
        stats = PoCatalog.from_text(po_texts["stats"], source_name="stats.po")
    except (KeyError, PoSyntaxError) as exc:
        return err("PO_SYNTAX_ERROR", str(exc))

    findings: list[Finding] = []
    findings.extend(_scan_calc_labels(files, pob))
    findings.extend(_scan_tree_msgids(files, passives, stats))
    findings.extend(_scan_raw_display_routes(files))

    summary: dict[str, int] = {}
    for f in findings:
        key = f"{f.surface}:{f.category}"
        summary[key] = summary.get(key, 0) + 1
    return ok({"open": len(findings), "summary": summary, "findings": [f.row() for f in findings]})
