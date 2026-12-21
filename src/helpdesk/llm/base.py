"""The model interface every backend implements.

The agent only ever talks to this interface. That is what lets the whole system
run with no API key: the offline backend implements the same three methods as
the OpenAI and Gemini backends, so no other module knows or cares which one is
wired in.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


class LLMError(RuntimeError):
    """Raised when a real model backend fails. Callers degrade, they do not crash."""


@dataclass(frozen=True)
class LLMInfo:
    name: str
    provider: str
    # False means: no model was called. Answers are produced deterministically
    # from retrieved text. Never claim a model ran when this is False.
    is_real_model: bool

    def as_dict(self) -> dict:
        return {
            "name": self.name,
            "provider": self.provider,
            "is_real_model": self.is_real_model,
        }


class LLM(ABC):
    info: LLMInfo

    @abstractmethod
    def generate(self, system: str, user: str) -> str:
        """Return the model's raw text response to one turn."""

    @property
    def is_real_model(self) -> bool:
        return self.info.is_real_model
