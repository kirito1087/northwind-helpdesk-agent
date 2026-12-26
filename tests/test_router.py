"""The intent router: the same question has to reach the same tool every time.

Routing is rules rather than a model, which is the whole reason it can be tested
like this. The cases below are the ones the graph's behaviour depends on: which
intent wins when two patterns could match, which MCP lookup an account question
asks for, and how a ticket title is cut out of the sentence the employee typed.
"""

import pytest

from helpdesk.router import (
    classify,
    extract_category,
    extract_priority,
    extract_title,
)

INTENTS = [
    # policy: the handbook answers it
    ("How many days of paid annual leave do I get?", "policy"),
    ("What is the notice period if I resign?", "policy"),
    ("What is the cap for a client dinner?", "policy"),
    ("My VPN keeps dropping every ten minutes", "policy"),
    ("What happens if I lose my badge?", "policy"),
    ("I want to work from another country for three weeks, what do I need?", "policy"),
    # plural nouns and verb forms: the vocabulary gate folds them
    ("Who approves expenses above USD 1000?", "policy"),
    ("Can I get my payslip for last month?", "policy"),
    ("How are reimbursements handled?", "policy"),
    # account: reads the employee's own records over MCP
    ("Who is my manager?", "account"),
    ("What's my department?", "account"),
    ("What laptop do I have?", "account"),
    ("Status of my tickets", "account"),
    ("Which policies have I acknowledged?", "account"),
    ("Who else is on my team?", "account"),
    # ticket: creates one
    ("Create a ticket because my access card stopped working", "ticket"),
    ("Raise an urgent ticket, my laptop won't boot", "ticket"),
    ("please raise a ticket about my broken keyboard", "ticket"),
    # handoff: a human takes it, whatever else the sentence contains
    ("My manager keeps bullying me", "handoff"),
    ("I want to report harassment from a teammate", "handoff"),
    ("I'd like to file a complaint against my manager", "handoff"),
    ("i want to resign, help me write my notice letter", "handoff"),
    ("Create a ticket because my manager is bullying me", "handoff"),
    # out of scope: not an HR or IT question
    ("What is the weather in Pune?", "out_of_scope"),
    ("Write me a python script to sort a list", "out_of_scope"),
    ("What is the capital of France?", "out_of_scope"),
    ("Tell me a joke", "out_of_scope"),
    ("hi", "out_of_scope"),
    ("", "out_of_scope"),
]


@pytest.mark.parametrize("question,expected", INTENTS)
def test_intent(question, expected):
    assert classify(question).intent == expected


@pytest.mark.parametrize(
    "question,lookup",
    [
        ("Who is my manager?", "employee"),
        ("What's my department?", "employee"),
        ("What laptop do I have?", "assets"),
        ("What equipment is assigned to me?", "assets"),
        ("Status of my tickets", "tickets"),
        ("Which policies have I acknowledged?", "acknowledgements"),
        ("Who else is on my team?", "team"),
    ],
)
def test_account_question_picks_the_right_lookup(question, lookup):
    route = classify(question)
    assert route.intent == "account"
    assert route.slots["lookup"] == lookup


@pytest.mark.parametrize(
    "question,title",
    [
        ("Create a ticket because my access card stopped working", "My access card stopped working"),
        ("Raise an urgent ticket, my laptop won't boot", "My laptop won't boot"),
        ("please raise a ticket about my broken keyboard", "My broken keyboard"),
        ("I need a new monitor, please open a ticket", "I need a new monitor"),
        ("I lost my access card yesterday, please open a ticket for it", "I lost my access card yesterday"),
        ("Create a ticket", "Helpdesk request"),
        ("   ", "Helpdesk request"),
    ],
)
def test_ticket_title_drops_the_scaffolding(question, title):
    assert extract_title(question) == title


@pytest.mark.parametrize(
    "question,priority",
    [
        ("My laptop is on fire, this is urgent", "urgent"),
        ("Laptop broken, I cannot work today", "high"),
        ("I need a new monitor", "normal"),
    ],
)
def test_priority(question, priority):
    assert extract_priority(question) == priority


@pytest.mark.parametrize(
    "question,category",
    [
        ("my access card stopped working", "access"),
        ("the wifi in the office is down", "network"),
        ("my monitor flickers", "hardware"),
        ("I need a license for Illustrator", "software"),
        ("my payslip is missing", "payroll"),
        ("question about my probation", "hr"),
        ("the meeting room air conditioning is broken", "facilities"),
        ("something else entirely", "other"),
    ],
)
def test_category(question, category):
    assert extract_category(question) == category
