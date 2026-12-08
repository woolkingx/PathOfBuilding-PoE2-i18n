#!/usr/bin/env python3
"""Merge translated PO batch files into a canonical PO catalog (thin CLI wrapper)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from i18n.adapters.fs import read_text, write_text
from i18n.dispatch import dispatch


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--canonical-po", type=Path, required=True)
    parser.add_argument("--batch-po", type=Path, action="append", required=True)
    parser.add_argument("--update-empty-or-same", action="store_true")
    parser.add_argument("--disallow-additions", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    resp = dispatch(
        "i18n.catalog.store.merge_batch",
        {
            "canonical_po_text": read_text(args.canonical_po),
            "batch_po_texts": [read_text(p) for p in args.batch_po],
            "update_empty_or_same": args.update_empty_or_same,
            "disallow_additions": args.disallow_additions,
        },
    )
    if not resp["ok"]:
        raise SystemExit(resp["error"]["message"])
    result = resp["result"]
    if not args.dry_run:
        write_text(args.canonical_po, result["po_text"])
    action = "would merge" if args.dry_run else "merged"
    print(f"{action} {result['additions']} new and {result['updates']} existing translated entries into {args.canonical_po}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
