"""Filesystem IO adapter (`i18n.adapters.fs`)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def resolve_path(root: Path, target: Path) -> Path:
    return target if target.is_absolute() else root / target


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def write_json(path: Path, data: Any) -> None:
    write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def load_lua_snapshot(root: Path, rel_dirs: tuple[str, ...]) -> dict[str, str]:
    files: dict[str, str] = {}
    for rel_dir in rel_dirs:
        base = root / rel_dir
        if base.is_file():
            files[base.relative_to(root).as_posix()] = base.read_text(encoding="utf-8", errors="replace")
            continue
        if not base.exists():
            continue
        for path in sorted(base.rglob("*.lua")):
            if path.is_file():
                files[path.relative_to(root).as_posix()] = path.read_text(encoding="utf-8", errors="replace")
    return files
