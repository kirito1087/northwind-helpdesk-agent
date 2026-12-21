"""Google Gemini backend. Used only when GEMINI_API_KEY (or GOOGLE_API_KEY) is set."""

from __future__ import annotations

import httpx

from .base import LLM, LLMError, LLMInfo

API_ROOT = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_MODEL = "gemini-2.0-flash"


class GeminiLLM(LLM):
    def __init__(self, api_key: str, model: str = DEFAULT_MODEL, timeout: float = 30.0) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.info = LLMInfo(name=model, provider="google", is_real_model=True)

    def generate(self, system: str, user: str) -> str:
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"temperature": 0},
        }
        try:
            response = httpx.post(
                f"{API_ROOT}/{self.model}:generateContent",
                headers={"x-goog-api-key": self.api_key},
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()
            data = response.json()
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except (httpx.HTTPError, KeyError, IndexError) as exc:
            raise LLMError(f"gemini request failed: {exc}") from exc
