#!/usr/bin/env python3
"""Export untranslated (empty or placeholder-same) entries into PO batch files (thin CLI wrapper)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from i18n.adapters.fs import read_text, write_text
from i18n.dispatch import dispatch


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--po", type=Path, action="append", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--language", default="zh_TW")
    parser.add_argument("--batch-size", type=int, default=100)
    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)
    for po_path in args.po:
        resp = dispatch(
            "i18n.catalog.batch.export_batches",
            {
                "domain": po_path.stem,
                "po_text": read_text(po_path),
                "mode": "empty_or_same",
                "language": args.language,
                "batch_size": args.batch_size,
            },
        )
        if not resp["ok"]:
            raise SystemExit(resp["error"]["message"])
        result = resp["result"]
        for batch in result["batches"]:
            write_text(args.output_dir / batch["filename"], batch["po_text"])
        print(f"exported {result['total_selected']} untranslated entries from {po_path} into {result['batch_count']} batches under {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
