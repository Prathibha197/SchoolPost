from __future__ import annotations

import asyncio
import json
import os
import sys
import threading
from concurrent.futures import Future
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


class MCPUnavailableError(RuntimeError):
    """Raised when the School Post MCP server cannot be reached or times out."""


@dataclass
class _SessionHandle:
    household_id: str
    session: ClientSession
    stop_event: asyncio.Event
    worker_future: Future[Any]


class MCPClientManager:
    """
    Manages one persistent stdio MCP ClientSession per household_id across requests,
    avoiding spawning a new subprocess for every chat message.
    """

    def __init__(
        self,
        db_path: str,
        chroma_path: str,
        python_executable: str = sys.executable,
        server_module: str = "app.mcp_server",
        call_timeout: float = 15.0,
        startup_timeout: float = 15.0,
    ) -> None:
        self.db_path = (
            db_path if db_path == ":memory:" else str(Path(db_path).resolve())
        )
        self.chroma_path = (
            chroma_path
            if chroma_path == ":memory:"
            else str(Path(chroma_path).resolve())
        )
        self.python_executable = python_executable
        self.server_module = server_module
        self.call_timeout = call_timeout
        self.startup_timeout = startup_timeout
        self.session_starts: int = 0

        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(
            target=self._run_loop, name="mcp-client-loop", daemon=True
        )
        self._thread.start()
        self._lock = threading.Lock()
        self._sessions: dict[str, _SessionHandle] = {}

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def _build_server_params(self, household_id: str) -> StdioServerParameters:
        backend_dir = str(Path(__file__).resolve().parent.parent)
        env = dict(os.environ)
        env.update(
            {
                "PYTHONUNBUFFERED": "1",
                "PYTHONUTF8": "1",
                "PYTHONPATH": backend_dir,
                "SCHOOLPOST_DB_PATH": self.db_path,
                "SCHOOLPOST_CHROMA_PATH": self.chroma_path,
                "SCHOOLPOST_HOUSEHOLD_ID": household_id,
            }
        )
        return StdioServerParameters(
            command=self.python_executable,
            args=["-m", self.server_module, "--household-id", household_id],
            env=env,
            cwd=backend_dir,
        )

    async def _session_worker(
        self,
        household_id: str,
        ready_future: Future[tuple[ClientSession, asyncio.Event]],
    ) -> None:
        stop_event = asyncio.Event()
        params = self._build_server_params(household_id)
        try:
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    if not ready_future.done():
                        ready_future.set_result((session, stop_event))
                    await stop_event.wait()
        except Exception as exc:
            if not ready_future.done():
                ready_future.set_exception(exc)

    def _ensure_session(self, household_id: str) -> ClientSession:
        with self._lock:
            existing = self._sessions.get(household_id)
            if existing is not None and not existing.worker_future.done():
                return existing.session

            ready_future: Future[tuple[ClientSession, asyncio.Event]] = Future()
            worker_future = asyncio.run_coroutine_threadsafe(
                self._session_worker(household_id, ready_future),
                self._loop,
            )
            try:
                session, stop_event = ready_future.result(timeout=self.startup_timeout)
            except Exception as exc:
                worker_future.cancel()
                raise MCPUnavailableError(
                    f"Could not start MCP server: {exc}"
                ) from exc

            self.session_starts += 1
            self._sessions[household_id] = _SessionHandle(
                household_id=household_id,
                session=session,
                stop_event=stop_event,
                worker_future=worker_future,
            )
            return session

    def _drop_session(self, household_id: str) -> None:
        with self._lock:
            handle = self._sessions.pop(household_id, None)
        if handle is not None:
            self._loop.call_soon_threadsafe(handle.stop_event.set)

    def list_tools(self, household_id: str) -> list[str]:
        session = self._ensure_session(household_id)

        async def _list() -> list[str]:
            res = await session.list_tools()
            return [t.name for t in res.tools]

        try:
            return asyncio.run_coroutine_threadsafe(_list(), self._loop).result(
                timeout=self.call_timeout
            )
        except Exception as exc:
            self._drop_session(household_id)
            raise MCPUnavailableError(f"MCP list_tools failed: {exc}") from exc

    def call_tool(
        self,
        household_id: str,
        tool_name: str,
        arguments: Optional[dict[str, Any]] = None,
        timeout: Optional[float] = None,
    ) -> dict[str, Any]:
        session = self._ensure_session(household_id)
        effective_timeout = timeout or self.call_timeout

        async def _call() -> Any:
            return await session.call_tool(tool_name, arguments or {})

        try:
            result = asyncio.run_coroutine_threadsafe(_call(), self._loop).result(
                timeout=effective_timeout
            )
        except Exception as exc:
            self._drop_session(household_id)
            raise MCPUnavailableError(
                f"MCP tool '{tool_name}' failed or timed out: {exc}"
            ) from exc

        if getattr(result, "isError", False):
            text = ""
            for block in getattr(result, "content", []) or []:
                text += getattr(block, "text", "")
            raise MCPUnavailableError(
                f"MCP tool '{tool_name}' returned error: {text or 'unknown error'}"
            )

        structured = getattr(result, "structuredContent", None)
        if isinstance(structured, dict):
            return structured

        for block in getattr(result, "content", []) or []:
            raw_text = getattr(block, "text", None)
            if raw_text:
                try:
                    parsed = json.loads(raw_text)
                    if isinstance(parsed, dict):
                        return parsed
                except json.JSONDecodeError:
                    return {"text": raw_text}
        return {}

    def close_all(self) -> None:
        with self._lock:
            handles = list(self._sessions.values())
            self._sessions.clear()

        for h in handles:
            try:
                self._loop.call_soon_threadsafe(h.stop_event.set)
                h.worker_future.result(timeout=3.0)
            except Exception:
                pass

        if self._loop.is_running():
            self._loop.call_soon_threadsafe(self._loop.stop)
            self._thread.join(timeout=2.0)
