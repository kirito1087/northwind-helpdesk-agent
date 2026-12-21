"""Public entry point: build the agent, ask it a question, get a structured result."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

from .config import Settings, load_settings
from .graph import HelpdeskGraph
from .llm import LLM, build_llm
from .mcp_client import MCPToolClient
from .rag import HybridIndex, load_corpus


@dataclass
class AgentResult:
    question: str
    answer: str
    intent: str
    citations: list[dict] = field(default_factory=list)
    confidence: float = 0.0
    escalate: bool = False
    verified: bool = False
    blocked: bool = False
    flags: list[str] = field(default_factory=list)
    retrieval: list[dict] = field(default_factory=list)
    tool_calls: list[dict] = field(default_factory=list)
    llm: dict = field(default_factory=dict)
    db: str = "unknown"
    total_ms: float = 0.0
    trace: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "question": self.question,
            "answer": self.answer,
            "intent": self.intent,
            "citations": self.citations,
            "confidence": round(self.confidence, 2),
            "escalate": self.escalate,
            "verified": self.verified,
            "blocked": self.blocked,
            "flags": self.flags,
            "retrieval": self.retrieval,
            "tool_calls": self.tool_calls,
            "llm": self.llm,
            "db": self.db,
            "total_ms": self.total_ms,
            "trace": self.trace,
        }


class HelpdeskAgent:
    """Owns one MCP session, one policy index and one graph."""

    def __init__(self, settings: Settings | None = None, llm: LLM | None = None) -> None:
        self.settings = settings or load_settings()
        self.llm = llm or build_llm(self.settings)
        self.index = HybridIndex(load_corpus(self.settings.policy_dir))
        self.tools = MCPToolClient(db_url=self.settings.db_url)
        self._graph: HelpdeskGraph | None = None

    async def __aenter__(self) -> "HelpdeskAgent":
        self.tools.connect()
        self._graph = HelpdeskGraph(self.index, self.llm, self.tools)
        return self

    async def __aexit__(self, *exc_info) -> None:
        self.tools.close()

    @property
    def graph(self) -> HelpdeskGraph:
        if self._graph is None:
            raise RuntimeError("use HelpdeskAgent as an async context manager")
        return self._graph

    async def ask(self, question: str, user_email: str | None = None) -> AgentResult:
        started = time.perf_counter()
        initial: dict[str, Any] = {
            "question": question,
            "user_email": user_email or self.settings.user_email,
            "trace": [],
            "flags": [],
            "tool_calls": [],
        }
        final = await self.graph.graph.ainvoke(initial)
        return AgentResult(
            question=question,
            answer=final.get("answer", ""),
            intent=final.get("intent", "unknown"),
            citations=final.get("citations", []),
            confidence=float(final.get("confidence", 0.0)),
            escalate=bool(final.get("escalate", False)),
            verified=bool(final.get("verified", False)),
            blocked=bool(final.get("blocked", False)),
            flags=final.get("flags", []),
            retrieval=[{k: v for k, v in item.items() if k != "text"}
                       for item in final.get("retrieval", [])],
            tool_calls=final.get("tool_calls", []),
            llm=final.get("llm", self.llm.info.as_dict()),
            db=self.tools.server_label,
            total_ms=round((time.perf_counter() - started) * 1000, 1),
            trace=final.get("trace", []),
        )

    async def health(self) -> dict:
        return {
            "status": "ok",
            "llm": self.llm.info.as_dict(),
            "db": self.tools.server_label,
            "tools": sorted(await self.tools.list_tools()),
            "policy_chunks": len(self.index.chunks),
            "policy_docs": len({chunk.doc for chunk in self.index.chunks}),
        }


def ask_once(question: str, **overrides) -> AgentResult:
    """Blocking convenience wrapper for scripts and the CLI."""

    async def _run() -> AgentResult:
        async with HelpdeskAgent(load_settings(**overrides)) as agent:
            return await agent.ask(question)

    return asyncio.run(_run())
