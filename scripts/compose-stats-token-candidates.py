#!/usr/bin/env python3
"""Compose empty/placeholder zh_TW stats PO candidates from translated token.po entries (thin CLI wrapper)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from i18n.adapters.fs import read_text, resolve_path, write_json, write_text
from i18n.dispatch import dispatch


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--stats-po", type=Path, default=Path("locale/zh_TW/LC_MESSAGES/stats.po"))
    parser.add_argument("--token-po", type=Path, default=Path("work/pob/stats-ast/token.po"))
    parser.add_argument("--po-output", type=Path, default=Path("work/pob/stats-ast/token-render-empty-aware.po"))
    parser.add_argument("--json-output", type=Path, default=Path("work/pob/stats-ast/token-render-empty-aware.json"))
    parser.add_argument("--limit", type=int)
    parser.add_argument("--allow-partial", action="store_true")
    parser.add_argument("--allow-single-word-only", action="store_true")
    parser.add_argument("--only-structured", action="store_true")
    args = parser.parse_args()

    root = args.root.resolve()
    resp = dispatch(
        "i18n.stats.composer.compose",
        {
            "stats_po_text": read_text(resolve_path(root, args.stats_po)),
            "token_po_text": read_text(resolve_path(root, args.token_po)),
            "mode": "empty_or_same",
            "limit": args.limit,
            "allow_partial": args.allow_partial,
            "require_phrase": not args.allow_single_word_only,
            "only_structured": args.only_structured,
        },
    )
    if not resp["ok"]:
        raise SystemExit(resp["error"]["message"])
    result = resp["result"]
    report = result["report"]
    po_out = resolve_path(root, args.po_output)
    json_out = resolve_path(root, args.json_output)
    write_text(po_out, result["po_text"])
    write_json(json_out, report)
    print(f"token_translations={report['token_translation_count']} candidates={report['candidate_count']} skipped={report['skipped']}")
    print(f"wrote {po_out}")
    print(f"wrote {json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
