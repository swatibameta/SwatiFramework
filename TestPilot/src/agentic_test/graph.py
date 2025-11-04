from __future__ import annotations

import os
from typing import Optional

from langgraph.graph import StateGraph, START, END

from agentic_test.types import RunState, Artifact, TestPlan
from agentic_test.locators.loader import load_locators
from agentic_test.llm.llm_client import make_client, LLMClient
from agentic_test.llm.planner import plan_actions, replan_actions
from agentic_test.mcp.mcp_client import PlaywrightMCPClient, MCPTransport
from agentic_test.executor import execute_action
from agentic_test.utils import write_jsonl


def _log(run_dir: str, event: dict) -> None:
    write_jsonl(os.path.join(run_dir, "events.jsonl"), event)


def _insert_patch(plan: TestPlan, at_index: int, patch: TestPlan) -> None:
    """Insert small replan steps before the failing step."""
    if not patch or not patch.steps:
        return
    plan.steps[at_index:at_index] = patch.steps


def build_graph(
    *,
    run_dir: str,
    locator_path_or_glob: str,
    provider: str = "openai",
    model: str = "gpt-4o-mini",
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    azure_endpoint: Optional[str] = None,
    api_version: Optional[str] = None,
    max_attempts_per_step: int = 2,
    enable_replanning: bool = True,
    # NEW: inject a pre-started MCP transport so we reuse one browser session
    mcp_transport: Optional[MCPTransport] = None,
) -> StateGraph:
    """
    Create a LangGraph that: parse → execute → (heal|continue) loop.

    - Provide a single, already-started `mcp_transport` (e.g., StdioAdapter) to reuse one
      Playwright MCP session across the entire run. If omitted, a Noop transport is used.
    - `locator_path_or_glob` can be a JSON file, a directory, or a glob.
    """
    os.makedirs(run_dir, exist_ok=True)

    # Load locator library once
    locator_lib = load_locators(locator_path_or_glob)

    # Planner client (provider-agnostic)
    llm: LLMClient = make_client(
        provider=provider,
        model=model,
        api_key=api_key,
        base_url=base_url,
        azure_endpoint=azure_endpoint,
        api_version=api_version,
    )

    # Reuse a single MCP client for the whole run
    pw = PlaywrightMCPClient(run_dir=run_dir, transport=mcp_transport)

    sg = StateGraph(RunState)

    # ---- Nodes ----------------------------------------------------------------

    def parse_node(state: RunState) -> RunState:
        plan = plan_actions(
            client=llm,
            instructions_text=state.instructions_text,
            locator_library=locator_lib.model_dump(),
        )
        state.plan = plan
        _log(run_dir, {"event": "plan_built", "steps": [s.model_dump() for s in plan.steps]})
        return state

    def execute_node(state: RunState) -> RunState:
        assert state.plan is not None, "plan must be built before execute"
        idx = state.current_index

        if idx >= len(state.plan.steps):
            state.success = True
            _log(run_dir, {"event": "run_complete", "ok": True})
            return state

        step = state.plan.steps[idx]

        # Execute the step using the shared MCP client
        result = execute_action(step, pw, locator_lib, run_dir=run_dir)
        _log(run_dir, {"event": "step_result", "index": idx, "action": step.model_dump(), "result": result})

        if result.get("ok"):
            # Try to capture a step-end screenshot for observability
            snap_path = os.path.join(run_dir, f"step-{idx:03d}.png")
            try:
                pw.screenshot(snap_path)
                state.artifacts.append(Artifact(kind="screenshot", path=snap_path))
            except Exception:
                pass

            state.current_index += 1
            state.attempts_for_step = 0
            state.last_error = None
            return state

        # failure bookkeeping
        state.last_error = result.get("error", "step failed")
        state.attempts_for_step += 1
        return state

    def heal_node(state: RunState) -> RunState:
        if not enable_replanning or state.plan is None:
            return state

        idx = state.current_index
        if idx >= len(state.plan.steps):
            return state

        failed_action = state.plan.steps[idx]
        patch = replan_actions(
            client=llm,
            failed_action=failed_action,
            error_text=state.last_error or "",
            locator_library=locator_lib.model_dump(),
            dom_hint=None,
            max_new_steps=2,
        )
        if patch.steps:
            _insert_patch(state.plan, idx, patch)
            _log(run_dir, {
                "event": "step_replanned",
                "index": idx,
                "patch": [s.model_dump() for s in patch.steps],
                "reason": state.last_error,
            })
        return state

    # ---- Conditional routing --------------------------------------------------

    def route_after_execute(state: RunState):
        if state.success:
            return END
        if state.last_error:
            if state.attempts_for_step <= max_attempts_per_step:
                return "heal" if enable_replanning else "execute"
            _log(run_dir, {"event": "run_complete", "ok": False, "error": state.last_error})
            return END
        return "execute"

    # ---- Wire up the graph ----------------------------------------------------

    sg.add_node("parse", parse_node)
    sg.add_node("execute", execute_node)
    sg.add_node("heal", heal_node)

    sg.add_edge(START, "parse")
    sg.add_edge("parse", "execute")
    sg.add_conditional_edges("execute", route_after_execute, {"execute": "execute", "heal": "heal", END: END})
    sg.add_edge("heal", "execute")

    return sg.compile()
