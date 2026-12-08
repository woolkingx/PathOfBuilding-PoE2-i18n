"""Canonical Lua lexical & table formatting codec (`i18n.codec.lua`)."""

from __future__ import annotations

import ast
import re

LUA_STRING_RE = re.compile(r"(['\"])(?:\\.|(?!\1).)*\1")
LUA_BLOCK_OPEN_RE = re.compile(r"\b(function|then|do|repeat)\b")
LUA_BLOCK_CLOSE_RE = re.compile(r"\b(end|until)\b")


def decode_lua_string(token: str) -> str:
    if len(token) >= 2 and token[0] == token[-1] and token[0] in ('"', "'"):
        body = token[1:-1]
        out: list[str] = []
        i = 0
        while i < len(body):
            ch = body[i]
            if ch != "\\" or i + 1 >= len(body):
                out.append(ch)
                i += 1
                continue
            nxt = body[i + 1]
            if nxt == "n":
                out.append("\n")
            elif nxt == "t":
                out.append("\t")
            elif nxt == "r":
                out.append("\r")
            elif nxt in ('"', "'", "\\"):
                out.append(nxt)
            else:
                out.append(nxt)
            i += 2
        return "".join(out)
    try:
        value = ast.literal_eval(token)
        return value if isinstance(value, str) else ""
    except (SyntaxError, ValueError):
        return ""


def lua_quote(text: str) -> str:
    escaped = (
        text.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )
    return f'"{escaped}"'


def strip_lua_comment(line: str) -> str:
    """Drop trailing `--` comments while respecting quoted string boundaries."""
    in_single = False
    in_double = False
    escape = False
    for i, ch in enumerate(line):
        if escape:
            escape = False
            continue
        if ch == "\\":
            if in_single or in_double:
                escape = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
            continue
        if ch == '"' and not in_single:
            in_double = not in_double
            continue
        if not in_single and not in_double and ch == "-" and i + 1 < len(line) and line[i + 1] == "-":
            return line[:i]
    return line


def lua_block_delta(line: str) -> int:
    stripped = strip_lua_comment(line)
    cleaned = LUA_STRING_RE.sub(" ", stripped)
    return len(LUA_BLOCK_OPEN_RE.findall(cleaned)) - len(LUA_BLOCK_CLOSE_RE.findall(cleaned))
