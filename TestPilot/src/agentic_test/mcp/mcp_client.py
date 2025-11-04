from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Dict, Optional, Protocol


class MCPTransport(Protocol):
    def call(self, tool: str, args: Dict[str, Any]) -> Dict[str, Any]: ...


@dataclass
class NoopTransport:
    run_dir: str
    def call(self, tool: str, args: Dict[str, Any]) -> Dict[str, Any]:
        if tool == "browser_take_screenshot":
            path = args.get("filename") or os.path.join(self.run_dir, "snap-page.png")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(b"")
            return {"ok": True, "action": tool, "path": path}
        out = {"ok": True, "action": tool}
        out.update(args)
        return out


def _ensure_ok(payload: Dict[str, Any], default_ok: bool = True) -> Dict[str, Any]:
    if not isinstance(payload, dict):
        return {"ok": default_ok, "result": payload}
    if "ok" not in payload and "error" not in payload:
        payload = {**payload, "ok": default_ok}
    return payload


def _from_eval(payload: Dict[str, Any], default_ok: bool = True) -> Dict[str, Any]:
    if not isinstance(payload, dict):
        return {"ok": default_ok, "result": payload}
    if "result" in payload:
        inner = payload["result"]
        if isinstance(inner, dict):
            if "ok" in inner or "error" in inner:
                return inner
            return {"ok": default_ok, **inner}
        return {"ok": default_ok, "result": inner}
    return _ensure_ok(payload, default_ok=default_ok)


def _escape_js_str(s: str) -> str:
    return s.replace("\\", "\\\\").replace("'", "\\'")


def _pick_query(by: str) -> str:
    by = (by or "css").lower()
    return "document.querySelector"


@dataclass
class PlaywrightMCPClient:
    run_dir: str
    transport: Optional[MCPTransport] = None

    def __post_init__(self):
        if self.transport is None:
            self.transport = NoopTransport(self.run_dir)

    def navigate(self, url: str, *, timeout_ms: Optional[int] = None) -> Dict[str, Any]:
        resp = self.transport.call("browser_navigate", {"url": url})
        return _ensure_ok(resp)

    def wait_for(self, selector: str = "", *, by: str = "css", timeout_ms: Optional[int] = None) -> Dict[str, Any]:
        if selector:
            seconds = max(0.1, (timeout_ms or 6000) / 1000.0)
            js = _js_wait_for_selector(selector, by=by, timeout_s=seconds)
            resp = self.transport.call("browser_evaluate", {"function": js})
            return _from_eval(resp)
        seconds = max(0.1, (timeout_ms or 1000) / 1000.0)
        resp = self.transport.call("browser_wait_for", {"time": seconds})
        return _ensure_ok(resp)

    def screenshot(self, path: str, *, full_page: bool = True) -> Dict[str, Any]:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        resp = self.transport.call("browser_take_screenshot", {"filename": path, "fullPage": bool(full_page)})
        return _ensure_ok(resp)

    # ---- JS fallbacks ------------------------------------------------

    def click(self, selector: str, *, by: str = "css", timeout_ms: Optional[int] = None) -> Dict[str, Any]:
        js = _js_click(selector, by=by)
        resp = self.transport.call("browser_evaluate", {"function": js})
        return _from_eval(resp)

    def fill(self, selector: str, text: str, *, by: str = "css", timeout_ms: Optional[int] = None) -> Dict[str, Any]:
        js = _js_fill(selector, text, by=by)
        resp = self.transport.call("browser_evaluate", {"function": js})
        return _from_eval(resp)

    def select(self, selector: str, value: str, *, by: str = "css", timeout_ms: Optional[int] = None) -> Dict[str, Any]:
        js = _js_select(selector, value, by=by)
        resp = self.transport.call("browser_evaluate", {"function": js})
        return _from_eval(resp)

    def hover(self, selector: str, *, by: str = "css", timeout_ms: Optional[int] = None) -> Dict[str, Any]:
        js = _js_hover(selector, by=by)
        resp = self.transport.call("browser_evaluate", {"function": js})
        return _from_eval(resp)

    def assert_text(self, selector: str, expected: str, *, by: str = "css", timeout_ms: Optional[int] = None) -> Dict[str, Any]:
        js = _js_assert_text(selector, expected, by=by)
        resp = self.transport.call("browser_evaluate", {"function": js})
        return _from_eval(resp)

    # ---- Native key press --------------------------------------------

    def press_key(self, key: str) -> Dict[str, Any]:
        """Send a key to the active element (e.g., 'Enter', 'Escape')."""
        resp = self.transport.call("browser_press_key", {"key": key})
        return _ensure_ok(resp)


