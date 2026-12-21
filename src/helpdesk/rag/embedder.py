"""Embeddings without a model call.

The default embedder is a hashed bag of words: each token (plus word bigrams, so
"notice period" and "notice to quit" stay apart) is hashed into a fixed-size
vector with a stable hash. That gives a deterministic, dependency-light vector
space that needs no API key and no download, and it is enough to rank handbook
sections against a question when paired with the lexical score in store.py.

It is not a semantic embedder and the README says so: "how long before I quit"
will not match "notice period" by vector alone. Set OPENAI_API_KEY and the same
interface returns real embeddings from text-embedding-3-small instead.
"""

from __future__ import annotations

import hashlib
import math
import re
from abc import ABC, abstractmethod

import numpy as np

DIM = 512
_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _stable_hash(token: str) -> int:
    # blake2b, not hash(): Python salts str hashes per process, which would make
    # the index differ between runs and break reproducibility.
    return int.from_bytes(hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest(), "big")


class Embedder(ABC):
    name: str
    is_real_model: bool = False
    dim: int

    @abstractmethod
    def embed(self, texts: list[str]) -> np.ndarray:
        """Return an (n, dim) float32 matrix of L2-normalised vectors."""

    def embed_one(self, text: str) -> np.ndarray:
        return self.embed([text])[0]


class HashingEmbedder(Embedder):
    name = "hashing-bow-512"
    dim = DIM

    def _tokens(self, text: str) -> list[str]:
        words = _TOKEN_RE.findall(text.lower())
        bigrams = [f"{a}_{b}" for a, b in zip(words, words[1:])]
        return words + bigrams

    def embed(self, texts: list[str]) -> np.ndarray:
        matrix = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row, text in enumerate(texts):
            counts: dict[int, float] = {}
            for token in self._tokens(text):
                index = _stable_hash(token) % self.dim
                counts[index] = counts.get(index, 0.0) + 1.0
            for index, count in counts.items():
                # Sublinear term frequency: a word repeated 9 times is not 9x as
                # important as a word used once.
                matrix[row, index] = 1.0 + math.log(count)
            norm = np.linalg.norm(matrix[row])
            if norm:
                matrix[row] /= norm
        return matrix


class OpenAIEmbedder(Embedder):
    """Real embeddings, only constructed when OPENAI_API_KEY is set."""

    name = "text-embedding-3-small"
    is_real_model = True
    dim = 1536

    def __init__(self, api_key: str, timeout: float = 30.0) -> None:
        self.api_key = api_key
        self.timeout = timeout

    def embed(self, texts: list[str]) -> np.ndarray:
        import httpx

        response = httpx.post(
            "https://api.openai.com/v1/embeddings",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={"model": self.name, "input": texts},
            timeout=self.timeout,
        )
        response.raise_for_status()
        data = response.json()["data"]
        matrix = np.array([row["embedding"] for row in data], dtype=np.float32)
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return matrix / norms
