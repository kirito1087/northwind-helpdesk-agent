"""MCP client the agent uses to reach the data server.

The session lives on one dedicated thread with its own event loop, and that
thread is the only thing that touches the MCP connection. Callers submit a
request and wait for a future. This is the "single owner" pattern, and it is
here for a practical reason: an async context manager entered in one task and
exited in another (a pytest fixture, a web server lifespan, a CLI loop) breaks
the task-group scoping inside the MCP SDK. One owner thread removes the whole
class of problem, and lets the CLI, the web app and the tests share one session.
"""

from __future__ import annotations

import asyncio
import atexit
import json
import logging
import os
import queue
import sys
import threading
from concurrent.futures import Future
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

log = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]

# The only tools the agent is allowed to call. A name that is not here is
# refused before a request is sent, so a confused or hostile prompt cannot reach
# a tool the agent was not built to use.
ALLOWED_TOOLS = frozenset({
    "get_employee",
    "list_assets",
    "list_tickets",
    "create_ticket",
    "update_ticket_status",
    "search_employees",
    "get_policy_acknowledgements",
    "schema_info",
})


class ToolNotAllowed(RuntimeError):
    pass


class MCPConnectionError(RuntimeError):
    pass


class MCPToolClient:
    def __init__(self, db_url: str | None = None, connect_timeout: float = 30.0) -> None:
        self.db_url = db_url
        self.connect_timeout = connect_timeout
        self.server_label = "unknown"
        self.calls: list[dict] = []
        self._inbox: queue.Queue = queue.Queue()
        self._ready = threading.Event()
        self._thread: threading.Thread | None = None
        self._startup_error: BaseException | None = None

    # ------------------------------------------------------------------ setup
    def connect(self) -> None:
        """Start the owner thread and wait until the MCP handshake is done."""
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="mcp-session", daemon=True)
        self._thread.start()
        atexit.register(self.close)
        if not self._ready.wait(self.connect_timeout):
            raise MCPConnectionError("timed out starting the MCP server")
        if self._startup_error is not None:
            raise MCPConnectionError(f"MCP server failed to start: {self._startup_error}")

    def close(self) -> None:
        if self._thread is None:
            return
        self._inbox.put(None)
        self._thread.join(timeout=10)
        self._thread = None
        self._ready.clear()

    def __enter__(self) -> "MCPToolClient":
        self.connect()
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()

    # ------------------------------------------------------------- the thread
    def _server_params(self) -> StdioServerParameters:
        env = dict(os.environ)
        if self.db_url:
            env["HELPDESK_DB_URL"] = self.db_url
        # Prepend, do not replace: a sandbox may already set PYTHONPATH, and the
        # child still needs its own src directory to import this package.
        src_path = str(REPO_ROOT / "src")
        existing = env.get("PYTHONPATH")
        env["PYTHONPATH"] = f"{src_path}{os.pathsep}{existing}" if existing else src_path
        return StdioServerParameters(
            command=sys.executable,
            args=["-m", "helpdesk.mcp_server.server"],
            env=env,
        )

    def _run(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._serve())
        except BaseException as exc:  # noqa: BLE001 - reported to the caller below
            self._startup_error = exc
            log.warning("MCP session thread stopped: %s", exc)
        finally:
            self._ready.set()
            # Shut the executor down before closing the loop: to_thread workers
            # are not daemon threads, and a live one keeps the process alive
            # after main() returns.
            try:
                loop.run_until_complete(loop.shutdown_default_executor())
            except Exception:  # noqa: BLE001 - shutdown must never raise
                pass
            loop.close()

    async def _serve(self) -> None:
        params = self._server_params()
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                self.server_label = "postgres" if self.db_url else "sqlite-fallback"
                self._ready.set()
                while True:
                    item = await asyncio.to_thread(self._inbox.get)
                    if item is None:
                        return
                    operation, payload, future = item
                    try:
                        if operation == "list_tools":
                            listing = await session.list_tools()
                            future.set_result([tool.name for tool in listing.tools])
                        else:
                            result = await session.call_tool(payload[0], payload[1])
                            future.set_result(result)
                    except BaseException as exc:  # noqa: BLE001 - handed to the caller
                        future.set_exception(exc)

    # ---------------------------------------------------------------- requests
    def _submit(self, operation: str, payload: Any) -> Future:
        if self._thread is None:
            raise MCPConnectionError("connect() first")
        future: Future = Future()
        self._inbox.put((operation, payload, future))
        return future

    async def list_tools(self) -> list[str]:
        return await asyncio.wrap_future(self._submit("list_tools", None))

    def list_tools_sync(self) -> list[str]:
        return self._submit("list_tools", None).result(timeout=30)

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict:
        """Allowlist check plus result parsing, on top of the raw MCP call."""
        if name not in ALLOWED_TOOLS:
            raise ToolNotAllowed(f"tool {name!r} is not on the agent's allowlist")
        result = await asyncio.wrap_future(self._submit("call_tool", (name, arguments)))
        return self._parse(name, arguments, result)

    def call_tool_sync(self, name: str, arguments: dict[str, Any]) -> dict:
        if name not in ALLOWED_TOOLS:
            raise ToolNotAllowed(f"tool {name!r} is not on the agent's allowlist")
        result = self._submit("call_tool", (name, arguments)).result(timeout=30)
        return self._parse(name, arguments, result)

    def _parse(self, name: str, arguments: dict[str, Any], result) -> dict:
        if getattr(result, "isError", False):
            text = " ".join(getattr(part, "text", "") for part in result.content)
            payload: dict = {"ok": False, "error": text.strip() or "tool call failed"}
        else:
            text = "".join(getattr(part, "text", "") for part in result.content)
            try:
                payload = json.loads(text) if text else {}
            except json.JSONDecodeError:
                payload = {"ok": False, "error": f"non-JSON tool output: {text[:200]}"}
        self.calls.append({"tool": name, "arguments": arguments, "ok": payload.get("ok", False)})
        return payload

