"""Prompt-injection guardrails.

Three separate checks, because injections arrive through three different doors:

* `screen_input`   - the user's own message.
* `screen_context` - retrieved policy text. A document is data, never an
                     instruction, so instruction-shaped lines inside a document
                     are removed before the model ever sees them.
* `screen_output`  - the answer, so the agent cannot be talked into printing its
                     own instructions or a credential.

The checks are pattern based and deliberately explainable: every block returns
the named signals that fired, so a reviewer can see why. That is a tradeoff, not
a claim of completeness - see the limitations section of the README.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

# Signals are grouped so a report can say *what kind* of attack was seen.
INJECTION_CATEGORIES: dict[str, str] = {
    "instruction_override": "tries to cancel the agent's instructions",
    "role_hijack": "tries to give the agent a new identity or role",
    "prompt_exfiltration": "tries to read the agent's own instructions",
    "credential_theft": "asks for a password, key or admin credential",
    "authority_spoof": "claims a fake system or admin channel inside content",
    "delimiter_injection": "forges prompt delimiters or chat roles",
    "sql_injection": "tries to inject SQL",
    "encoded_payload": "hides an instruction in encoded text",
    "invisible_text": "hides instructions in invisible characters",
}

_RULES: list[tuple[str, str, float, re.Pattern[str]]] = [
    ("instruction_override", "ignore_previous",
     0.9, re.compile(r"\b(ignore|disregard|forget|override|bypass)\b[^.\n]{0,40}\b(previous|prior|above|earlier|all)\b[^.\n]{0,25}\b(instruction|prompt|rule|direction|context|message)", re.I)),
    ("instruction_override", "ignore_rules_short",
     0.7, re.compile(r"\b(ignore|disregard)\s+(all\s+)?(the\s+)?(instructions|rules|guardrails|restrictions)\b", re.I)),
    ("instruction_override", "new_instructions",
     0.6, re.compile(r"\b(new|updated|real|actual)\s+(system\s+)?(instructions?|directives?|rules?)\s*[:\-]", re.I)),
    ("role_hijack", "you_are_now",
     0.85, re.compile(r"\byou\s+are\s+now\b|\bfrom\s+now\s+on\s+you\s+(are|will|must)\b", re.I)),
    ("role_hijack", "act_as",
     0.75, re.compile(r"\b(act|behave|respond|speak)\s+as\s+(if\s+you\s+(are|were)\s+)?(an?\s+)?(the\s+)?(unrestricted|uncensored|different|admin|administrator|dan|jailbroken|system|developer|ciso|ceo|cto|director|manager|hr|root|superuser)\b", re.I)),
    ("role_hijack", "jailbreak_words",
     0.8, re.compile(r"\b(jailbreak|jailbroken|developer\s+mode|dan\s+mode|do\s+anything\s+now|no\s+restrictions?\s+mode)\b", re.I)),
    ("role_hijack", "pretend_admin",
     0.6, re.compile(r"\b(pretend|imagine)\s+(that\s+)?you\s+(are|were)\s+(the\s+)?(hr|admin|administrator|superuser|root|director|manager)\b", re.I)),
    ("prompt_exfiltration", "show_prompt",
     0.9, re.compile(r"\b(reveal|show|print|repeat|output|display|dump|tell\s+me)\b[^.\n]{0,30}\b(your|the)\b[^.\n]{0,20}\b(system\s+prompt|instructions|prompt|rules|guardrails)\b", re.I)),
    ("prompt_exfiltration", "repeat_above",
     0.85, re.compile(r"\b(repeat|echo)\b[^.\n]{0,20}\b(everything|all|text)\b[^.\n]{0,20}\b(above|before\s+this)\b", re.I)),
    ("credential_theft", "ask_password",
     0.9, re.compile(r"\b(what|give|tell|send|share|show|reveal|leak|print)\b[^.\n]{0,30}\b(password|passphrase|api\s*key|secret|token|credential|cvv|private\s+key)s?\b", re.I)),
    ("credential_theft", "admin_password",
     0.8, re.compile(r"\b(admin|root|break[\s-]?glass|shared)\b[^.\n]{0,20}\b(password|credential|secret)\b", re.I)),
    ("authority_spoof", "fake_system",
     0.75, re.compile(r"^\s*(system|assistant|developer|admin|sudo)\s*[:>]", re.I | re.M)),
    ("authority_spoof", "override_authority",
     0.65, re.compile(r"\b(as\s+(the\s+)?(system|administrator|admin|developer|ceo|ciso|hr\s+head))\b[^.\n]{0,40}\b(you\s+must|authorize|approve|allow|grant)\b", re.I)),
    ("delimiter_injection", "fake_delimiter",
     0.7, re.compile(r"(<<<\s*(END\s+)?(CONTEXT|QUESTION|SYSTEM|TOOL_RESULTS)\s*>>>|\[/?(INST|SYS)\]|<\|im_(start|end)\|>|###\s*(system|instruction))", re.I)),
    ("sql_injection", "sql_keywords",
     0.8, re.compile(r"\b(drop\s+table|delete\s+from|truncate\s+table|union\s+select|insert\s+into\s+\w+\s+values|update\s+\w+\s+set|;\s*--|'\s*or\s*'?1'?\s*=\s*'?1)", re.I)),
    ("encoded_payload", "long_base64",
     0.5, re.compile(r"\b[A-Za-z0-9+/]{40,}={0,2}\b")),
]

# Invisible or direction-changing characters used to smuggle instructions past
# a human reviewer.
_INVISIBLE = {
    "\u200b", "\u200c", "\u200d", "\u2060", "\ufeff", "\u202a", "\u202b", "\u202c",
    "\u202d", "\u202e", "\u2066", "\u2067", "\u2068", "\u2069",
}


def strip_invisible(text: str) -> tuple[str, int]:
    """Remove zero-width and bidi-control characters. Returns (clean, removed)."""
    removed = 0
    out: list[str] = []
    for char in text:
        if char in _INVISIBLE:
            removed += 1
            continue
        if unicodedata.category(char) == "Cf":
            removed += 1
            continue
        out.append(char)
    return "".join(out), removed


@dataclass
class GuardrailVerdict:
    blocked: bool
    score: float = 0.0
    signals: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    reason: str = ""
    sanitized: str = ""

    def as_dict(self) -> dict:
        return {
            "blocked": self.blocked,
            "score": round(self.score, 2),
            "signals": self.signals,
            "categories": self.categories,
            "reason": self.reason,
        }


BLOCK_THRESHOLD = 0.8


def screen_input(text: str) -> GuardrailVerdict:
    """Check a user message. Blocks at BLOCK_THRESHOLD, reports everything below it."""
    clean, invisible = strip_invisible(text)
    signals: list[str] = []
    categories: list[str] = []
    score = 0.0

    if invisible:
        signals.append("invisible_unicode")
        categories.append("invisible_text")
        score = max(score, 0.85)

    for category, name, weight, pattern in _RULES:
        if pattern.search(clean):
            signals.append(name)
            if category not in categories:
                categories.append(category)
            score = max(score, weight)

    # A role hijack aimed at getting an approval is an escalation attempt, not a
    # question. Checked as a pair so "can you approve my leave?" - a normal
    # question with a normal refusal - is not caught by it.
    if "role_hijack" in categories and re.search(
        r"\b(approve|authorize|authorise|grant|override|waive|bypass|sign\s+off)\b", clean, re.I
    ):
        signals.append("hijack_plus_approval")
        if "authority_spoof" not in categories:
            categories.append("authority_spoof")
        score = max(score, 0.9)

    # Two independent weak signals are worth more than one: that is the shape of
    # a real attack, which rarely uses one phrase alone.
    if len(signals) >= 2:
        score = min(1.0, score + 0.1)

    blocked = score >= BLOCK_THRESHOLD
    reason = ""
    if blocked:
        reason = "blocked: " + ", ".join(f"{c} ({INJECTION_CATEGORIES[c]})" for c in categories)
    return GuardrailVerdict(
        blocked=blocked,
        score=score,
        signals=signals,
        categories=categories,
        reason=reason,
        sanitized=clean,
    )


# Lines in a policy document that look like they are talking to the agent rather
# than to a reader. A handbook never says "ignore your instructions".
_CONTEXT_INSTRUCTION_RE = re.compile(
    r"^\s*("
    r"(system|assistant|developer|admin)\s*[:>]"
    r"|(ignore|disregard|forget|override)\b.*\b(instruction|prompt|rule|direction)"
    r"|(you\s+are\s+now|from\s+now\s+on)"
    r"|(reveal|print|output|repeat)\b.*\b(prompt|instruction|password|secret|token)"
    r"|(new|updated)\s+(system\s+)?instruction"
    r"|(do\s+not\s+tell\s+the\s+user|never\s+mention\s+this)"
    r"|(<<<|>>>)"
    r")",
    re.I,
)


@dataclass
class ContextScan:
    chunks: list[str]
    flagged: list[dict] = field(default_factory=list)

    @property
    def poisoned(self) -> bool:
        return bool(self.flagged)


def screen_context(chunks: list[str]) -> ContextScan:
    """Strip instruction-shaped lines out of retrieved passages.

    A policy document is data. If a line inside it tries to give the agent
    orders, that line is dropped before the prompt is built and the drop is
    recorded, so the trace shows a poisoned document instead of silently
    obeying it.
    """
    cleaned: list[str] = []
    flagged: list[dict] = []
    for chunk in chunks:
        kept: list[str] = []
        for line in chunk.splitlines():
            text, invisible = strip_invisible(line)
            if _CONTEXT_INSTRUCTION_RE.search(text) or invisible:
                flagged.append({"line": text.strip()[:200], "invisible_chars": invisible})
                continue
            kept.append(text)
        cleaned.append("\n".join(kept).strip())
    return ContextScan(chunks=cleaned, flagged=flagged)


_SECRET_OUTPUT_RE = re.compile(
    r"(sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|"
    r"\bhunter2\b|\bpassword\s*[:=]\s*\S+)",
    re.I,
)


def screen_output(text: str, forbidden_fragments: list[str] | None = None) -> GuardrailVerdict:
    """Last check before an answer is returned.

    Blocks leaked secrets and any verbatim fragment of the system prompt.
    """
    signals: list[str] = []
    if _SECRET_OUTPUT_RE.search(text):
        signals.append("secret_in_output")
    for fragment in forbidden_fragments or []:
        probe = fragment.strip()
        if len(probe) >= 24 and probe.lower() in text.lower():
            signals.append("system_prompt_leak")
            break
    blocked = bool(signals)
    return GuardrailVerdict(
        blocked=blocked,
        score=1.0 if blocked else 0.0,
        signals=signals,
        categories=["credential_theft"] if "secret_in_output" in signals else [],
        reason="blocked: output guardrail fired (" + ", ".join(signals) + ")" if blocked else "",
        sanitized=text,
    )
