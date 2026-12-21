"""Deterministic offline backend.

This is not a language model and does not pretend to be one. It reads the
context blocks the agent put in the prompt and returns the sentences that best
match the question, with the source numbers they came from. Every answer it
produces is a quotation or a close paraphrase of a retrieved policy passage,
which is exactly what the offline mode promises in the README.
"""

from __future__ import annotations

import json
import math
import re

from .base import LLM, LLMInfo

CONTEXT_RE = re.compile(r"<<<CONTEXT>>>(.*?)<<<END CONTEXT>>>", re.S)
SOURCE_HEAD_RE = re.compile(r"^\[(\d+)\]\s+doc=(?P<doc>\S+)\s+\|\s+section=(?P<section>.*)$")
SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")
LIST_MARKER = re.compile(r"^\s*(\d+)\.\s+", re.M)
STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "before", "by", "can", "do", "does",
    "for", "from", "get", "have", "how", "i", "if", "in", "is", "it", "its", "me",
    "my", "of", "on", "or", "our", "should", "so", "that", "the", "their", "them",
    "there", "these", "they", "this", "to", "was", "we", "what", "when", "where",
    "which", "who", "why", "will", "with", "you", "your", "much", "many", "long",
    "need", "want", "any", "all", "about", "after", "into", "not", "than", "then",
}


def _tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOPWORDS and len(t) > 1]


def _sentences(text: str) -> list[str]:
    """Split on sentence boundaries, but keep a numbered list item whole.

    "1. Switch to a wired connection." must not become "1." plus a sentence, or
    the answer reads like a shopping list with the numbers detached.
    """
    # The line break is already there; adding another one double-spaces the list.
    protected = LIST_MARKER.sub(lambda m: f"{m.group(1)}) ", text)
    parts = [part.strip() for part in SENTENCE_SPLIT.split(protected)]
    return [part for part in parts if len(part) > 12]


def _stem(token: str) -> str:
    """Crude suffix folding so 'leave'/'leaves' and 'approve'/'approval' meet."""
    for suffix in ("ations", "ation", "ings", "ing", "ies", "ers", "er", "ed", "es", "s"):
        if len(token) > len(suffix) + 3 and token.endswith(suffix):
            return token[: -len(suffix)]
    return token


def parse_context(prompt: str) -> list[dict]:
    """Pull the numbered source blocks out of the prompt."""
    match = CONTEXT_RE.search(prompt)
    if not match:
        return []
    sources: list[dict] = []
    current: dict | None = None
    for raw_line in match.group(1).splitlines():
        line = raw_line.rstrip()
        head = SOURCE_HEAD_RE.match(line)
        if head:
            current = {
                "index": int(head.group(1)),
                "doc": head.group("doc"),
                "section": head.group("section").strip(),
                "text": [],
            }
            sources.append(current)
        elif current is not None and line.strip():
            current["text"].append(line)
    for source in sources:
        source["text"] = "\n".join(source["text"]).strip()
    return sources


def parse_question(prompt: str) -> str:
    match = re.search(r"<<<QUESTION>>>(.*?)<<<END QUESTION>>>", prompt, re.S)
    return match.group(1).strip() if match else prompt.strip()


class OfflineExtractiveLLM(LLM):
    info = LLMInfo(name="offline-extractive", provider="none", is_real_model=False)

    def __init__(self, max_sentences: int = 3, relative_floor: float = 0.45) -> None:
        self.max_sentences = max_sentences
        self.relative_floor = relative_floor

    def generate(self, system: str, user: str) -> str:
        sources = parse_context(user)
        question = parse_question(user)
        if not sources:
            return json.dumps(
                {
                    "answer": "",
                    "used_sources": [],
                    "confidence": 0.0,
                    "escalate": True,
                    "reason": "no policy context was retrieved",
                }
            )

        q_terms = {_stem(t) for t in _tokens(question)}
        # Weight rarer words higher: 'vpn' should beat 'working'.
        df: dict[str, int] = {}
        candidates: list[tuple[float, int, int, str]] = []
        for source in sources:
            body = source["text"]
            for line_no, sentence in enumerate(_sentences(body)):
                terms = {_stem(t) for t in _tokens(sentence)}
                for term in terms:
                    df[term] = df.get(term, 0) + 1
                candidates.append((0.0, source["index"], line_no, sentence.strip()))

        scored: list[tuple[float, int, int, str]] = []
        for _, index, line_no, sentence in candidates:
            if not sentence:
                continue
            terms = {_stem(t) for t in _tokens(sentence)}
            overlap = q_terms & terms
            if not overlap:
                score = 0.0
            else:
                idf = sum(math.log(1 + len(sources) / df.get(t, 1)) for t in overlap)
                score = idf * (len(overlap) / (len(q_terms) or 1))
            # Headings carry the topic: 'Notice period' answers 'notice period'.
            section = next((s["section"] for s in sources if s["index"] == index), "")
            section_terms = {_stem(t) for t in _tokens(section)}
            if q_terms & section_terms:
                score += 0.75 * len(q_terms & section_terms)
            if score > 0:
                scored.append((score, index, line_no, sentence))

        if not scored:
            return json.dumps(
                {
                    "answer": "",
                    "used_sources": [],
                    "confidence": 0.0,
                    "escalate": True,
                    "reason": "retrieved passages did not cover the question",
                }
            )

        scored.sort(key=lambda row: (-row[0], row[1], row[2]))
        # Answer from one section when one section clearly carries the answer.
        # Pulling a second sentence out of the neighbouring section is how a
        # "how much annual leave" answer ends up quoting the sick leave rules.
        best_index = scored[0][1]
        same_section = [row for row in scored if row[1] == best_index]
        pool = same_section if len(same_section) >= 2 else scored
        # Drop the also-rans: a sentence half as relevant as the best one is
        # usually the neighbouring topic, not the answer.
        floor = scored[0][0] * self.relative_floor
        chosen: list[tuple[float, int, int, str]] = []
        for row in pool:
            if row[0] < floor:
                continue
            if row[3] in {c[3] for c in chosen}:
                continue
            chosen.append(row)
            if len(chosen) >= self.max_sentences:
                break

        order = {s["index"]: s for s in sources}
        used: list[int] = []
        for _, index, _, _ in chosen:
            if index not in used:
                used.append(index)

        # A section that answers the question in one line often needs its next
        # line to be usable: "New joiners get a laptop on day one" is useless
        # without "raise a ticket and get manager approval". Top up from the
        # winning section, in document order, when scoring alone is too sparse.
        if len(chosen) < 2:
            have = {row[3] for row in chosen}
            for score, index, line_no, sentence in sorted(
                    [row for row in candidates if row[1] == best_index],
                    key=lambda row: row[2]):
                if sentence in have or not sentence:
                    continue
                chosen.append((max(score, floor), index, line_no, sentence))
                have.add(sentence)
                if len(chosen) >= 2:
                    break

        # Keep the sentences in document order so the answer reads like the policy.
        chosen.sort(key=lambda row: (row[1], row[2]))
        parts: list[str] = []
        for _, index, _, sentence in chosen:
            source = order[index]
            parts.append(f"{sentence} [{index}]")
        answer = " ".join(parts)
        top = chosen[0][0] if chosen else 0.0
        confidence = max(0.15, min(0.9, 0.35 + 0.15 * len(used) + 0.1 * top))
        return json.dumps(
            {
                "answer": answer,
                "used_sources": used,
                "confidence": round(confidence, 2),
                "escalate": False,
            }
        )
