#!/usr/bin/env python3
"""Audit PoB CJK input, IME safety, UTF-8 text deletion, and localized search boundaries (thin CLI wrapper)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from i18n.adapters.formatters import to_json
from i18n.adapters.fs import load_lua_snapshot
from i18n.dispatch import dispatch

CHECKED_FILES = (
    "src/Modules/Lang.lua",
    "src/Modules/Main.lua",
    "src/Modules/Common.lua",
    "src/Classes/GemSelectControl.lua",
    "src/Classes/ItemDBControl.lua",
    "src/Classes/SearchHost.lua",
    "src/Classes/EditControl.lua",
    "src/Classes/PassiveTreeView.lua",
    "src/Classes/ConfigModBrowser.lua",
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="PoB worktree root")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    files = load_lua_snapshot(root, CHECKED_FILES)
    resp = dispatch("i18n.audit.input_search.run", {"files": files})
    if not resp["ok"]:
        raise SystemExit(resp["error"]["message"])
    result = resp["result"]
    if args.format == "json":
        print(to_json(result), end="")
    else:
        if not result["findings"]:
            print("i18n input/search audit: PASS (0 open findings)")
        else:
            print(f"i18n input/search audit: FAIL ({result['open']} open findings)")
            for f in result["findings"]:
                print(f"- [{f['status']}] {f['id']} ({f['file']}): {f['message']}")
    return 1 if result["findings"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
