"""Protected domain-display raw sink work-queue audit (`i18n.audit.domain_display`)."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any

from i18n.contracts import err, ok

SCAN_DIRS = ("src/Classes/", "src/Modules/")
DISPLAY_SINK_RE = re.compile(
    r"("
    r"new\([\"'](?:LabelControl|DropDownControl|ListControl)|"
    r"DrawString\(|"
    r"(?:tooltip|self\.tooltip):AddLine\(|"
    r"Open(?:ConfirmPopup|MessagePopup|Popup)\(|"
    r"\bt_insert\([^,\n]*(?:list|\.list)|"
    r"\b(?:label|sourceLabel|sourceName|tooltipText)\s*=(?!=)|"
    r"\bSetText\(|"
    r"\bSetList\("
    r")"
)
RAW_PATTERNS = {
    "item": [
        re.compile(r"\b(?:row\.item|item|newItem|sourceItem|sourceSingle|jewel)\.(?:name|baseName|title)\b"),
        re.compile(r"\bitem\.baseName\b"),
    ],
    "skill": [
        re.compile(r"\b(?:activeEffect|grantedEffect|skillEffect\.grantedEffect|minionSkill\.activeEffect\.grantedEffect)\.name\b"),
        re.compile(r"\b(?:gemData|gemInstance\.gemData)\.name\b"),
        re.compile(r"\b(?:gemInstance|srcInstance|skillEffect\.srcInstance)\.nameSpec\b"),
    ],
    "stat": [
        re.compile(r"\bmodLine\.line\b"),
        re.compile(r"\bnode\.sd\b"),
        re.compile(r"\bdesc\.text\b"),
    ],
}
TRANSLATED_MARKERS = {
    "item": ("trItem(", "TranslateItem(", "trItemName("),
    "skill": ("trSkill(", "TranslateSkill(", "SetDisplayGem(", "displaySkill("),
    "stat": ("trStat(", "TranslateStat(", "formatModLine(", ", true)"),
}
IGNORE_LINE_RE = re.compile(
    r"(queryTable\.query|tradeHelpers\.|BuildRaw\(|ParseRaw\(|FindSkillGem\(|itemLib\.wiki|ConPrintf\(|nameSpec:SetText\(|SetDisplayGem\()"
)


@dataclass(frozen=True)
class Finding:
    category: str
    path: str
    line_no: int
    text: str
    sink: str

    @property
    def id(self) -> str:
        normalized = re.sub(r"\s+", " ", self.text)
        return hashlib.sha1(f"{self.category}\0{self.path}\0{normalized}".encode("utf-8")).hexdigest()[:12]

    def row(self, status: str) -> dict[str, Any]:
        return {
            "id": self.id,
            "status": status,
            "category": self.category,
            "sink": self.sink,
            "path": self.path,
            "line": self.line_no,
            "text": self.text,
        }


def _classify_sink(line: str) -> str:
    if "OpenPopup(" in line or "OpenConfirmPopup(" in line or "OpenMessagePopup(" in line:
        return "popup"
    if "AddLine(" in line:
        return "tooltip"
    if "DrawString(" in line:
        return "draw"
    if "t_insert(" in line or "SetList(" in line:
        return "list"
    if "sourceLabel" in line or "sourceName" in line:
        return "source-label"
    if "label =" in line or "LabelControl" in line or "DropDownControl" in line or "ListControl" in line:
        return "label"
    if "SetText(" in line:
        return "control-update"
    return "display"


def run(payload: dict) -> dict:
    files = payload.get("files")
    if not isinstance(files, dict):
        return err("MISSING_INPUT", "payload['files'] must be dict[str, str]")
    state_data: dict[str, Any] = payload.get("state") or {"version": 1, "findings": {}}
    records: dict[str, dict[str, Any]] = dict(state_data.get("findings", {}))

    findings: list[Finding] = []
    for rel in sorted(files):
        if not (rel.startswith(SCAN_DIRS) and rel.endswith(".lua")):
            continue
        for line_no, raw_line in enumerate(files[rel].splitlines(), start=1):
            stripped = raw_line.strip()
            if not stripped or stripped.startswith("--") or IGNORE_LINE_RE.search(stripped) or not DISPLAY_SINK_RE.search(stripped):
                continue
            for category, patterns in RAW_PATTERNS.items():
                if any(p.search(stripped) for p in patterns) and not any(m in stripped for m in TRANSLATED_MARKERS[category]):
                    findings.append(Finding(category=category, path=rel, line_no=line_no, text=stripped, sink=_classify_sink(stripped)))

    rows = [f.row(str(records.get(f.id, {}).get("status", "open"))) for f in findings]
    return ok({"last_run": state_data.get("last_run"), "current_candidates": len(findings), "rows": rows})
