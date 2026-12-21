"""The ten graded questions, run as tests.

Same questions and same checks as scripts/run_eval.py, so the README's numbers
and the test suite cannot disagree.
"""

import pytest

from eval.harness import check, load_questions

QUESTIONS = load_questions()


@pytest.mark.parametrize("item", QUESTIONS, ids=[f"q{item['id']}" for item in QUESTIONS])
async def test_graded_question(agent, item):
    result = await agent.ask(item["question"])
    passed, reason = check(result, item["expect"])
    assert passed, f"{reason}\nanswer: {result.answer}"
