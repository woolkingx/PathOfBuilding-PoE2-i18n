#!/usr/bin/env python3
"""Audit zh_TW display closure on static Lua UI and domain strings (thin CLI wrapper)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from i18n.adapters.formatters import format_display_closure_md, to_json
from i18n.adapters.fs import load_lua_snapshot, read_text, resolve_path, write_text
from i18n.dispatch import dispatch


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--format", choices=("json", "md"), default="md")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--fail-on-open", action="store_true")
    args = parser.parse_args()

    root = args.root.resolve()
    files = load_lua_snapshot(root, ("src/Classes", "src/Modules", "src/TreeData", "src/Data"))
    po_texts = {
        domain: read_text(root / f"locale/zh_TW/LC_MESSAGES/{domain}.po")
        for domain in ("pob", "passives", "stats")
        if (root / f"locale/zh_TW/LC_MESSAGES/{domain}.po").exists()
    }
    resp = dispatch("i18n.audit.display_closure.run", {"files": files, "po_texts": po_texts})
    if not resp["ok"]:
        raise SystemExit(resp["error"]["message"])
    result = resp["result"]
    text = to_json(result) if args.format == "json" else format_display_closure_md(result)
    if args.output:
        write_text(resolve_path(root, args.output), text)
    else:
        print(text, end="")
    if args.fail_on_open and result["open"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
