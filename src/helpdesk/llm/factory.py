"""Pick a backend from the environment. No key means the offline backend."""

from __future__ import annotations

import logging

from ..config import Settings, load_settings
from .base import LLM
from .offline import OfflineExtractiveLLM

log = logging.getLogger(__name__)


def build_llm(settings: Settings | None = None) -> LLM:
    settings = settings or load_settings()
    if settings.openai_api_key:
        from .openai import OpenAILLM

        log.info("using OpenAI backend")
        return OpenAILLM(settings.openai_api_key, timeout=settings.model_timeout_s)
    if settings.gemini_api_key:
        from .gemini import GeminiLLM

        log.info("using Gemini backend")
        return GeminiLLM(settings.gemini_api_key, timeout=settings.model_timeout_s)
    log.info("no API key found, using the offline extractive backend (no model calls)")
    return OfflineExtractiveLLM()
