#!/usr/bin/env python3
"""Token-driven stats PO extraction, merge, build, compose, and quality gate (thin CLI wrapper)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from i18n.adapters.fs import read_text, resolve_path, write_json, write_text
from i18n.dispatch import dispatch


def cmd_extract(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    resp = dispatch(
        "i18n.stats.token_ops.extract_terms",
        {
            "catalog_json": read_text(resolve_path(root, args.catalog)),
            "rules_json": read_text(resolve_path(root, args.rules)),
            "min_frequency": args.min_frequency,
            "min_votes": args.min_votes,
            "include_learned": True,
            "prefill_learned": args.prefill_learned,
            "batch_size": args.batch_size,
        },
    )
    if not resp["ok"]:
        raise SystemExit(resp["error"]["message"])
    result = resp["result"]
    write_json(resolve_path(root, args.json_output), result["json_payload"])
    write_text(resolve_path(root, args.po_output), result["po_text"])
    if args.batches_dir:
        batches_dir = resolve_path(root, args.batches_dir)
        for batch in result["batches"]:
            write_text(batches_dir / batch["filename"], batch["po_text"])
    print(f"terms={result['term_count']} classes={result['by_class']}")
    print(f"wrote {resolve_path(root, args.po_output)}")
    print(f"wrote {resolve_path(root, args.json_output)}")
    return 0


def cmd_merge_batches(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    batch_paths = sorted(p for p in root.glob(str(args.batch_glob)) if p.is_file())
    resp = dispatch(
        "i18n.stats.token_ops.merge_token_batches",
        {
            "base_po_text": read_text(resolve_path(root, args.base_token_po)),
            "batch_po_texts": [read_text(p) for p in batch_paths],
        },
    )
    if not resp["ok"]:
        raise SystemExit(resp["error"]["message"])
    result = resp["result"]
    output = resolve_path(root, args.output)
    write_text(output, result["po_text"])
    print("batches={batch_count} translations={translation_count} updated={updated_count}".format(**result["report"]))
    print(f"wrote {output}")
    return 0


def cmd_build_token_po(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    seed_path = resolve_path(root, args.seed_po) if args.seed_po else None
    overlay_path = resolve_path(root, args.overlay_po) if args.overlay_po else None
    resp = dispatch(
        "i18n.stats.token_ops.build_token_po",
        {
            "inventory_po_text": read_text(resolve_path(root, args.inventory_po)),
            "seed_po_text": read_text(seed_path) if seed_path and seed_path.exists() else "",
            "overlay_po_text": read_text(overlay_path) if overlay_path and overlay_path.exists() else "",
            "inventory_label": str(args.inventory_po),
            "seed_label": str(args.seed_po or ""),
            "overlay_label": str(args.overlay_po or ""),
        },
    )
    if not resp["ok"]:
        raise SystemExit(resp["error"]["message"])
    result = resp["result"]
    output = resolve_path(root, args.output)
    report_out = resolve_path(root, args.report_output)
    write_text(output, result["po_text"])
    write_json(report_out, result["report"])
    print(
        "inventory={inventory_count} seed_translated={seed_translated_count} "
        "overlay_translated={overlay_translated_count} overlay_added={overlay_added_count} "
        "output={output_count} translated={translated_count} empty={empty_count}".format(**result["report"])
    )
    print(f"wrote {output}")
    print(f"wrote {report_out}")
    return 0


def cmd_compose(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    resp = dispatch(
        "i18n.stats.composer.compose",
        {
            "stats_po_text": read_text(resolve_path(root, args.stats_po)),
            "token_po_text": read_text(resolve_path(root, args.token_po)),
            "mode": "identity",
            "limit": args.limit,
            "allow_partial": args.allow_partial,
            "require_phrase": not args.allow_single_word_only,
        },
    )
    if not resp["ok"]:
        raise SystemExit(resp["error"]["message"])
    result = resp["result"]
    write_text(resolve_path(root, args.po_output), result["po_text"])
    write_json(resolve_path(root, args.json_output), result["report"])
    print("token_translations={token_translation_count} candidates={candidate_count} skipped={skipped}".format(**result["report"]))
    print(f"wrote {resolve_path(root, args.po_output)}")
    print(f"wrote {resolve_path(root, args.json_output)}")
    return 0


def cmd_quality(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    input_path = resolve_path(root, args.input)
    resp = dispatch(
        "i18n.stats.quality_gate.evaluate",
        {"report_json": read_text(input_path), "input_label": str(input_path)},
    )
    if not resp["ok"]:
        raise SystemExit(resp["error"]["message"])
    result = resp["result"]
    report = result["report"]
    write_json(resolve_path(root, args.json_output), report)
    write_text(resolve_path(root, args.md_output), result["md_text"])
    if args.accepted_po_output:
        write_text(resolve_path(root, args.accepted_po_output), result["accepted_po_text"])
    print(
        "candidates={candidate_count} accepted={accepted} review={review} rejected={rejected}".format(
            candidate_count=report["candidate_count"], **report["counts"]
        )
    )
    print(f"wrote {resolve_path(root, args.json_output)}")
    print(f"wrote {resolve_path(root, args.md_output)}")
    if args.accepted_po_output:
        print(f"wrote {resolve_path(root, args.accepted_po_output)}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)

    extract = sub.add_parser("extract")
    extract.add_argument("--root", type=Path, default=Path("."))
    extract.add_argument("--catalog", type=Path, default=Path("work/pob/stats-ast/token-catalog.json"))
    extract.add_argument("--rules", type=Path, default=Path("work/pob/stats-ast/token-rules.json"))
    extract.add_argument("--po-output", type=Path, default=Path("work/pob/stats-ast/token-terms.po"))
    extract.add_argument("--json-output", type=Path, default=Path("work/pob/stats-ast/token-terms.json"))
    extract.add_argument("--batches-dir", type=Path, default=Path("work/pob/stats-ast/token-term-batches"))
    extract.add_argument("--batch-size", type=int, default=300)
    extract.add_argument("--min-frequency", type=int, default=50)
    extract.add_argument("--min-votes", type=int, default=3)
    extract.add_argument("--prefill-learned", action="store_true")
    extract.set_defaults(func=cmd_extract)

    merge_batches = sub.add_parser("merge-batches")
    merge_batches.add_argument("--root", type=Path, default=Path("."))
    merge_batches.add_argument("--base-token-po", type=Path, default=Path("work/pob/stats-ast/token-terms.po"))
    merge_batches.add_argument("--batch-glob", type=Path, default=Path("work/pob/stats-ast/token-term-batches/*.po"))
    merge_batches.add_argument("--output", type=Path, default=Path("work/pob/stats-ast/token-terms.merged.po"))
    merge_batches.set_defaults(func=cmd_merge_batches)

    build_token_po = sub.add_parser("build-token-po")
    build_token_po.add_argument("--root", type=Path, default=Path("."))
    build_token_po.add_argument("--inventory-po", type=Path, default=Path("work/pob/stats-ast/token-terms.po"))
    build_token_po.add_argument("--seed-po", type=Path, default=Path("work/pob/stats-ast/token-terms.merged.po"))
    build_token_po.add_argument("--overlay-po", type=Path, default=Path("work/pob/stats-ast/token.po"))
    build_token_po.add_argument("--output", type=Path, default=Path("work/pob/stats-ast/token.po"))
    build_token_po.add_argument("--report-output", type=Path, default=Path("work/pob/stats-ast/token-build-report.json"))
    build_token_po.set_defaults(func=cmd_build_token_po)

    compose = sub.add_parser("compose")
    compose.add_argument("--root", type=Path, default=Path("."))
    compose.add_argument("--stats-po", type=Path, default=Path("locale/zh_TW/LC_MESSAGES/stats.po"))
    compose.add_argument("--token-po", type=Path, default=Path("work/pob/stats-ast/token.po"))
    compose.add_argument("--po-output", type=Path, default=Path("work/pob/stats-ast/token-render-preview.po"))
    compose.add_argument("--json-output", type=Path, default=Path("work/pob/stats-ast/token-render-preview.json"))
    compose.add_argument("--limit", type=int)
    compose.add_argument("--allow-partial", action="store_true")
    compose.add_argument("--allow-single-word-only", action="store_true")
    compose.set_defaults(func=cmd_compose)

    quality = sub.add_parser("quality")
    quality.add_argument("--root", type=Path, default=Path("."))
    quality.add_argument("--input", type=Path, default=Path("work/pob/stats-ast/token-render-preview.json"))
    quality.add_argument("--json-output", type=Path, default=Path("work/pob/stats-ast/token-render-quality.json"))
    quality.add_argument("--md-output", type=Path, default=Path("work/pob/stats-ast/token-render-quality.md"))
    quality.add_argument("--accepted-po-output", type=Path, default=Path("work/pob/stats-ast/token-render-accepted.po"))
    quality.set_defaults(func=cmd_quality)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
