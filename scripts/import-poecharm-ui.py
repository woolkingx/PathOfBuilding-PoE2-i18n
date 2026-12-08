#!/usr/bin/env python3
"""Build a reviewable PO catalog from PoeCharm UI CSV translations (thin CLI wrapper)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from i18n.adapters.csv_io import read_poecharm_ui_csvs
from i18n.adapters.fs import read_text, write_text
from i18n.dispatch import dispatch

UI_FILES = (
    "GUI.csv",
    "Main.csv",
    "Build.csv",
    "BuildListControl.csv",
    "TreeTab.csv",
    "SkillsTab.csv",
    "ItemsTab.csv",
    "ItemListControl.csv",
    "ItemSetListControl.csv",
    "ItemDBControl.csv",
    "ConfigTab.csv",
    "ConfigOptions.csv",
    "CalcsTab.csv",
    "CalcSections.csv",
    "CalcSetup.csv",
    "CalcOffence.csv",
    "CalcDefence.csv",
    "CalcBreakdown.csv",
    "CompareTab.csv",
    "ImportTab.csv",
    "NotesTab.csv",
    "PartyTab.csv",
    "PowerReportListControl.csv",
    "PassiveTreeView.csv",
    "SharedItemListControl.csv",
    "SharedItemSetListControl.csv",
    "ExtBuildListControl.csv",
    "PoBArchivesProvider.csv",
    "Help.csv",
    "TradeQuery.csv",
    "Unsorted.csv",
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--poecharm-root", type=Path, default=Path("../poecharm2"))
    parser.add_argument("--candidate-po", type=Path, default=Path("work/pob/ui-msgids-candidates.po"))
    parser.add_argument("--source-locale", default="zh-rCN")
    parser.add_argument("--language", default="zh_CN")
    parser.add_argument("--output-po", type=Path, default=Path("locale/zh_CN/LC_MESSAGES/pob.po"))
    args = parser.parse_args()

    csv_map = read_poecharm_ui_csvs(args.poecharm_root, args.source_locale, UI_FILES)
    resp = dispatch(
        "i18n.catalog.poecharm.build_ui_po_from_csv",
        {
            "candidate_po_text": read_text(args.candidate_po),
            "csv_map": csv_map,
            "language": args.language,
        },
    )
    if not resp["ok"]:
        raise SystemExit(resp["error"]["message"])
    result = resp["result"]
    write_text(args.output_po, result["po_text"])
    print(f"matched {result['translated']} of {result['total']} UI candidates into {args.output_po}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
