"""Browser interface with voice in and out.

    python -m helpdesk.web          # then open http://127.0.0.1:8000

Speech is handled by the browser: the Web Speech API for recognition and speech
synthesis for the reply. Nothing is sent to a speech service, it needs no key,
and Chrome and Edge support both without flags. Every control has a typed
fallback, and the CLI is the same agent with no browser at all.
"""

from __future__ import annotations

import logging
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .agent import HelpdeskAgent
from .config import load_settings

log = logging.getLogger(__name__)
WEB_DIR = Path(__file__).resolve().parents[2] / "web"

agent: HelpdeskAgent | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global agent
    agent = HelpdeskAgent(load_settings())
    await agent.__aenter__()
    log.info("helpdesk agent ready: llm=%s db=%s", agent.llm.info.name, agent.tools.server_label)
    try:
        yield
    finally:
        await agent.__aexit__()


app = FastAPI(title="Northwind helpdesk agent", lifespan=lifespan)


CITATION = re.compile(r"\[\d+\]")
MARKDOWN = re.compile(r"\*\*|__|`")
HEADING = re.compile(r"(?m)^#{1,6}\s+")


def spoken_text(answer: str) -> str:
    """The version the browser reads aloud: no citation markers, no markdown.

    Strips every citation marker rather than the first four, so an answer with
    five sources does not get read out as "bracket five".
    """
    text = CITATION.sub("", answer)
    text = MARKDOWN.sub("", text)
    text = HEADING.sub("", text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


class ChatRequest(BaseModel):
    message: str
    user_email: str | None = None


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/api/health")
async def health() -> dict:
    assert agent is not None
    return await agent.health()


@app.post("/api/chat")
async def chat(request: ChatRequest) -> dict:
    assert agent is not None
    result = await agent.ask(request.message, user_email=request.user_email)
    payload = result.as_dict()
    # The client speaks this version: citations and markdown markers removed.
    payload["spoken"] = spoken_text(result.answer)
    return payload


def main() -> None:
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="info")


if __name__ == "__main__":
    main()
