from __future__ import annotations

import logging
import os
from typing import Any, Dict, Optional, Tuple

from agentic_test.types import Action
from agentic_test.mcp.mcp_client import PlaywrightMCPClient
from agentic_test.locators.schema import LocatorLibrary, Locator

log = logging.getLogger(__name__)


def _resolve_locator(lib: LocatorLibrary, locator_id: Optional[str]) -> Optional[Locator]:
    if not locator_id:
        return None
    lid = locator_id
    if hasattr(lib, "locators") and isinstance(lib.locators, dict) and lid in lib.locators:
        return lib.locators[lid]
    if "." in lid:
        tail = lid.split(".")[-1]
        if tail in lib.locators:
            return lib.locators[tail]
    return None


def _selector_tuple(loc: Locator) -> Tuple[str, str]:
    by = getattr(loc, "by", "css") or "css"
    return loc.selector, by


def execute_action(action: Action, pw: PlaywrightMCPClient, locator_lib: LocatorLibrary, *, run_dir: str) -> Dict[str, Any]:
    try:
        t = action.type

        if t == "navigate":
            if not action.target:
                return {"ok": False, "error": "navigate: missing URL"}
            return pw.navigate(action.target)

        if t == "wait_for":
            if not action.target:
                seconds = (action.timeout_ms or 1000) / 1000.0
                return pw.wait_for(selector="", timeout_ms=int(seconds * 1000))
            loc = _resolve_locator(locator_lib, action.target)
            if not loc:
                return {"ok": False, "error": f"wait_for: unknown locator id: {action.target or '(none)'}"}
            selector, by = _selector_tuple(loc)
            return pw.wait_for(selector=selector, by=by, timeout_ms=action.timeout_ms)

        if t == "click":
            loc = _resolve_locator(locator_lib, action.target)
            if not loc:
                return {"ok": False, "error": f"click: unknown locator id: {action.target or '(none)'}"}
            selector, by = _selector_tuple(loc)
            return pw.click(selector, by=by, timeout_ms=action.timeout_ms)

        if t == "fill":
            loc = _resolve_locator(locator_lib, action.target)
            if not loc:
                return {"ok": False, "error": f"fill: unknown locator id: {action.target or '(none)'}"}
            selector, by = _selector_tuple(loc)
            value = action.value or ""
            return pw.fill(selector, value, by=by, timeout_ms=action.timeout_ms)

        if t == "select":
            loc = _resolve_locator(locator_lib, action.target)
            if not loc:
                return {"ok": False, "error": f"select: unknown locator id: {action.target or '(none)'}"}
            selector, by = _selector_tuple(loc)
            value = action.value or ""
            return pw.select(selector, value, by=by, timeout_ms=action.timeout_ms)

        if t == "hover":
            loc = _resolve_locator(locator_lib, action.target)
            if not loc:
                return {"ok": False, "error": f"hover: unknown locator id: {action.target or '(none)'}"}
            selector, by = _selector_tuple(loc)
            return pw.hover(selector, by=by, timeout_ms=action.timeout_ms)

        if t == "press_key":
            key = (action.value or "Enter").strip()
            return pw.press_key(key)

        if t == "assert_visible":
            loc = _resolve_locator(locator_lib, action.target)
            if not loc:
                return {"ok": False, "error": f"assert_visible: unknown locator id: {action.target or '(none)'}"}
            selector, by = _selector_tuple(loc)
            return pw.wait_for(selector=selector, by=by, timeout_ms=action.timeout_ms or 6000)

        if t == "assert_text":
            loc = _resolve_locator(locator_lib, action.target)
            if not loc:
                return {"ok": False, "error": f"assert_text: unknown locator id: {action.target or '(none)'}"}
            selector, by = _selector_tuple(loc)
            expect = action.value or ""
            return pw.assert_text(selector, expect, by=by, timeout_ms=action.timeout_ms)

        if t == "screenshot":
            shot_path = os.path.join(run_dir, "page.png")
            return pw.screenshot(shot_path, full_page=True)

        if t == "custom":
            return {"ok": True, "note": "custom action passthrough"}

        return {"ok": False, "error": f"unknown action type: {t}"}

    except Exception as e:
        log.exception("executor error on %s: %s", action, e)
        return {"ok": False, "error": str(e)}
