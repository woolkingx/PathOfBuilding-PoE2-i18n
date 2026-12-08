#!/usr/bin/env python3
"""Compile a gettext .po translation catalog into a flat Lua table (thin CLI wrapper)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from i18n.adapters.fs import read_text, write_text
from i18n.dispatch import dispatch


def main() -> int:
    parser = argparse.ArgumentParser(description="Compile .po catalog to Lua lookup table")
    parser.add_argument("--check", action="store_true", help="verify generated Lua is current without writing")
    parser.add_argument("po_file", type=Path)
    parser.add_argument("lua_file", type=Path)
    args = parser.parse_args()

    payload = {
        "po_text": read_text(args.po_file),
        "source_name": str(args.po_file),
        "existing_lua_text": read_text(args.lua_file) if args.check and args.lua_file.exists() else None,
    }
    resp = dispatch("i18n.catalog.compiler.compile_lua", payload)
    if not resp["ok"]:
        raise SystemExit(resp["error"]["message"])
    result = resp["result"]
    if args.check:
        if not result["is_fresh"]:
            print(f"{args.lua_file} is stale; run scripts/compile-lang.py {args.po_file} {args.lua_file}", file=sys.stderr)
            return 1
        return 0
    write_text(args.lua_file, result["lua_text"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
