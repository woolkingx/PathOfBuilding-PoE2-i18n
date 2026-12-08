#!/usr/bin/env python3
"""Export missing candidate msgids into small PO batch files for translation (thin CLI wrapper)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from i18n.adapters.fs import read_text, write_text
from i18n.dispatch import dispatch


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate-po", type=Path, required=True)
    parser.add_argument("--existing-po", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--language", default="zh_TW")
    parser.add_argument("--batch-size", type=int, default=200)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--filter-ui", action="store_true", help="skip obvious format strings and internal tokens")
    args = parser.parse_args()

    resp = dispatch(
        "i18n.catalog.batch.export_batches",
        {
            "domain": "ui",
            "po_text": read_text(args.candidate_po),
            "existing_po_text": read_text(args.existing_po) if args.existing_po.exists() else "",
            "mode": "diff_missing",
            "language": args.language,
            "batch_size": args.batch_size,
            "filter_ui": args.filter_ui,
            "limit": args.limit,
        },
    )
    if not resp["ok"]:
        raise SystemExit(resp["error"]["message"])
    result = resp["result"]
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for batch in result["batches"]:
        write_text(args.output_dir / batch["filename"], batch["po_text"])
    print(f"exported {result['total_selected']} entries into {result['batch_count']} batches under {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
