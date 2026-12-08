#!/usr/bin/env python3
"""Deterministic AST architecture & IO-boundary gate for scripts/i18n."""

from __future__ import annotations

import argparse
import ast
import json
from dataclasses import dataclass
from pathlib import Path

LAYER_ALLOWED_I18N_IMPORTS: dict[str, set[str]] = {
    "contracts": set(),
    "codec": {"contracts"},
    "catalog": {"contracts", "codec"},
    "extractor": {"contracts", "codec"},
    "stats": {"contracts", "codec", "catalog"},
    "audit": {"contracts", "codec", "catalog"},
    "dispatch": {"contracts", "codec", "catalog", "extractor", "stats", "audit"},
    "adapters": {"contracts", "codec", "catalog", "extractor", "stats", "audit", "dispatch"},
}

DOMAIN_LAYERS = {"contracts", "codec", "catalog", "extractor", "stats", "audit", "dispatch"}

FORBIDDEN_DOMAIN_STDLIB = {
    "os",
    "io",
    "pathlib",
    "glob",
    "shutil",
    "subprocess",
    "argparse",
    "csv",
    "importlib",
}
FORBIDDEN_DOMAIN_CALLS = {"open", "print", "Path", "chdir", "system", "eval", "exec"}
FORBIDDEN_DOMAIN_ATTRS = {
    "read_text",
    "write_text",
    "read_bytes",
    "write_bytes",
    "open",
    "mkdir",
    "glob",
    "rglob",
    "unlink",
    "chdir",
}
FORBIDDEN_WRAPPER_DEFS = {
    "po_quote",
    "po_unquote",
    "lua_quote",
    "lua_unquote",
    "decode_lua_string",
    "read_po_entries",
    "parse_po",
    "PoCatalog",
    "PoReader",
    "PoEntry",
}
PROTECTED_AUDIT_FORBIDDEN_IMPORTS = {"extractor", "stats", "adapters"}


@dataclass(frozen=True)
class ArchViolation:
    rule: str
    file: str
    line: int
    detail: str

    def as_dict(self) -> dict[str, object]:
        return {
            "rule": self.rule,
            "file": self.file,
            "line": self.line,
            "detail": self.detail,
        }


def classify_layer(rel_path: Path) -> str:
    parts = rel_path.parts
    if len(parts) >= 2 and parts[0] == "i18n":
        stem = Path(parts[1]).stem
        if stem == "__init__":
            return "root"
        return stem
    return "wrapper"


def resolve_i18n_imports(tree: ast.AST, rel_path: Path | None = None) -> list[tuple[int, str, str]]:
    imports: list[tuple[int, str, str]] = []
    pkg_parts = list(rel_path.parent.parts) if rel_path else []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append((node.lineno, alias.name, ""))
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if node.level and pkg_parts:
                up = node.level - 1
                base_parts = pkg_parts[: len(pkg_parts) - up] if up <= len(pkg_parts) else []
                mod = ".".join(base_parts + ([mod] if mod else []))
            if mod:
                imports.append((node.lineno, mod, ",".join(a.name for a in node.names)))
    return imports


def check_file(path: Path, scripts_dir: Path) -> list[ArchViolation]:
    rel = path.relative_to(scripts_dir)
    rel_str = rel.as_posix()
    layer = classify_layer(rel)
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=rel_str)
    violations: list[ArchViolation] = []

    for lineno, module, imported_names in resolve_i18n_imports(tree, rel_path=rel):
        top = module.split(".")[0]
        if layer in DOMAIN_LAYERS and top in FORBIDDEN_DOMAIN_STDLIB:
            violations.append(
                ArchViolation("domain-io-import", rel_str, lineno, f"layer '{layer}' cannot import '{module}'")
            )
        if layer == "contracts" and module == "pathlib":
            violations.append(
                ArchViolation("contracts-pathlib", rel_str, lineno, "contracts cannot import pathlib")
            )
        if top == "i18n":
            parts = module.split(".")
            target_layer = parts[1] if len(parts) > 1 else "root"
            if layer in LAYER_ALLOWED_I18N_IMPORTS:
                allowed = LAYER_ALLOWED_I18N_IMPORTS[layer] | {layer}
                if target_layer not in allowed and target_layer != "root":
                    violations.append(
                        ArchViolation(
                            "layer-import-matrix",
                            rel_str,
                            lineno,
                            f"layer '{layer}' cannot import 'i18n.{target_layer}'",
                        )
                    )
            if layer == "audit" and target_layer in PROTECTED_AUDIT_FORBIDDEN_IMPORTS:
                violations.append(
                    ArchViolation(
                        "protected-audit-import",
                        rel_str,
                        lineno,
                        f"protected audit layer cannot import '{module}'",
                    )
                )
            if layer == "audit" and module == "i18n.catalog.batch" and "validate_batch" not in imported_names:
                violations.append(
                    ArchViolation(
                        "protected-audit-import",
                        rel_str,
                        lineno,
                        "audit cannot import non-gate catalog.batch helpers",
                    )
                )
            if layer == "audit" and module in {"i18n.catalog.compiler", "i18n.catalog.poecharm"}:
                violations.append(
                    ArchViolation(
                        "protected-audit-import",
                        rel_str,
                        lineno,
                        f"audit cannot import '{module}'",
                    )
                )

    if layer in DOMAIN_LAYERS:
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_DOMAIN_CALLS:
                    violations.append(
                        ArchViolation(
                            "domain-io-call",
                            rel_str,
                            node.lineno,
                            f"forbidden call '{node.func.id}()' in domain layer '{layer}'",
                        )
                    )
                elif isinstance(node.func, ast.Attribute) and node.func.attr in FORBIDDEN_DOMAIN_ATTRS:
                    violations.append(
                        ArchViolation(
                            "domain-io-attr",
                            rel_str,
                            node.lineno,
                            f"forbidden IO attribute '.{node.func.attr}()' in domain layer '{layer}'",
                        )
                    )

    if layer == "wrapper" and rel.name != "check-i18n-arch.py":
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in FORBIDDEN_WRAPPER_DEFS:
                violations.append(
                    ArchViolation(
                        "wrapper-dedup",
                        rel_str,
                        node.lineno,
                        f"wrapper defines duplicated helper/class '{node.name}'; use scripts/i18n",
                    )
                )

    return violations


def run_check(scripts_dir: Path) -> list[ArchViolation]:
    violations: list[ArchViolation] = []
    for path in sorted(scripts_dir.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        violations.extend(check_file(path, scripts_dir))
    return violations


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scripts-dir", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args()

    scripts_dir = args.scripts_dir.resolve()
    violations = run_check(scripts_dir)
    if args.format == "json":
        print(
            json.dumps(
                {"open": len(violations), "violations": [v.as_dict() for v in violations]},
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        if not violations:
            print("i18n scripts architecture gate: PASS")
        else:
            print(f"i18n scripts architecture gate: FAIL ({len(violations)} violations)")
            for v in violations:
                print(f"- {v.rule}: {v.file}:{v.line}: {v.detail}")
    return 1 if violations else 0


if __name__ == "__main__":
    raise SystemExit(main())
