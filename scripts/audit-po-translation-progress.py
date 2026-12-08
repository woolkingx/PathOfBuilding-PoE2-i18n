#!/usr/bin/env python3
"""Audit locale PO translation progress across zh_TW domains (thin CLI wrapper)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from i18n.adapters.formatters import format_progress_table, to_json
from i18n.adapters.fs import read_text, resolve_path, write_text
from i18n.dispatch import dispatch

DEFAULT_POS = (
    "locale/zh_TW/LC_MESSAGES/pob.po",
    "locale/zh_TW/LC_MESSAGES/items.po",
    "locale/zh_TW/LC_MESSAGES/skills.po",
    "locale/zh_TW/LC_MESSAGES/stats.po",
    "locale/zh_TW/LC_MESSAGES/passives.po",
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--po", type=Path, action="append", help="PO file to audit; defaults to zh_TW domains")
    parser.add_argument("--format", choices=("table", "json"), default="table")
    parser.add_argument("--output", type=Path, help="write JSON report to this path")
    parser.add_argument("--fail-on-empty", action="store_true")
    parser.add_argument("--fail-on-same", action="store_true")
    args = parser.parse_args()

    root = args.root.resolve()
    po_paths = [resolve_path(root, p) for p in (args.po or [Path(p) for p in DEFAULT_POS])]
    catalogs = []
    for path in po_paths:
        rel = str(path.relative_to(root)) if path.is_relative_to(root) else str(path)
        catalogs.append({"domain": path.stem, "path": rel, "po_text": read_text(path)})

    resp = dispatch("i18n.audit.progress.run", {"catalogs": catalogs})
    if not resp["ok"]:
        raise SystemExit(resp["error"]["message"])
    result = resp["result"]
    text = to_json(result) if args.format == "json" else format_progress_table(result)
    if args.output:
        write_text(resolve_path(root, args.output), to_json(result))
    if args.format == "json" or not args.output:
        print(text, end="")

    totals = result["totals"]
    if args.fail_on_empty and totals["empty"]:
        return 1
    if args.fail_on_same and totals["same"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
