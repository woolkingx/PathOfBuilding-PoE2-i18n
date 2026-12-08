"""Protected display-identity i18n audit (`i18n.audit.display_identity`)."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from i18n.catalog.store import PoCatalog
from i18n.codec.po import PoSyntaxError
from i18n.contracts import err, ok

CLASS_BLOCK_START_RE = re.compile(r"^\s*classes=\{\s*$")
CLASS_BLOCK_END_RE = re.compile(r"^\s*connectionArt=\{\s*$")
NAME_RE = re.compile(r'\bname="([^"]+)"')
SLOT_LABELS = (
    "Weapon 1", "Weapon 2", "Weapon 1 Swap", "Weapon 2 Swap", "Helmet", "Body Armour",
    "Gloves", "Boots", "Amulet", "Ring 1", "Ring 2", "Ring 3", "Belt", "Charm 1",
    "Charm 2", "Charm 3", "Flask 1", "Flask 2", "Arm 1", "Arm 2", "Leg 1", "Leg 2", "Socket",
)
SINK_CHECKS = (
    ("src/Classes/BuildListControl.lua", "build-list-class-display", re.compile(r"build\.ascendClassName|build\.className"), re.compile(r"\bui\s*\(\s*rawClassName\s*\)|displayClassName"), 8),
    ("src/Classes/ImportTab.lua", "import-character-class-detail", re.compile(r"\bdetail\s*=\s*(?:string\.format|s_format|formatUI).*charClass"), re.compile(r"displayClass"), 1),
    ("src/Classes/ItemsTab.lua", "item-set-tooltip-slot-label", re.compile(r"tooltip:AddLine.*slot\.slotName"), re.compile(r"\btr\s*\(\s*slot\.label|TranslateUI"), 1),
    ("src/Classes/CompareTab.lua", "compare-slot-row-label", re.compile(r"DrawString\(.*\.\. label|drawCompactSlotRow\(drawY,\s*label\b"), re.compile(r"displayLabel"), 1),
)


@dataclass(frozen=True)
class Finding:
    category: str
    status: str
    path: str
    line: int
    msgid: str
    msgstr: str | None
    reason: str

    def row(self) -> dict[str, object]:
        return {
            "category": self.category,
            "status": self.status,
            "path": self.path,
            "line": self.line,
            "msgid": self.msgid,
            "msgstr": self.msgstr,
            "reason": self.reason,
        }


def _collect_class_labels(tree_text: str, tree_rel: str) -> list[tuple[str, str, int]]:
    labels: dict[str, tuple[str, int]] = {}
    in_classes = False
    for line_no, line in enumerate(tree_text.splitlines(), start=1):
        if CLASS_BLOCK_START_RE.match(line):
            in_classes = True
            continue
        if in_classes and CLASS_BLOCK_END_RE.match(line):
            break
        if not in_classes:
            continue
        match = NAME_RE.search(line)
        if match:
            labels.setdefault(match.group(1), (tree_rel, line_no))
    return sorted((label, path, line_no) for label, (path, line_no) in labels.items())


def run(payload: dict) -> dict:
    tree_text = payload.get("tree_text")
    tree_path = payload.get("tree_path", "src/TreeData/0_5/tree.lua")
    po_text = payload.get("po_text")
    sink_files = payload.get("sink_files", {})
    include_sinks = bool(payload.get("include_sinks", True))
    if not isinstance(tree_text, str) or not isinstance(po_text, str):
        return err("MISSING_INPUT", "payload requires 'tree_text' and 'po_text'")
    try:
        catalog = PoCatalog.from_text(po_text, source_name="pob.po")
    except PoSyntaxError as exc:
        return err("PO_SYNTAX_ERROR", str(exc))

    findings: list[Finding] = []
    for category, rows in (
        ("class-label", _collect_class_labels(tree_text, tree_path)),
        ("slot-label", [(label, "src/Classes/ItemsTab.lua", 46) for label in SLOT_LABELS]),
    ):
        for msgid, path, line_no in rows:
            status = catalog.status(msgid)
            if status == "translated":
                continue
            findings.append(
                Finding(category, status, path, line_no, msgid, catalog.entries.get(msgid), "missing display identity translation")
            )

    if include_sinks:
        for rel, reason, raw_re, translated_re, window in SINK_CHECKS:
            lines = str(sink_files.get(rel, "")).splitlines()
            for index, line in enumerate(lines):
                if not raw_re.search(line):
                    continue
                if translated_re.search("\n".join(lines[index : index + window])):
                    continue
                findings.append(Finding("raw-sink", "open", rel, index + 1, line.strip(), None, reason))

    findings = sorted(findings, key=lambda item: (item.category, item.path, item.line, item.msgid))
    return ok(
        {
            "open_count": len(findings),
            "by_status": dict(sorted(Counter(f.status for f in findings).items())),
            "by_category": dict(sorted(Counter(f.category for f in findings).items())),
            "findings": [f.row() for f in findings],
        }
    )