def _js_click(selector: str, *, by: str = "css") -> str:
    q = _pick_query(by); sel = _escape_js_str(selector)
    return (
        "() => {\n"
        "  const el = (" + q + ")('" + sel + "');\n"
        "  if (!el) return { ok: false, error: 'click: element not found' };\n"
        "  el.scrollIntoView({ block: 'center', inline: 'center' });\n"
        "  el.click();\n"
        "  return { ok: true };\n"
        "}"
    )

def _js_fill(selector: str, text: str, *, by: str = "css") -> str:
    q = _pick_query(by); sel = _escape_js_str(selector); t = _escape_js_str(text)
    return (
        "() => {\n"
        "  const el = (" + q + ")('" + sel + "');\n"
        "  if (!el) return { ok: false, error: 'fill: element not found' };\n"
        "  el.focus();\n"
        "  el.value = '';\n"
        "  el.dispatchEvent(new Event('input', { bubbles: true }));\n"
        "  el.value = '" + t + "';\n"
        "  el.dispatchEvent(new Event('input', { bubbles: true }));\n"
        "  return { ok: true };\n"
        "}"
    )

def _js_select(selector: str, value: str, *, by: str = "css") -> str:
    q = _pick_query(by); sel = _escape_js_str(selector); val = _escape_js_str(value)
    return (
        "() => {\n"
        "  const el = (" + q + ")('" + sel + "');\n"
        "  if (!el) return { ok: false, error: 'select: element not found' };\n"
        "  if (el.tagName !== 'SELECT') return { ok: false, error: 'select: not a <select> element' };\n"
        "  let found = false;\n"
        "  for (const opt of el.options) {\n"
        "    if (opt.value === '" + val + "' || opt.text.trim() === '" + val + "') {\n"
        "      el.value = opt.value; found = true; break;\n"
        "    }\n"
        "  }\n"
        "  if (!found) return { ok: false, error: 'select: option not found' };\n"
        "  el.dispatchEvent(new Event('input', { bubbles: true }));\n"
        "  el.dispatchEvent(new Event('change', { bubbles: true }));\n"
        "  return { ok: true };\n"
        "}"
    )

def _js_hover(selector: str, *, by: str = "css") -> str:
    q = _pick_query(by); sel = _escape_js_str(selector)
    return (
        "() => {\n"
        "  const el = (" + q + ")('" + sel + "');\n"
        "  if (!el) return { ok: false, error: 'hover: element not found' };\n"
        "  el.scrollIntoView({ block: 'center', inline: 'center' });\n"
        "  el.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }));\n"
        "  return { ok: true };\n"
        "}"
    )

def _js_assert_text(selector: str, expected: str, *, by: str = "css") -> str:
    q = _pick_query(by); sel = _escape_js_str(selector); exp = _escape_js_str(expected)
    return (
        "() => {\n"
        "  const el = (" + q + ")('" + sel + "');\n"
        "  if (!el) return { ok: false, error: 'assert_text: element not found' };\n"
        "  const txt = (el.innerText || el.textContent || '').trim();\n"
        "  if (!txt.includes('" + exp + "')) {\n"
        "    return { ok: false, error: 'assert_text: expected substring not found', actual: txt };\n"
        "  }\n"
        "  return { ok: true };\n"
        "}"
    )

def _js_wait_for_selector(selector: str, *, by: str = "css", timeout_s: float = 6.0) -> str:
    q = _pick_query(by); sel = _escape_js_str(selector); ms = int(max(0, timeout_s) * 1000)
    return (
        "() => {\n"
        "  const start = Date.now();\n"
        "  const timeout = " + str(ms) + ";\n"
        "  const sleep = (ms) => new Promise(r => setTimeout(r, ms));\n"
        "  const loop = async () => {\n"
        "    while (Date.now() - start < timeout) {\n"
        "      const el = (" + q + ")('" + sel + "');\n"
        "      if (el) return { ok: true };\n"
        "      await sleep(50);\n"
        "    }\n"
        "    return { ok: false, error: 'wait_for: timeout for selector' };\n"
        "  };\n"
        "  return loop();\n"
        "}"
    )
