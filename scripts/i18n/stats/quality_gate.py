"""Pure token render quality gate (`i18n.stats.quality_gate`)."""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from typing import Any

from i18n.codec.po import po_quote
from i18n.contracts import err, ok
from i18n.stats.composer import placeholder_set

REJECT_ZH_SUBSTRINGS = {
    "到最大": "to_maximum_literal",
    "承受每秒": "per_second_tail_literal",
    "傷害每秒": "per_second_tail_literal",
    "冷卻時間使用": "context_heavy_single_token",
    "每...": "machine_translation_artifact",
    "於...時": "machine_translation_artifact",
    "有機率格擋": "machine_translation_artifact",
    "至等級": "machine_translation_artifact",
    "每能量球": "machine_translation_artifact",
    "最大每點": "machine_translation_artifact",
    "一個額外": "machine_translation_artifact",
    "被支援": "machine_translation_artifact",
    "在...": "machine_translation_artifact",
    "以...": "machine_translation_artifact",
    "承受的冰冷傷害來自擊中": "machine_translation_artifact",
    "傷害承受來自擊中": "machine_translation_artifact",
    "承受火焰傷害來自擊中": "machine_translation_artifact",
    "對定身敵人": "machine_translation_artifact",
}
CONDITION_PATTERNS = (" on hit", " while ", " when ", " if ", " with hits", " during ")
CONDITION_TAILS = ("擊中時", "命中時", "時")
CONTEXT_HEAVY_SINGLE_TOKENS = {"block", "chance", "damage", "enemies", "enemy", "grants", "hits", "minions", "resistance", "use"}


def _issue(severity: str, rule: str, detail: str) -> dict[str, str]:
    return {"severity": severity, "rule": rule, "detail": detail}


def _classify_one(candidate: dict[str, Any]) -> dict[str, Any]:
    msgid = str(candidate.get("msgid", ""))
    msgstr = str(candidate.get("msgstr", ""))
    used_tokens = [str(t) for t in candidate.get("used_tokens", [])]
    lowered = f" {msgid.lower()} "
    issues: list[dict[str, str]] = []

    if placeholder_set(msgid) != placeholder_set(msgstr):
        issues.append(_issue("reject", "placeholder_drift", "placeholder set changed"))
    if "to maximum" in lowered and "到最大" in msgstr:
        issues.append(_issue("reject", "to_maximum_literal", "`to maximum` rendered as `到最大`"))
    if "per second" in lowered and msgstr.endswith("每秒"):
        issues.append(_issue("reject", "per_second_tail_literal", "`per second` rendered as a sentence-tail literal"))
    if any(p in lowered for p in CONDITION_PATTERNS) and msgstr.endswith(CONDITION_TAILS):
        issues.append(_issue("reject", "condition_suffix_tail", "English condition phrase rendered after the object"))
    if " if " in lowered and "如果" in msgstr and not msgstr.startswith("如果"):
        issues.append(_issue("reject", "condition_suffix_tail", "`if` condition rendered after the object"))
    if " from hits" in lowered and "來自擊中" in msgstr:
        issues.append(_issue("reject", "from_hits_tail_literal", "`from Hits` rendered as a literal tail"))
    if " during " in lowered and msgstr.endswith("效果期間內"):
        issues.append(_issue("reject", "condition_suffix_tail", "`during` condition rendered as a sentence-tail literal"))
    if " while " in lowered and "雙持時" in msgstr and not msgstr.startswith("雙持時"):
        issues.append(_issue("reject", "condition_suffix_tail", "`while` condition rendered after the object"))
    if " per " in lowered and re.search(r"(格擋攻擊傷害|傷害|半徑|速度|效果|持續時間)(每個|每顆|每有一個)", msgstr):
        issues.append(_issue("reject", "per_tail_literal", "`per` phrase rendered as a sentence-tail literal"))
    if " per " in lowered and "per second" not in lowered:
        issues.append(_issue("reject", "per_unhandled", "`per` phrase requires a phrase renderer before merge"))
    if " to level of " in lowered:
        issues.append(_issue("reject", "level_phrase_unhandled", "`to Level of` phrase requires a phrase renderer before merge"))
    if " while affected by " in lowered:
        issues.append(_issue("reject", "condition_suffix_tail", "`while affected by` requires a phrase renderer before merge"))

    for zh, rule in REJECT_ZH_SUBSTRINGS.items():
        if zh in msgstr and not any(i["rule"] == rule for i in issues):
            issues.append(_issue("reject", rule, f"contains `{zh}`"))

    single_tokens = [t for t in used_tokens if " " not in t]
    heavy = [t for t in single_tokens if t in CONTEXT_HEAVY_SINGLE_TOKENS]
    if heavy:
        issues.append(_issue("review", "context_heavy_single_token", "single-token translations need phrase renderer context: " + ", ".join(sorted(set(heavy)))))
    if len(single_tokens) >= 3:
        issues.append(_issue("review", "too_many_single_tokens", "candidate relies on three or more single-token translations"))

    status = "rejected" if any(i["severity"] == "reject" for i in issues) else ("review" if issues else "accepted")
    out = dict(candidate)
    out["quality_status"] = status
    out["quality_issues"] = issues
    return out


