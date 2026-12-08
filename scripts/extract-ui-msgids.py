#!/usr/bin/env python3
"""Extract untranslated PoB UI strings from src/Classes and src/Modules (thin CLI wrapper)."""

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
    parser.add_argument("--existing-po", type=Path, default=Path("locale/zh_TW/LC_MESSAGES/pob.po"))
    parser.add_argument("--output", type=Path, default=Path("work/pob/ui-msgids-candidates.po"))
    parser.add_argument("--include-tooltips", action="store_true", help="also scan Tooltip:AddLine display strings for review")
    parser.add_argument("--include-config-options", action="store_true", help="also scan ConfigOptions.lua field values rendered by ConfigTab")
    parser.add_argument("--append-missing-to", type=Path, help="append missing msgids to an existing PO while preserving translations")
    args = parser.parse_args()

    root = args.root.resolve()
    existing_po = resolve_path(root, args.existing_po)
    files = load_lua_snapshot(root, ("src/Classes", "src/Modules"))
    resp = dispatch(
        "i18n.extractor.ui.extract",
        {
            "files": files,
            "known_po_text": read_text(existing_po) if existing_po.exists() else "",
            "include_tooltips": args.include_tooltips,
            "include_config_options": args.include_config_options,
        },
    )
    if not resp["ok"]:
        raise SystemExit(resp["error"]["message"])
    result = resp["result"]
    output = resolve_path(root, args.output)
    write_text(output, result["po_text"])
    print(f"wrote {result['count']} candidate msgids to {output}")

    if args.append_missing_to:
        append_target = resolve_path(root, args.append_missing_to)
        existing = read_text(append_target) if append_target.exists() else ""
        updated, appended = append_missing_entries(
            existing,
            result["msgids"],
            source_comment="UI msgid extracted by scripts/extract-ui-msgids.py",
            source_name=str(append_target),
            refs_by_msgid=result["candidates"],
        )
        if appended:
            write_text(append_target, updated)
        print(f"appended {appended} missing msgids to {append_target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
