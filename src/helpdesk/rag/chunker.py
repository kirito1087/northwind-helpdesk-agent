"""Turn the markdown handbook into retrievable chunks.

Chunking is by section, not by fixed character window: a handbook section is
already one topic, and keeping the heading attached is what lets an answer cite
"leave-and-time-off.md > Notice period" instead of a nameless blob of text.
Long sections are split on sentence boundaries with one sentence of overlap so a
rule that spans two paragraphs is not cut in half.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

MAX_CHARS = 700
OVERLAP_SENTENCES = 1

SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    doc: str
    section: str
    text: str

    @property
    def citation(self) -> str:
        return f"{self.doc} > {self.section}"


def _split_sections(markdown: str) -> tuple[str, list[tuple[str, str]]]:
    title = ""
    sections: list[tuple[str, str]] = []
    current_heading = "Overview"
    current_lines: list[str] = []

    for line in markdown.splitlines():
        if line.startswith("# ") and not title:
            title = line[2:].strip()
            continue
        if line.startswith("## "):
            if current_lines:
                sections.append((current_heading, "\n".join(current_lines).strip()))
            current_heading = line[3:].strip()
            current_lines = []
            continue
        current_lines.append(line)
    if current_lines:
        sections.append((current_heading, "\n".join(current_lines).strip()))
    return title, [(h, b) for h, b in sections if b]


def _window(text: str) -> list[str]:
    """Split one section into <=MAX_CHARS windows on sentence boundaries."""
    if len(text) <= MAX_CHARS:
        return [text]
    sentences = [s for s in SENTENCE_SPLIT.split(text) if s.strip()]
    windows: list[str] = []
    buf: list[str] = []
    size = 0
    for sentence in sentences:
        if size + len(sentence) > MAX_CHARS and buf:
            windows.append(" ".join(buf))
            buf = buf[-OVERLAP_SENTENCES:]
            size = sum(len(s) for s in buf)
        buf.append(sentence)
        size += len(sentence)
    if buf:
        windows.append(" ".join(buf))
    return windows


def load_corpus(policy_dir: Path) -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(policy_dir.glob("*.md")):
        title, sections = _split_sections(path.read_text(encoding="utf-8"))
        for section, body in sections:
            for index, window in enumerate(_window(body)):
                chunks.append(
                    Chunk(
                        chunk_id=f"{path.stem}#{index}",
                        doc=path.name,
                        section=section,
                        text=window,
                    )
                )
    if not chunks:
        raise FileNotFoundError(f"no policy markdown found in {policy_dir}")
    return chunks
