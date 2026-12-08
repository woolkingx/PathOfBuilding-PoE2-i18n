#!/usr/bin/env python3
"""Backfill empty (or identity) PO entries from one or more translation memory (TM) PO files."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from i18n.adapters.fs import read_text, write_text
from i18n.dispatch import dispatch


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=Path, required=True, help="Target PO file to backfill")
    parser.add_argument("--tm", type=Path, action="append", required=True, help="TM source PO file(s)")
    parser.add_argument("--overwrite-same", action="store_true", help="Also overwrite entries where msgstr == msgid")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    resp = dispatch(
        "i18n.catalog.store.backfill_tm",
        {
            "target_po_text": read_text(args.target),
            "tm_po_texts": [read_text(p) for p in args.tm],
            "overwrite_same": args.overwrite_same,
            "source_name": str(args.target),
        },
    )
    if not resp["ok"]:
        raise SystemExit(resp["error"]["message"])
    result = resp["result"]
    if not args.dry_run:
        write_text(args.target, result["po_text"])
    verb = "would carry over" if args.dry_run else "carried over"
    print(
        f"{verb} {result['carried_over']} entries into {args.target} "
        f"(untouched={result['untouched']}, still_empty={result['still_empty']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
