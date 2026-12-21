"""Shared tokenisation, so retrieval, the offline answerer and the relevance gate
all agree on what a word is. Three slightly different tokenisers in one project
is how a system starts disagreeing with itself."""

from __future__ import annotations

import re

TOKEN_RE = re.compile(r"[a-z0-9]+")

STOPWORDS = {
    "a", "about", "after", "all", "also", "am", "an", "and", "any", "are", "as", "at",
    "be", "because", "been", "before", "being", "both", "but", "by", "can", "could",
    "did", "do", "does", "doing", "done", "during", "each", "for", "from", "get",
    "gets", "getting", "had", "has", "have", "having", "he", "her", "here", "him",
    "his", "how", "i", "if", "in", "into", "is", "it", "its", "just", "me", "more",
    "most", "much", "my", "need", "no", "not", "now", "of", "on", "once", "one",
    "only", "or", "other", "our", "out", "over", "please", "same", "she", "should",
    "so", "some", "such", "than", "that", "the", "their", "them", "then", "there",
    "these", "they", "this", "those", "to", "too", "under", "up", "us", "very",
    "want", "was", "we", "were", "what", "when", "where", "which", "while", "who",
    "whom", "why", "will", "with", "would", "you", "your", "much", "many", "long",
    # Light verbs: they carry no topic, and counting them as content words made
    # "my VPN keeps dropping" look unanswerable.
    "keep", "keeps", "kept", "bring", "brings", "take", "takes", "taken", "make",
    "makes", "give", "gives", "send", "sends", "tell", "tells", "let", "put", "try",
    "tries", "seem", "seems", "happen", "happens", "know", "think", "feel", "look",
    "wait", "able",
    # Spelled-out numbers: the handbook states its numbers in digits.
    "ten", "twenty", "thirty", "forty", "fifty", "sixty", "hundred", "thousand",
    "couple", "several", "few",
}

_SUFFIXES = ("ations", "ation", "ings", "ing", "ies", "ers", "er", "ed", "es", "s")


def stem(token: str) -> str:
    """Crude suffix folding: 'expenses'/'expense' and 'leaves'/'leave' meet.

    Deliberately not a real stemmer. It only needs to fold the plural and tense
    forms a helpdesk question uses, and being wrong here costs a retrieval rank,
    not an answer.
    """
    for suffix in _SUFFIXES:
        if len(token) > len(suffix) + 3 and token.endswith(suffix):
            token = token[: -len(suffix)]
            # 'dropping' -> 'dropp' -> 'drop': collapse the doubled consonant the
            # suffix left behind, so it meets 'drops'.
            if len(token) > 3 and token[-1] == token[-2] and token[-1] not in "aeiou":
                token = token[:-1]
            break
    if len(token) > 4 and token.endswith("e"):
        token = token[:-1]
    return token


def tokenize(text: str) -> list[str]:
    return TOKEN_RE.findall(text.lower())


def content_terms(text: str) -> list[str]:
    """Stemmed, de-duplicated, stopword-free terms. Order preserved."""
    seen: list[str] = []
    for token in tokenize(text):
        if token in STOPWORDS or len(token) < 2:
            continue
        folded = stem(token)
        if folded not in seen:
            seen.append(folded)
    return seen
