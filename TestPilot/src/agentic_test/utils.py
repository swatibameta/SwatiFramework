from __future__ import annotations

import json
import os
import time
import uuid
from typing import Any


def new_run_id() -> str:
    """Timestamp + short random suffix for easy per-run directories."""
    return time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]


def now_iso() -> str:
    """Compact ISO-like timestamp for logs."""
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def write_jsonl(path: str, obj: Any) -> None:
    """
    Append a single JSON object as a line to `path`, creating parent dirs as needed.
    Uses UTF-8 and ensures_ascii=False for readable logs.
    """
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")
