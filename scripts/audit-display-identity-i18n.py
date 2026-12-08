#!/usr/bin/env python3
"""Audit PoB identity labels (classes/slots) and raw domain display sinks (thin CLI wrapper)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from i18n.adapters.formatters import format_display_identity_md, to_json
from i18n.adapters.fs import load_lua_snapshot, read_text, resolve_path, write_text
from i18n.dispatch import dispatch

SINK_FILES = (
    "src/Classes/BuildListControl.lua",
    "src/Classes/ImportTab.lua",
    "src/Classes/ItemsTab.lua",
    "src/Classes/CompareTab.lua",
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--po", type=Path, default=Path("locale/zh_TW/LC_MESSAGES/pob.po"))
    parser.add_argument("--tree", type=Path, default=Path("src/TreeData/0_5/tree.lua"))
    parser.add_argument("--output", type=Path, default=Path("work/pob/display-identity-audit.md"))
    parser.add_argument("--format", choices=("md", "json"), default="md")
    parser.add_argument("--no-sinks", action="store_true")
    parser.add_argument("--fail-on-open", action="store_true")
    args = parser.parse_args()

    root = args.root.resolve()
    tree_path = resolve_path(root, args.tree)
    tree_rel = str(tree_path.relative_to(root)) if tree_path.is_relative_to(root) else str(args.tree)
    sink_files = load_lua_snapshot(root, SINK_FILES) if not args.no_sinks else {}
    resp = dispatch(
        "i18n.audit.display_identity.run",
        {
            "tree_text": read_text(tree_path),
            "tree_path": tree_rel,
            "po_text": read_text(resolve_path(root, args.po)),
            "sink_files": sink_files,
            "include_sinks": not args.no_sinks,
        },
    )
    if not resp["ok"]:
        raise SystemExit(resp["error"]["message"])
    result = resp["result"]
    text = to_json(result) if args.format == "json" else format_display_identity_md(result)
    output = resolve_path(root, args.output)
    write_text(output, text)
    print(f"wrote {result['open_count']} display-identity findings to {output} status={result['by_status']} category={result['by_category']}")
    if args.fail_on_open and result["open_count"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
