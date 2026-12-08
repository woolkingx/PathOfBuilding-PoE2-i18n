#!/usr/bin/env python3
"""Validate a translated PO batch against its source batch (thin CLI wrapper)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from i18n.adapters.fs import read_text
from i18n.dispatch import dispatch


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-po", type=Path, required=True)
    parser.add_argument("--translated-po", type=Path, required=True)
    args = parser.parse_args()

    resp = dispatch(
        "i18n.catalog.batch.validate_batch",
        {
            "source_po_text": read_text(args.source_po),
            "translated_po_text": read_text(args.translated_po),
        },
    )
    if not resp["ok"]:
        raise SystemExit(resp["error"]["message"])
    result = resp["result"]
    if not result["valid"]:
        for message in result["errors"]:
            print(message)
        return 1
    print(f"validated {result['entry_count']} translated entries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
