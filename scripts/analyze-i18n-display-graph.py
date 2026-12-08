#!/usr/bin/env python3
"""Build a static call-graph and risk report for PoB DropDownControl i18n display strings (thin CLI wrapper)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from i18n.adapters.formatters import format_dropdown_graph_md, to_json
from i18n.adapters.fs import load_lua_snapshot, read_text, resolve_path, write_text
from i18n.dispatch import dispatch


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--po", type=Path, default=Path("locale/zh_TW/LC_MESSAGES/pob.po"))
    parser.add_argument("--format", choices=("md", "json"), default="md")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--fail-on-high", action="store_true")
    parser.add_argument("--include-common-tokens", action="store_true")
    args = parser.parse_args()

    root = args.root.resolve()
    files = load_lua_snapshot(root, ("src/Classes", "src/Modules"))
    resp = dispatch(
        "i18n.audit.dropdown_graph.run",
        {
            "files": files,
            "po_text": read_text(resolve_path(root, args.po)),
            "include_common_tokens": args.include_common_tokens,
        },
    )
    if not resp["ok"]:
        raise SystemExit(resp["error"]["message"])
    result = resp["result"]
    text = to_json(result) if args.format == "json" else format_dropdown_graph_md(result)
    if args.output:
        output = resolve_path(root, args.output)
        write_text(output, text)
        print(f"wrote dropdown i18n graph to {output}")
    else:
        print(text, end="")
    if args.fail_on_high and any(f["severity"] == "high" for f in result["findings"]):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
