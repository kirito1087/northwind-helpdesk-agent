"""Redaction for text the agent logs or shows in its trace.

Employee data flows through the trace and the browser UI, so anything that looks
like a personal identifier is masked before it is stored or displayed. The model
still sees the original values it needs to answer the question.
"""

from __future__ import annotations

import re

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("card", re.compile(r"\b(?:\d[ -]?){13,19}\b")),
    ("aadhaar", re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b")),
    ("phone", re.compile(r"(?<!\d)(?:\+?\d{1,3}[\s-]?)?(?:\d{10}|\d{5}[\s-]\d{5})(?!\d)")),
    ("api_key", re.compile(r"\b(?:sk-[A-Za-z0-9]{8,}|ghp_[A-Za-z0-9]{8,}|AKIA[0-9A-Z]{12,})\b")),
]


def redact(text: str) -> tuple[str, dict[str, int]]:
    """Mask personal identifiers. Returns (redacted_text, counts_by_type)."""
    counts: dict[str, int] = {}

    def replace(kind: str):
        def _inner(match: re.Match[str]) -> str:
            counts[kind] = counts.get(kind, 0) + 1
            value = match.group(0)
            return f"[{kind}:…{value[-4:]}]"

        return _inner

    out = text
    for kind, pattern in _PATTERNS:
        out = pattern.sub(replace(kind), out)
    return out, counts
