#!/usr/bin/env python
from __future__ import annotations

import argparse
import asyncio
import logging
import os
from pathlib import Path

from agentic_test.mcp.stdio_transport import PlaywrightMCP


def setup_logging() -> None:
    level = os.environ.get("LOGLEVEL", "INFO").upper()
    logging.basicConfig(
        level=getattr(logging, level, logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    # Quieten very chatty libraries unless debugging
    if level != "DEBUG":
        logging.getLogger("mcp").setLevel(logging.WARNING)


async def run_google_search(query: str, *, headless: bool = True) -> None:
    log = logging.getLogger("google_demo")

    # Where Playwright MCP and our script will write artifacts
    run_root = Path(os.environ.get("RUN_DIR", "runs"))
    run_root.mkdir(parents=True, exist_ok=True)

    # Launch the Playwright MCP server via stdio (npx) and open a session
    mcp = PlaywrightMCP(output_dir=str(run_root), headless=headless)

    async with mcp.session():
        log.info("Navigating to Google…")
        await mcp.navigate("https://www.google.com/ncr")

        # Type into the search box and press Enter using page.evaluate()
        log.info("Submitting query: %r", query)
        js = f"""
() => {{
  const box = document.querySelector('textarea[name="q"], input[name="q"]');
  if (!box) return;
  box.focus();
  // Clear any prefill so the demo is deterministic
  box.value = "";
  box.dispatchEvent(new Event('input', {{ bubbles: true }}));
  // Type the query
  for (const ch of {query!r}) {{
    box.value += ch;
    box.dispatchEvent(new Event('input', {{ bubbles: true }}));
  }}
  // Press Enter to submit
  const e = new KeyboardEvent('keydown', {{ key: 'Enter' }});
  box.dispatchEvent(e);
}}
"""
        await mcp.evaluate(js)

        # Simple waits: a small fixed delay, then look for common UI text
        log.info("Waiting for results page…")
        await mcp.wait_for(time=1.0)
        # 'All' tab text appears on most English SERPs
        await mcp.wait_for(text="All")

        # Take a full-page screenshot for the demo
        shot_name = "google-results.png"
        await mcp.take_screenshot(filename=shot_name, fullPage=True)
        print(f"[OK] Screenshot saved → {run_root / shot_name}")


def main() -> None:
    setup_logging()
    parser = argparse.ArgumentParser(description="Google Search demo via Playwright MCP (stdio).")
    parser.add_argument("query", nargs="?", default=os.environ.get("GOOGLE_QUERY", "playwright mcp"),
                        help="Search query (default: %(default)s or $GOOGLE_QUERY)")
    parser.add_argument("--headed", action="store_true", help="Run in headed mode (show the browser).")
    args = parser.parse_args()

    try:
        asyncio.run(run_google_search(args.query, headless=not args.headed))
    except KeyboardInterrupt:
        print("\n[WARN] Interrupted by user.")
    except Exception as e:
        logging.getLogger("google_demo").exception("Demo failed: %s", e)
        raise SystemExit(1) from e


if __name__ == "__main__":
    main()
