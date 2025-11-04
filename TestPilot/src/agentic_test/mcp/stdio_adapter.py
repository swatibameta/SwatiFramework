from __future__ import annotations

import asyncio
import logging
import threading
from typing import Any, Dict, List, Optional

from agentic_test.mcp.stdio_transport import PlaywrightMCP
from agentic_test.mcp.mcp_client import MCPTransport

log = logging.getLogger(__name__)


class StdioAdapter(MCPTransport):
    """
    A synchronous MCPTransport that keeps a single Playwright MCP stdio session
    alive in a background asyncio loop. The executor can call .call(...) from
    normal sync code, and this adapter will forward to the async client.

    Lifecycle:
      adapter = StdioAdapter(run_dir="runs/...")
      adapter.start()
      ... use adapter.call("browser_navigate", {"url": "..."}), etc ...
      adapter.close()

    Notes:
    - Starts the official Playwright MCP server via `npx @playwright/mcp` under the hood.
    - All tool calls are serialized through a background loop/thread.
    """

    def __init__(
        self,
        *,
        run_dir: str,
        headless: bool = True,
        extra_args: Optional[List[str]] = None,
    ) -> None:
        self.run_dir = run_dir
        self.headless = headless
        self.extra_args = extra_args or []

        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._stop_ev: Optional[asyncio.Event] = None
        self._ready_ev: Optional[asyncio.Event] = None
        self._mcp: Optional[PlaywrightMCP] = None
        self._started = False

    # ---------------------- Public API ----------------------

    def start(self) -> None:
        """Spin up the event loop + MCP session in a background thread."""
        if self._started:
            return

        self._loop = asyncio.new_event_loop()

        def _runner():
            asyncio.set_event_loop(self._loop)
            self._loop.run_until_complete(self._main())

        self._thread = threading.Thread(target=_runner, name="MCP-STDIO", daemon=True)
        self._thread.start()

        # Wait for session to be ready (up to 30s)
        if not self._wait_ready(timeout=30.0):
            raise RuntimeError("Timed out waiting for Playwright MCP stdio session to be ready.")
        self._started = True
        log.info("StdioAdapter started and ready.")

    def call(self, tool: str, args: Dict[str, Any]) -> Dict[str, Any]:
        """Synchronous wrapper forwarding to the async PlaywrightMCP.call()."""
        if not self._started or not self._loop or not self._mcp:
            raise RuntimeError("StdioAdapter not started. Call .start() first.")
        coro = self._mcp.call(tool, **args)
        fut = asyncio.run_coroutine_threadsafe(coro, self._loop)
        return fut.result(timeout=120)  # generous default timeout

    def close(self) -> None:
        """Signal the background session to stop and join the thread."""
        if not self._loop or not self._thread:
            return
        log.info("Closing StdioAdapter…")
        # Trigger stop event inside the loop
        if self._stop_ev:
            self._loop.call_soon_threadsafe(self._stop_ev.set)
        # Join thread
        self._thread.join(timeout=15.0)
        self._loop = None
        self._thread = None
        self._started = False
        log.info("StdioAdapter closed.")

    # ---------------------- Internals -----------------------

    def _wait_ready(self, timeout: float) -> bool:
        """Block the caller thread until the async session signals 'ready'."""
        import time
        end = time.time() + timeout
        while time.time() < end:
            if self._ready_ev and self._ready_ev.is_set():
                return True
            time.sleep(0.05)
        return False

    async def _main(self) -> None:
        """Create the MCP session and hold it open until stop is signaled."""
        self._stop_ev = asyncio.Event()
        self._ready_ev = asyncio.Event()

        self._mcp = PlaywrightMCP(output_dir=self.run_dir, headless=self.headless, extra_args=self.extra_args)

        try:
            async with self._mcp.session():
                # Signal readiness to the caller thread
                assert self._ready_ev is not None
                self._ready_ev.set()
                # Wait until .close() sets the stop event
                assert self._stop_ev is not None
                await self._stop_ev.wait()
        except Exception as e:
            log.exception("Playwright MCP stdio session crashed: %s", e)
            # Ensure 'ready' is set so the waiter doesn't hang forever
            if self._ready_ev and not self._ready_ev.is_set():
                self._ready_ev.set()
            raise
