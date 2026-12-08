"""Canonical placeholder, color escape, and token extraction (`i18n.codec.tokens`)."""

from __future__ import annotations

import re
from collections import Counter

PLACEHOLDER_RE = re.compile(r"\{[^{}]+\}|%\.[0-9]+f|%[0-9]+\$[sdif]|%[sdif]")
COLOR_RE = re.compile(r"\^(?:x[0-9A-Fa-f]{6}|.)")


def extract_placeholders(text: str) -> list[str]:
    return PLACEHOLDER_RE.findall(text)


def extract_colors(text: str) -> list[str]:
    return COLOR_RE.findall(text)


def placeholder_counter(text: str) -> Counter[str]:
    return Counter(PLACEHOLDER_RE.findall(text))


def color_counter(text: str) -> Counter[str]:
    return Counter(COLOR_RE.findall(text))
