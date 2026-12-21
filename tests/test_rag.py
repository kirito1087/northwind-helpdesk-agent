"""Retrieval, chunking and the relevance gate."""

import pytest

from helpdesk.config import POLICY_DIR
from helpdesk.rag import HybridIndex, load_corpus
from helpdesk.rag.store import lexical_coverage

CHUNKS = load_corpus(POLICY_DIR)
INDEX = HybridIndex(CHUNKS)


def test_corpus_loads():
    assert len({chunk.doc for chunk in CHUNKS}) == 7
    assert len(CHUNKS) >= 35
    assert all(chunk.text.strip() for chunk in CHUNKS)
    assert all(chunk.section for chunk in CHUNKS)


@pytest.mark.parametrize(
    "question,expected",
    [
        ("How many days of paid annual leave do I get?", "leave-and-time-off.md > Annual leave"),
        ("What is the notice period if I resign?", "leave-and-time-off.md > Notice period"),
        ("How much is the home office stipend?", "remote-work-and-hybrid.md > Home office stipend"),
        ("How much is the replacement access card?", "it-equipment-and-access.md > Access cards"),
        ("What is the cap for a client dinner?", "expenses-and-reimbursements.md > Client meals"),
        ("How do I report a phishing email?", "security-and-acceptable-use.md > Reporting an incident"),
    ],
)
def test_top_hit_is_the_right_section(question, expected):
    assert INDEX.search(question, k=1)[0].chunk.citation == expected


@pytest.mark.parametrize(
    "question",
    [
        "Can I bring my dog to the office?",
        "What is our parental leave policy?",
        "What is the weather in Pune?",
        "Do we get a gym membership?",
        "How do I apply for a sabbatical?",
    ],
)
def test_gate_rejects_questions_the_handbook_does_not_cover(question):
    hits = INDEX.search(question, k=4)
    coverage = lexical_coverage(question, [hit.chunk.text for hit in hits[:2]])
    assert hits[0].score < 0.55 or coverage < 0.55


@pytest.mark.parametrize(
    "question",
    [
        "How many days of paid annual leave do I get?",
        "Who approves expenses above USD 1000?",
        "My VPN keeps dropping every ten minutes",
        "Can I work from another country?",
        "What are the core collaboration hours?",
    ],
)
def test_gate_accepts_answerable_questions(question):
    hits = INDEX.search(question, k=4)
    coverage = lexical_coverage(question, [hit.chunk.text for hit in hits[:2]])
    assert hits[0].score >= 0.55 and coverage >= 0.55


def test_retrieval_is_deterministic():
    question = "How do I get a new laptop?"
    first = [(hit.chunk.chunk_id, round(hit.score, 6)) for hit in INDEX.search(question, k=4)]
    second = [(hit.chunk.chunk_id, round(hit.score, 6)) for hit in INDEX.search(question, k=4)]
    assert first == second
