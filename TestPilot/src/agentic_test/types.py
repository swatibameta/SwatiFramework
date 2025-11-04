from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, model_validator


# ------------------ Primitive action vocabulary ------------------

ActionType = Literal[
    "navigate",        # target = URL
    "click",           # target = locator id
    "fill",            # target = locator id, value = text
    "select",          # target = locator id, value = option text/value
    "hover",           # target = locator id
    "wait_for",        # target = locator id (optional; empty = timed wait)
    "press_key",       # value = key name (e.g., "Enter", "Escape")
    "assert_visible",  # target = locator id
    "assert_text",     # target = locator id, value = expected text
    "screenshot",      # target = locator id or None for full page
    "custom",          # freeform; handled by executor/MCP extensions
]


class Action(BaseModel):
    """
    One atomic UI action for the executor.

    Fields:
      - type: one of ActionType
      - target: a locator id (from locator library) or URL for 'navigate', or None (e.g., screenshot full page)
      - value: additional value (text to fill, expected text, select option, or key for press_key)
      - timeout_ms: per-action soft timeout hint
      - context: freeform hints for planning/healing (e.g., {"page":"login","hint":"primary submit"})
    """
    type: ActionType
    target: Optional[str] = None
    value: Optional[str] = None
    timeout_ms: Optional[int] = None
    context: Dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _basic_rules(self) -> "Action":
        if self.type == "navigate" and not (self.target and self.target.startswith(("http://", "https://"))):
            pass
        return self


class TestPlan(BaseModel):
    """A short, ordered list of actions the executor should run."""
    steps: List[Action] = Field(default_factory=list)


class Artifact(BaseModel):
    """Recorded artifacts per run (e.g., screenshots)."""
    kind: Literal["screenshot", "trace", "log", "other"] = "screenshot"
    path: str


class RunState(BaseModel):
    """
    LangGraph state for a single test run.
    """
    run_id: str
    instructions_text: str

    plan: Optional[TestPlan] = None
    current_index: int = 0
    attempts_for_step: int = 0
    last_error: Optional[str] = None
    success: bool = False

    artifacts: List[Artifact] = Field(default_factory=list)