def evaluate(payload: dict) -> dict:
    try:
        raw_report = payload["report"] if "report" in payload else json.loads(payload["report_json"])
    except (KeyError, ValueError) as exc:
        return err("INVALID_INPUT", str(exc))

    classified = [_classify_one(c) for c in raw_report.get("candidates", [])]
    counts = Counter(item["quality_status"] for item in classified)
    issue_counts = Counter(issue["rule"] for item in classified for issue in item["quality_issues"])
    examples: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in classified:
        for issue in item["quality_issues"]:
            bucket = examples[issue["rule"]]
            if len(bucket) < 5:
                bucket.append({"status": item["quality_status"], "msgid": item["msgid"], "msgstr": item["msgstr"], "detail": issue["detail"]})

    report = {
        "input": str(payload.get("input_label", "")),
        "candidate_count": len(classified),
        "counts": {"accepted": counts.get("accepted", 0), "review": counts.get("review", 0), "rejected": counts.get("rejected", 0)},
        "issue_counts": dict(issue_counts.most_common()),
        "examples": dict(examples),
        "candidates": classified,
    }
    md_lines = [
        "# Token Render Quality Report", "",
        f"- input: `{report['input']}`", f"- candidates: `{report['candidate_count']}`",
        f"- accepted: `{report['counts']['accepted']}`", f"- review: `{report['counts']['review']}`",
        f"- rejected: `{report['counts']['rejected']}`", "", "## Issue Counts", "",
    ]
    for rule, count in report["issue_counts"].items():
        md_lines.append(f"- `{rule}`: `{count}`")
    md_lines.extend(["", "## Examples", ""])
    for rule, exs in report["examples"].items():
        md_lines.append(f"### {rule}")
        md_lines.append("")
        for ex in exs:
            md_lines.append(f"- `{ex['status']}` {ex['msgid']} => {ex['msgstr']}")
            md_lines.append(f"  - {ex['detail']}")
        md_lines.append("")

    po_lines = ["# Review-only accepted token-render stats candidates.", ""]
    for item in classified:
        if item["quality_status"] != "accepted":
            continue
        po_lines.append("#. quality_status: accepted")
        po_lines.append(f"#. used_tokens: {', '.join(item.get('used_tokens', []))}")
        po_lines.append(f"msgid {po_quote(item['msgid'])}")
        po_lines.append(f"msgstr {po_quote(item['msgstr'])}")
        po_lines.append("")

    return ok({"report": report, "md_text": "\n".join(md_lines), "accepted_po_text": "\n".join(po_lines).rstrip() + "\n"})
