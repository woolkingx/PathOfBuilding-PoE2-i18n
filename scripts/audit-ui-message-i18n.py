#!/usr/bin/env python3
"""Audit PoB static UI labels, messages, ConfigOptions, and CalcSections coverage (thin CLI wrapper)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from i18n.adapters.formatters import format_ui_message_md, format_ui_message_po, to_json
from i18n.adapters.fs import load_lua_snapshot, read_text, resolve_path, write_text
from i18n.dispatch import dispatch


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--existing-po", type=Path, default=Path("locale/zh_TW/LC_MESSAGES/pob.po"))
    parser.add_argument("--output", type=Path, default=Path("work/pob/ui-message-audit.md"))
    parser.add_argument("--format", choices=("md", "json", "po"), default="md")
    parser.add_argument("--surface", action="append", help="only include the named surface; can be repeated")
    parser.add_argument("--domain", action="append", choices=("ui", "domain-review"), help="only include the named domain; can be repeated")
    parser.add_argument("--status", action="append", choices=("missing", "empty", "same"), help="only include the named PO status; can be repeated")
    parser.add_argument("--fail-on-open", action="store_true")
    args = parser.parse_args()

    root = args.root.resolve()
    files = load_lua_snapshot(root, ("src/Classes", "src/Modules"))
    po_path = resolve_path(root, args.existing_po)
    resp = dispatch(
        "i18n.audit.ui_message.run",
        {
            "files": files,
            "po_text": read_text(po_path),
            "surfaces": args.surface or [],
            "domains": args.domain or [],
            "statuses": args.status or [],
        },
    )
    if not resp["ok"]:
        raise SystemExit(resp["error"]["message"])
    result = resp["result"]
    if args.format == "json":
        text = to_json(result)
    elif args.format == "po":
        text = format_ui_message_po(result)
    else:
        text = format_ui_message_md(result)
    output = resolve_path(root, args.output)
    write_text(output, text)
    print(
        f"wrote {result['open_count']} UI/message findings to {output} "
        f"status={result['by_status']} surface={result['by_surface']} domain={result['by_domain']}"
    )
    if args.fail_on_open and result["open_count"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
