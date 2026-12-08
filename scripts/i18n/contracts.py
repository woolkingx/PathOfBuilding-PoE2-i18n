"""Pure domain contracts (Payload, Result, Error) for scripts/i18n."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ErrorInfo:
    code: str
    message: str
    context: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "context": dict(self.context),
        }


def ok(result: Any) -> dict[str, Any]:
    return {"ok": True, "result": result}


def err(code: str, message: str, **context: Any) -> dict[str, Any]:
    return {"ok": False, "error": ErrorInfo(code=code, message=message, context=context).as_dict()}


@dataclass(frozen=True)
class PoEntry:
    msgid: str
    msgstr: str
    comments: tuple[str, ...] = ()
    line_no: int = 0
    msgctxt: str = ""

    @property
    def identity(self) -> bool:
        return bool(self.msgid) and self.msgstr == self.msgid


@dataclass(frozen=True)
class PoBlock:
    header_comments: tuple[str, ...]
    msgid: str | None
    msgstr: str | None
    raw_lines: tuple[str, ...]


@dataclass(frozen=True)
class CatalogReport:
    path: str
    domain: str
    total: int
    empty: int
    same: int
    changed: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "domain": self.domain,
            "total": self.total,
            "empty": self.empty,
            "same": self.same,
            "changed": self.changed,
        }
