from __future__ import annotations

import os
from typing import List, Optional
from pydantic import BaseModel, Field


class RetryConfig(BaseModel):
    """Backoff/retry policy for flaky steps."""
    max_attempts: int = 2
    base_ms: int = 300
    factor: float = 2.0
    max_ms: int = 2500


class Timeouts(BaseModel):
    """High-level timeouts (executor/MCP may map these to finer knobs)."""
    action_ms: int = 8000
    navigation_ms: int = 12000
    assertion_ms: int = 6000


class ModelConfig(BaseModel):
    """LLM provider configuration (adapter is selected via `provider`)."""
    provider: str = "openai"                 # openai | openai_compatible | azure_openai | anthropic | gemini
    model: str = "gpt-4o-mini"
    temperature: float = 0.2
    seed: Optional[int] = None

    # OpenAI-compatible extras
    base_url: Optional[str] = None

    # Azure OpenAI extras
    azure_endpoint: Optional[str] = None
    api_version: Optional[str] = None

    # Which env var holds the API key for this provider
    api_key_env: str = "OPENAI_API_KEY"


class FrameworkConfig(BaseModel):
    """Top-level framework knobs."""
    retries: RetryConfig = Field(default_factory=RetryConfig)
    timeouts: Timeouts = Field(default_factory=Timeouts)
    model: ModelConfig = Field(default_factory=ModelConfig)

    # Policy for when to take screenshots: e.g., ["failure", "step_end", "plan_built"]
    screenshot_on: List[str] = Field(default_factory=lambda: ["failure", "step_end"])

    # Where JSONL logs are written relative to the run dir
    log_jsonl_path: str = "events.jsonl"


# -------------------------- Env loader helpers -------------------------------

def _getenv(name: str, default: Optional[str] = None) -> Optional[str]:
    v = os.getenv(name)
    return v if v is not None and v != "" else default


def _getenv_int(name: str, default: int) -> int:
    v = _getenv(name)
    try:
        return int(v) if v is not None else default
    except Exception:
        return default


def _getenv_float(name: str, default: float) -> float:
    v = _getenv(name)
    try:
        return float(v) if v is not None else default
    except Exception:
        return default


def _getenv_list(name: str, default: List[str]) -> List[str]:
    v = _getenv(name)
    if v is None:
        return default
    parts = [p.strip() for p in v.split(",")]
    return [p for p in parts if p]


def load_config_from_env() -> FrameworkConfig:
    """
    Build a FrameworkConfig from environment variables.
    Common vars:
      LLM_PROVIDER, MODEL, MODEL_TEMPERATURE, MODEL_SEED
      OPENAI_BASE_URL, AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_API_VERSION
      LLM_API_KEY_ENV (name of the env var that actually stores the key)
      RETRIES_MAX_ATTEMPTS, RETRY_BASE_MS, RETRY_FACTOR, RETRY_MAX_MS
      TIMEOUT_ACTION_MS, TIMEOUT_NAV_MS, TIMEOUT_ASSERT_MS
      SCREENSHOT_ON (comma-separated), LOG_JSONL_PATH
    """
    retries = RetryConfig(
        max_attempts=_getenv_int("RETRIES_MAX_ATTEMPTS", 2),
        base_ms=_getenv_int("RETRY_BASE_MS", 300),
        factor=_getenv_float("RETRY_FACTOR", 2.0),
        max_ms=_getenv_int("RETRY_MAX_MS", 2500),
    )

    timeouts = Timeouts(
        action_ms=_getenv_int("TIMEOUT_ACTION_MS", 8000),
        navigation_ms=_getenv_int("TIMEOUT_NAV_MS", 12000),
        assertion_ms=_getenv_int("TIMEOUT_ASSERT_MS", 6000),
    )

    model = ModelConfig(
        provider=_getenv("LLM_PROVIDER", "openai"),
        model=_getenv("MODEL", "gpt-4o-mini"),
        temperature=_getenv_float("MODEL_TEMPERATURE", 0.2),
        seed=_getenv_int("MODEL_SEED", 0) if _getenv("MODEL_SEED") else None,
        base_url=_getenv("OPENAI_BASE_URL"),
        azure_endpoint=_getenv("AZURE_OPENAI_ENDPOINT"),
        api_version=_getenv("AZURE_OPENAI_API_VERSION"),
        api_key_env=_getenv("LLM_API_KEY_ENV", "OPENAI_API_KEY"),
    )

    cfg = FrameworkConfig(
        retries=retries,
        timeouts=timeouts,
        model=model,
        screenshot_on=_getenv_list("SCREENSHOT_ON", ["failure", "step_end"]),
        log_jsonl_path=_getenv("LOG_JSONL_PATH", "events.jsonl") or "events.jsonl",
    )
    return cfg
