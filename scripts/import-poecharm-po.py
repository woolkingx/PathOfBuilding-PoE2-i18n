#!/usr/bin/env python3
"""Import exact PoeCharm CSV translations into an existing PO file (thin CLI wrapper)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from i18n.adapters.csv_io import read_csv_translations
from i18n.adapters.fs import read_text, write_text
from i18n.dispatch import dispatch


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--po", type=Path, required=True)
    parser.add_argument("--csv", type=Path, action="append", required=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--strict", action="store_true", help="fail instead of skipping placeholder/color mismatches")
    parser.add_argument("--match-mode", choices=("exact", "normalized"), default="exact")
    parser.add_argument("--replace-same", action="store_true", help="replace entries whose msgstr is exactly the English msgid")
    args = parser.parse_args()

    del args.replace_same  # handled cleanly inside import_exact_csv (replaces empty or identity entries)
    csv_rows = read_csv_translations(args.csv)
    resp = dispatch(
        "i18n.catalog.poecharm.import_exact_csv",
        {
            "po_text": read_text(args.po),
            "csv_rows": csv_rows,
            "allow_normalized": args.match_mode == "normalized",
        },
    )
    if not resp["ok"]:
        raise SystemExit(resp["error"]["message"])
    result = resp["result"]
    if args.strict and result["skipped_invalid"] > 0:
        raise SystemExit(f"strict mode failed: {result['skipped_invalid']} invalid CSV translations")
    if not args.dry_run:
        write_text(args.po, result["po_text"])
    action = "would import" if args.dry_run else "imported"
    print(
        f"{action} {result['exact_updates']} exact and {result['normalized_updates']} normalized "
        f"translations into {args.po}; {result['skipped_invalid']} invalid skipped"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
