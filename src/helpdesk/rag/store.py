"""Hybrid retrieval: dense cosine similarity plus BM25 lexical scoring.

Two scores because they fail differently. The dense side is good at topical
match, the lexical side is good at exact terms like "24 days" or "USD 75". A
question that names a heading gets an extra nudge, because handbook headings are
written in the same words employees use.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

import numpy as np

from collections import Counter

from ..text import STOPWORDS, content_terms, stem, tokenize
from .chunker import Chunk
from .embedder import Embedder, HashingEmbedder


def _terms(text: str) -> list[str]:
    return content_terms(text)


def _doc_terms(text: str) -> Counter:
    """Stemmed term counts for BM25. Not de-duplicated: term frequency matters."""
    return Counter(stem(t) for t in tokenize(text) if t not in STOPWORDS and len(t) > 1)


def lexical_coverage(question: str, texts: list[str]) -> float:
    """Fraction of the question's content words that appear in the passages.

    This is the answerability check. A retrieval score alone cannot tell
    "what is the parental leave policy?" (no such section exists) from a real
    question, because the words "leave" and "policy" both occur in the handbook.
    A word the passages never use is the honest signal that the handbook does
    not cover the question.
    """
    query = content_terms(question)
    if not query:
        return 0.0
    vocab: set[str] = set()
    for text in texts:
        vocab.update(stem(t) for t in tokenize(text) if t not in STOPWORDS and len(t) > 1)
    return len([term for term in query if term in vocab]) / len(query)


@dataclass
class RetrievedChunk:
    chunk: Chunk
    score: float
    dense: float
    lexical: float
    heading_bonus: float

    def as_dict(self) -> dict:
        return {
            "doc": self.chunk.doc,
            "section": self.chunk.section,
            "citation": self.chunk.citation,
            "score": round(self.score, 4),
            "dense": round(self.dense, 4),
            "lexical": round(self.lexical, 4),
        }


class HybridIndex:
    def __init__(self, chunks: list[Chunk], embedder: Embedder | None = None) -> None:
        self.chunks = chunks
        self.embedder = embedder or HashingEmbedder()
        self.matrix = self.embedder.embed([f"{c.section}. {c.text}" for c in chunks])
        self.doc_terms = [_doc_terms(c.text) for c in chunks]
        self.doc_len = [sum(c.values()) for c in self.doc_terms]
        self.avg_len = (sum(self.doc_len) / len(self.doc_len)) if self.doc_len else 1.0
        self.df: Counter[str] = Counter()
        for counts in self.doc_terms:
            self.df.update(counts.keys())
        self.vocab_size = max(1, len(self.df))

    # --- scoring -----------------------------------------------------------
    def _bm25(self, query_terms: list[str], row: int, k1: float = 1.4, b: float = 0.75) -> float:
        counts = self.doc_terms[row]
        length = self.doc_len[row] or 1
        score = 0.0
        n = len(self.chunks)
        for term in query_terms:
            tf = counts.get(term, 0)
            if not tf:
                continue
            idf = math.log(1 + (n - self.df[term] + 0.5) / (self.df[term] + 0.5))
            score += idf * (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * length / self.avg_len))
        return score

    def search(self, query: str, k: int = 4) -> list[RetrievedChunk]:
        if not self.chunks:
            return []
        query_terms = _terms(query)
        query_vec = self.embedder.embed_one(query)
        dense_scores = self.matrix @ query_vec
        lexical_raw = [self._bm25(query_terms, row) for row in range(len(self.chunks))]
        peak = max(lexical_raw) or 1.0

        results: list[RetrievedChunk] = []
        for row, chunk in enumerate(self.chunks):
            dense = float(dense_scores[row])
            lexical = lexical_raw[row] / peak
            section_terms = set(_terms(chunk.section))
            heading_bonus = 0.25 if section_terms & set(query_terms) else 0.0
            # Coverage: a chunk that answers "vpn keeps dropping" should contain
            # both words, not just the topic word. This is what keeps the
            # "Who gets VPN access" section from outranking "Common fixes for a
            # dropping connection".
            present = set(query_terms) & set(self.doc_terms[row])
            coverage = len(present) / len(query_terms) if query_terms else 0.0
            score = 0.40 * dense + 0.45 * lexical + heading_bonus + 0.25 * coverage
            results.append(
                RetrievedChunk(
                    chunk=chunk,
                    score=score,
                    dense=dense,
                    lexical=lexical,
                    heading_bonus=heading_bonus,
                )
            )
        results.sort(key=lambda r: r.score, reverse=True)
        return results[:k]
