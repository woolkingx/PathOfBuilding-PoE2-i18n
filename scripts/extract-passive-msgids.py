#!/usr/bin/env python3
"""Extract passive tree display names into a review/translation PO catalog (thin CLI wrapper)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from i18n.adapters.fs import load_lua_snapshot, read_text, resolve_path, write_text
from i18n.catalog.store import append_missing_entries
from i18n.dispatch import dispatch


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--output", type=Path, default=Path("work/pob/passive-msgids.po"))
    parser.add_argument("--append-missing-to", type=Path)
    args = parser.parse_args()

    root = args.root.resolve()
    files = load_lua_snapshot(root, ("src/TreeData",))
    resp = dispatch("i18n.extractor.passives.extract", {"files": files, "language": "zh_TW"})
    if not resp["ok"]:
        raise SystemExit(resp["error"]["message"])
    result = resp["result"]
    output = resolve_path(root, args.output)
    write_text(output, result["po_text"])
    print(f"wrote {result['count']} passive msgids to {output}")

    if args.append_missing_to:
        append_target = resolve_path(root, args.append_missing_to)
        existing = read_text(append_target) if append_target.exists() else ""
        updated, appended = append_missing_entries(
            existing,
            result["msgids"],
            source_comment="passive display name extracted by scripts/extract-passive-msgids.py",
            source_name=str(append_target),
        )
        if appended:
            write_text(append_target, updated)
        print(f"appended {appended} missing passive msgids to {append_target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
