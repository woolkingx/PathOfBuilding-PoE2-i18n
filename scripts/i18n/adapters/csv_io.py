"""CSV IO adapter for PoeCharm imports (`i18n.adapters.csv_io`)."""

from __future__ import annotations

import csv
from pathlib import Path

from i18n.catalog.poecharm import CsvTranslation


def read_csv_translations(paths: list[Path]) -> list[CsvTranslation]:
    translations: list[CsvTranslation] = []
    for path in paths:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle)
            for row in reader:
                if len(row) < 2:
                    continue
                source = row[0].strip()
                target = row[1].strip()
                if not source or not target or source == target:
                    continue
                translations.append(CsvTranslation(source=source, target=target, origin=path.name))
    return translations


def read_poecharm_ui_csvs(root: Path, locale: str, ui_files: tuple[str, ...]) -> dict[str, tuple[str, str]]:
    translations: dict[str, tuple[str, str]] = {}
    base = root / "Data" / "Translate" / locale
    for file_name in ui_files:
        path = base / file_name
        if not path.exists():
            continue
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            for row in csv.reader(handle):
                if len(row) < 2:
                    continue
                msgid = row[0].strip()
                msgstr = row[1].strip()
                if msgid and msgstr:
                    translations.setdefault(msgid, (msgstr, file_name))
    return translations
