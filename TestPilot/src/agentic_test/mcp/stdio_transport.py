from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional, AsyncIterator

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

log = logging.getLogger(__name__)


def _content_to_dict(result) -> Dict[str, Any]:
    """
    Normalize a tool result to a serializable dict for logs/debugging.
    Prefers `structuredContent` if present. Otherwise concatenates text blocks.
    """
    # Some servers return structured content
    if getattr(result, "structuredContent", None) is not None:
        try:
            # Already a dict-like; return as-is
            return dict(result.structuredContent)  # type: ignore[attr-defined]
        except Exception:
            return {"structuredContent": str(result.structuredContent)}  # type: ignore[attr-defined]

    # Fallback: join any text parts
    text_blocks: List[str] = []
    for c in getattr(result, "content", []) or []:
        if getattr(c, "type", None) == "text":
            text_blocks.append(getattr(c, "text", ""))
    out: Dict[str, Any] = {}
    if text_blocks:
        out["text"] = "\n".join(text_blocks)
    return out


class PlaywrightMCP:
    """
    Minimal stdio client for the official Playwright MCP server.

    - Launches the server via `npx -y @playwright/mcp@latest` (or your custom args)
    - Talks JSON-RPC over stdio using the MCP Python SDK
    - Exposes a few convenience methods (navigate, wait_for, take_screenshot, evaluate)

    NOTE:
    - Ensure Node >= 18 and `npx` are on PATH.
    - First run might download the npm package; using `-y` suppresses the prompt.
    """

    def __init__(
        self,
        *,
        command: str = "npx",
        args: Optional[List[str]] = None,
        env: Optional[Dict[str, str]] = None,
        output_dir: Optional[str] = None,
        headless: bool = True,
        extra_args: Optional[List[str]] = None,
    ) -> None:
        # Where screenshots/traces go (the server also writes here)
        run_dir = output_dir or os.environ.get("RUN_DIR", "runs")
        os.makedirs(run_dir, exist_ok=True)

        # Build default npx args if the caller didn't pass custom ones.
        # Use "-y" to auto-accept first-run prompt; pin to @latest by default.
        base_args: List[str] = ["-y", "@playwright/mcp@latest"]
        if headless:
            base_args.append("--headless")
        base_args += ["--output-dir", run_dir]
        if extra_args:
            base_args += extra_args

        # Preserve user's environment so PATH (node/npx) works.
        env_vars = os.environ.copy()
        if env:
            env_vars.update(env)

        # Helpful early checks (log warnings instead of raising hard failures)
        if shutil.which(command) is None:
            log.warning("Command '%s' not found on PATH. STDIO launch may fail.", command)
        if shutil.which("node") is None:
            log.warning("'node' is not on PATH. Ensure Node.js >= 18 is installed.")
        if shutil.which("npx") is None and command == "npx":
            log.warning("'npx' is not on PATH. Install Node.js or use a local devDependency and set command='node'.")

        self._server_params = StdioServerParameters(
            command=command,
            args=args or base_args,
            env=env_vars,
        )
        self._session: Optional[ClientSession] = None

    @asynccontextmanager
    async def session(self) -> AsyncIterator[ClientSession]:
        """
        Start the MCP server as a subprocess and yield a live ClientSession.
        The server stops automatically on context exit.
        """
        log_level = os.environ.get("LOGLEVEL", "INFO").upper()
        logging.basicConfig(
            level=getattr(logging, log_level, logging.INFO),
            format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        )

        cmd = self._server_params.command
        arg_str = " ".join(self._server_params.args)
        log.info("Starting Playwright MCP (stdio)… cmd=%s %s", cmd, arg_str)

        async with stdio_client(self._server_params) as (read, write):
            async with ClientSession(read, write) as s:
                # Perform MCP handshake
                await s.initialize()
                tools = [t.name for t in (await s.list_tools()).tools]
                log.info("MCP initialized. Tools available: %s", tools)

                try:
                    self._session = s
                    yield s
                finally:
                    self._session = None
                    log.info("MCP session closed.")

    async def call(self, tool: str, **kwargs) -> Dict[str, Any]:
        """
        Call a Playwright MCP tool and return a normalized dict result.
        """
        if not self._session:
            raise RuntimeError("No active MCP session. Use within 'async with PlaywrightMCP.session()'.")

        log.info("→ tools/call: %s %s", tool, kwargs)
        result = await self._session.call_tool(tool, arguments=kwargs)
        payload = _content_to_dict(result)
        # Bound the log size to avoid giant blobs
        try:
            log.debug("← result: %s", json.dumps(payload, ensure_ascii=False)[:2000])
        except Exception:
            log.debug("← result (non-JSON-serializable)")
        return payload

    # ---------------- Convenience wrappers ----------------

    async def navigate(self, url: str) -> Dict[str, Any]:
        """
        Navigate to a URL.
        Tool: browser_navigate
        """
        return await self.call("browser_navigate", url=url)

    async def wait_for(
        self,
        *,
        text: Optional[str] = None,
        textGone: Optional[str] = None,
        time: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Wait with simple conditions:
          - text: wait until the text appears
          - textGone: wait until the text disappears
          - time: wait for N seconds (float)
        Tool: browser_wait_for
        """
        args: Dict[str, Any] = {}
        if text:
            args["text"] = text
        if textGone:
            args["textGone"] = textGone
        if time is not None:
            args["time"] = time
        return await self.call("browser_wait_for", **args)

    async def take_screenshot(
        self,
        *,
        filename: Optional[str] = None,
        fullPage: bool = False,
    ) -> Dict[str, Any]:
        """
        Take a screenshot (page by default).
        Tool: browser_take_screenshot
        """
        args: Dict[str, Any] = {}
        if filename:
            args["filename"] = filename
        if fullPage:
            args["fullPage"] = True
        return await self.call("browser_take_screenshot", **args)

    async def evaluate(self, function_src: str) -> Dict[str, Any]:
        """
        Evaluate JavaScript in the page context.
        Pass a string like "() => { /* code */ }".
        Tool: browser_evaluate
        """
        return await self.call("browser_evaluate", **{"function": function_src})
