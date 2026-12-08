#!/usr/bin/env python3
"""Scan PoB Lua source for remaining raw domain display sinks and manage work-queue state (thin CLI wrapper)."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from i18n.adapters.formatters import to_json
from i18n.adapters.fs import load_lua_snapshot, read_text, resolve_path, write_json, write_text
from i18n.dispatch import dispatch

SINK_WEIGHTS = {"popup": 0, "label": 1, "list": 1, "source-label": 1, "tooltip": 2, "draw": 2, "control-update": 3, "display": 4}
CATEGORY_WEIGHTS = {"item": 0, "skill": 1, "stat": 2}


def _sync_state(state: dict[str, Any], rows: list[dict[str, Any]], marks: list[str]) -> None:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    records = state.setdefault("findings", {})
    seen = {r["id"] for r in rows}
    for row in rows:
        rec = records.get(row["id"], {})
        status = rec.get("status", "open")
        if status == "resolved":
            status = "open"
        records[row["id"]] = {
            **rec,
            **row,
            "status": status,
            "first_seen": rec.get("first_seen", now),
            "last_seen": now,
            "seen_count": int(rec.get("seen_count", 0)) + 1,
        }
        row["status"] = status
    for fid, rec in records.items():
        if fid not in seen and rec.get("status") not in {"ignored", "deferred", "resolved"}:
            rec["status"] = "resolved"
            rec["resolved_at"] = now
    state["last_run"] = now
    for item in marks:
        if ":" not in item:
            raise SystemExit(f"--mark expects ID:status, got {item!r}")
        fid, status = item.split(":", 1)
        if status not in {"open", "deferred", "ignored", "resolved"}:
            raise SystemExit(f"unsupported status {status!r} for {fid}")
        if fid not in records:
            raise SystemExit(f"cannot mark unknown finding id {fid!r}; run with --update-state first")
        records[fid]["status"] = status
        records[fid]["marked_at"] = now


def _format_markdown(rows: list[dict[str, Any]], state: dict[str, Any], suggestions: int, list_ids: bool) -> str:
    def prio(r: dict[str, Any]) -> tuple[int, int, str, int]:
        return (SINK_WEIGHTS.get(r["sink"], 9), CATEGORY_WEIGHTS.get(r["category"], 9), r["path"], r["line"])

    resolved_total = sum(1 for r in state.get("findings", {}).values() if r.get("status") == "resolved")
    lines = ["# Domain Display i18n Audit", ""]
    if state.get("last_run"):
        lines.append(f"- last_run: `{state['last_run']}`")
    lines.extend([f"- current_candidates: `{len(rows)}`", f"- resolved_total: `{resolved_total}`", ""])
    if not rows:
        lines.extend(["No candidates found.", ""])
        return "\n".join(lines)
    active = sorted([r for r in rows if r["status"] not in {"ignored", "deferred"}], key=prio)
    if active and suggestions > 0:
        lines.extend(["## Suggested Next Work", ""])
        for r in active[:suggestions]:
            lines.extend([f"- `{r['id']}` `{r['category']}` `{r['sink']}` {r['path']}:{r['line']}", f"  - line: `{r['text']}`"])
        lines.append("")
    if list_ids:
        lines.extend(["## IDs", ""])
        for r in sorted(rows, key=prio):
            lines.append(f"- `{r['id']}` {r['status']} {r['category']} {r['path']}:{r['line']}")
        lines.append("")
    lines.extend(["## All Current Candidates", ""])
    for r in sorted(rows, key=prio):
        lines.extend([f"- `{r['id']}` `{r['status']}` `{r['category']}` `{r['sink']}` {r['path']}:{r['line']}", f"  `{r['text']}`"])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--state", type=Path, default=Path("work/pob/domain-display-audit-state.json"))
    parser.add_argument("--update-state", action="store_true")
    parser.add_argument("--suggestions", type=int, default=12)
    parser.add_argument("--domain", action="append", choices=("item", "skill", "stat"))
    parser.add_argument("--status", action="append", choices=("open", "deferred", "ignored", "resolved"))
    parser.add_argument("--format", choices=("md", "json"), default="md")
    parser.add_argument("--list-ids", action="store_true")
    parser.add_argument("--mark", action="append", default=[], metavar="ID:STATUS")
    parser.add_argument("--fail-on-candidates", action="store_true")
    args = parser.parse_args()

    root = args.root.resolve()
    state_path = resolve_path(root, args.state)
    state: dict[str, Any] = json.loads(read_text(state_path)) if state_path.exists() else {"version": 1, "findings": {}}
    files = load_lua_snapshot(root, ("src/Classes", "src/Modules"))
    resp = dispatch("i18n.audit.domain_display.run", {"files": files, "state": state})
    if not resp["ok"]:
        raise SystemExit(resp["error"]["message"])
    rows: list[dict[str, Any]] = resp["result"]["rows"]
    _sync_state(state, rows, args.mark)
    if args.update_state:
        write_json(state_path, state)

    if args.domain:
        rows = [r for r in rows if r["category"] in set(args.domain)]
    if args.status:
        rows = [r for r in rows if r["status"] in set(args.status)]

    text = to_json({"rows": rows, "count": len(rows)}) if args.format == "json" else _format_markdown(rows, state, args.suggestions, args.list_ids)
    if args.output:
        write_text(resolve_path(root, args.output), text)
    print(text, end="")
    if args.fail_on_candidates and any(r["status"] == "open" for r in rows):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
