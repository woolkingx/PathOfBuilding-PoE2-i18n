#!/usr/bin/env python3
"""Extract skill and gem display names from src/Data/Skills and src/Data/Gems.lua (thin CLI wrapper)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from i18n.adapters.fs import load_lua_snapshot, resolve_path, write_text
from i18n.dispatch import dispatch


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--output", type=Path, default=Path("locale/zh_TW/LC_MESSAGES/skills.po"))
    args = parser.parse_args()

    root = args.root.resolve()
    files = load_lua_snapshot(root, ("src/Data/Skills", "src/Data/Gems.lua"))
    resp = dispatch("i18n.extractor.skills.extract", {"files": files, "language": "zh_TW"})
    if not resp["ok"]:
        raise SystemExit(resp["error"]["message"])
    result = resp["result"]
    output = resolve_path(root, args.output)
    write_text(output, result["po_text"])
    print(f"wrote {result['count']} skill/gem display names to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
