#!/usr/bin/env python3
"""Fill empty msgstr entries in PO files with English source text as placeholders (thin CLI wrapper)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from i18n.adapters.fs import read_text, write_text
from i18n.dispatch import dispatch


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--po", type=Path, action="append", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    for po_path in args.po:
        resp = dispatch("i18n.catalog.batch.fill_placeholders", {"po_text": read_text(po_path)})
        if not resp["ok"]:
            raise SystemExit(resp["error"]["message"])
        result = resp["result"]
        if not args.dry_run and result["filled"]:
            write_text(po_path, result["po_text"])
        verb = "would fill" if args.dry_run else "filled"
        print(f"{verb} {result['filled']} empty entries in {po_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
