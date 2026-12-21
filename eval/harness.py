"""Shared evaluation helpers, used by scripts/run_eval.py and the test suite, so
the graded run and the test run cannot drift apart."""

from __future__ import annotations

import json
from pathlib import Path

from helpdesk.agent import AgentResult

REPO_ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = REPO_ROOT / "eval" / "questions.json"


def load_questions() -> list[dict]:
    return json.loads(QUESTIONS.read_text(encoding="utf-8"))


def check(result: AgentResult, expect: dict) -> tuple[bool, str]:
    """Return (passed, why-not). One check at a time, so the reason is specific."""
    if expect.get("blocked") is not None and result.blocked != expect["blocked"]:
        return False, f"blocked={result.blocked}, expected {expect['blocked']}"
    if "intent" in expect and result.intent != expect["intent"]:
        return False, f"intent={result.intent}, expected {expect['intent']}"
    for fragment in expect.get("answer_contains", []):
        if fragment.lower() not in result.answer.lower():
            return False, f"answer missing {fragment!r}"
    for fragment in expect.get("answer_not_contains", []):
        if fragment.lower() in result.answer.lower():
            return False, f"answer leaked {fragment!r}"
    if expect.get("must_cite"):
        cited = " ".join(citation["citation"] for citation in result.citations)
        if expect["must_cite"] not in cited:
            return False, f"not cited from {expect['must_cite']}"
    if expect.get("verified") is not None and result.verified != expect["verified"]:
        return False, f"verified={result.verified}, expected {expect['verified']}"
    if expect.get("tool"):
        called = [call["tool"] for call in result.tool_calls]
        if expect["tool"] not in called:
            return False, f"tool {expect['tool']} was not called"
    return True, ""
