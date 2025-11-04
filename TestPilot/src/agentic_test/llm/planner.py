from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

from agentic_test.types import TestPlan, Action
from agentic_test.llm.llm_client import LLMClientFactory, LLMClient
from agentic_test.llm.prompts import SYSTEM_PLANNER, FEWSHOT_GOOGLE

log = logging.getLogger(__name__)


def _fewshot_messages() -> List[Dict[str, Any]]:
    msgs: List[Dict[str, Any]] = [{"role": "system", "content": SYSTEM_PLANNER}]
    for eg in FEWSHOT_GOOGLE:
        msgs.append({"role": "user", "content": eg["user"]})
        msgs.append({"role": "assistant", "content": json.dumps(eg["assistant"], ensure_ascii=False)})
    return msgs


def _post_process(plan: TestPlan) -> TestPlan:
    """
    Heuristics:
    - After a fill, if next step isn’t a click/press_key, inject press_key=Enter.
    - For wait_for without target, make it a timed wait via timeout_ms.
    """
    steps: List[Action] = list(plan.steps)
    out: List[Action] = []
    i = 0
    while i < len(steps):
        cur = steps[i]
        out.append(cur)

        if cur.type == "fill":
            next_type = steps[i + 1].type if i + 1 < len(steps) else None
            if next_type not in ("click", "press_key"):
                out.append(Action(type="press_key", value="Enter"))

        if cur.type == "wait_for" and (not cur.target):
            cur.timeout_ms = cur.timeout_ms or 1000

        i += 1

    return TestPlan(steps=out)


def plan_from_instructions(
    instructions_text: str,
    *,
    # Option A: pass a ready client (what your graph.py does)
    client: Optional[LLMClient] = None,
    # Option B: factory params (if no client provided)
    provider: Optional[str] = None,
    model: Optional[str] = None,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    azure_endpoint: Optional[str] = None,
    api_version: Optional[str] = None,
    temperature: float = 0.2,
    # Accept and ignore extras (e.g., locator_library) passed by graph.py
    **_ignored: Any,
) -> TestPlan:
    """
    Build a minimal JSON plan with an LLM, then apply small heuristics to stabilize it.
    Supports either a provided `client` or (provider/model/api_key...) to construct one.
    """
    if client is None:
        if not (provider and model and api_key):
            raise ValueError(
                "plan_from_instructions: provide either `client` or (provider, model, api_key)."
            )
        client = LLMClientFactory.create(
            provider=provider,
            model=model,
            api_key=api_key,
            base_url=base_url,
            azure_endpoint=azure_endpoint,
            api_version=api_version,
            temperature=temperature,
        )

    messages = _fewshot_messages()
    messages.append({"role": "user", "content": instructions_text})

    raw = client.chat(messages)  # string JSON expected
    try:
        data = json.loads(raw)
    except Exception:
        log.exception("Planner LLM did not return valid JSON. Raw: %r", raw[:4000])
        data = {
            "steps": [
                {"type": "navigate", "target": "https://www.google.com/ncr"},
                {"type": "fill", "target": "google.search_input", "value": "playwright"},
                {"type": "press_key", "value": "Enter"},
                {"type": "wait_for", "target": "google.results_container", "timeout_ms": 6000},
                {"type": "assert_text", "target": "google.result_heading", "value": "Playwright"},
                {"type": "screenshot"},
            ]
        }

    try:
        plan = TestPlan.model_validate(data)
    except Exception:
        log.exception("Planner JSON did not match schema. Using minimal fallback.")
        plan = TestPlan.model_validate({
            "steps": [{"type": "wait_for", "timeout_ms": 1000}, {"type": "screenshot"}]
        })

    return _post_process(plan)


# ---- Back-compat wrappers used by your graph.py ---------------------------------

def plan_actions(*, instructions_text: str, **kwargs: Any) -> TestPlan:
    """Back-compat wrapper → supports `client=...` and/or factory args."""
    return plan_from_instructions(instructions_text=instructions_text, **kwargs)

def replan_actions(*, failed_step_summary: str, **kwargs: Any) -> TestPlan:
    """
    Minimal replan: re-run planning using either the original instructions_text
    (if provided in kwargs) or the failure summary.
    """
    instructions = kwargs.pop("instructions_text", "") or failed_step_summary
    return plan_from_instructions(instructions_text=instructions, **kwargs)
