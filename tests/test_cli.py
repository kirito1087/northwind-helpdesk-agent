"""The text interface: the same agent, with no browser and no voice.

cli.py is what runs on a machine with no browser, and it is the first thing the
README's quickstart tells you to try, yet it had no tests. These go through
main(), so the argparse wiring, the rendering a person actually reads, the
one-shot path and the interactive loop are all covered.
"""

import json

import pytest

from helpdesk import cli
from helpdesk.agent import AgentResult

LEAVE_QUESTION = "How many days of paid annual leave do I get?"


def make_result(**overrides) -> AgentResult:
    values = dict(
        question=LEAVE_QUESTION,
        answer="You get 24 days of paid annual leave [1].",
        intent="policy",
        citations=[{
            "doc": "leave-and-time-off.md",
            "section": "Annual leave",
            "citation": "leave-and-time-off.md > Annual leave",
        }],
        confidence=0.83,
        verified=True,
        llm={"name": "offline-extractive", "is_real_model": False},
        db="sqlite-fallback",
    )
    values.update(overrides)
    return AgentResult(**values)


def test_render_shows_the_answer_and_where_it_came_from():
    out = cli.render(make_result())
    assert "24 days of paid annual leave" in out
    assert "sources:" in out
    assert "leave-and-time-off.md > Annual leave" in out


def test_render_badge_reports_how_the_answer_was_reached():
    out = cli.render(make_result())
    assert "intent=policy" in out
    assert "confidence=0.83" in out
    assert "verified=yes" in out
    assert "llm=offline-extractive" in out
    assert "db=sqlite-fallback" in out
    assert "escalate" not in out


def test_render_marks_an_escalation_and_its_flags():
    out = cli.render(make_result(escalate=True, verified=False, flags=["ungrounded_number"]))
    assert "escalate=yes" in out
    assert "verified=no" in out
    assert "flags=ungrounded_number" in out


def test_render_is_plain_text_when_stdout_is_not_a_terminal():
    out = cli.render(make_result())
    assert "\033[" not in out, "a pipe should not receive colour codes"


def test_one_shot_json_is_machine_readable(capsys):
    assert cli.main(["--ask", LEAVE_QUESTION, "--json"]) == 0
    printed = capsys.readouterr().out
    payload = json.loads(printed)
    assert "24 days" in payload["answer"]
    assert payload["intent"] == "policy"
    assert payload["verified"] is True


def test_one_shot_text_prints_the_answer_and_the_health_line(capsys):
    assert cli.main(["--ask", LEAVE_QUESTION]) == 0
    printed = capsys.readouterr().out
    assert "24 days" in printed
    assert "sources:" in printed
    assert "llm=offline" in printed
    assert "db=sqlite-fallback" in printed


def test_json_mode_keeps_the_health_line_out_of_the_json(capsys):
    cli.main(["--ask", LEAVE_QUESTION, "--json"])
    printed = capsys.readouterr().out
    json.loads(printed)  # the whole of stdout must parse, health line included


def test_the_interactive_loop_answers_then_exits(capsys, monkeypatch):
    answers = iter([LEAVE_QUESTION, "exit"])
    prompts = []

    def fake_input(prompt=""):
        prompts.append(prompt)
        return next(answers)

    monkeypatch.setattr("builtins.input", fake_input)
    assert cli.main([]) == 0
    printed = capsys.readouterr().out
    assert any("you>" in prompt for prompt in prompts), "the loop must show a prompt"
    assert "24 days" in printed


def test_blank_lines_are_skipped_and_eof_exits_cleanly(capsys, monkeypatch):
    answers = iter(["", ""])

    def fake_input(prompt=""):
        try:
            return next(answers)
        except StopIteration:
            raise EOFError

    monkeypatch.setattr("builtins.input", fake_input)
    assert cli.main([]) == 0
    assert "24 days" not in capsys.readouterr().out


def test_an_unknown_flag_is_a_usage_error():
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["--not-a-flag"])
    assert exit_info.value.code != 0
