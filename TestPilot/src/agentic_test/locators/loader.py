from __future__ import annotations

import json
import os
import glob
from typing import Any, Iterable, Dict, List, Optional, Literal

from .schema import LocatorLibrary, Locator


CollisionPolicy = Literal["first", "last", "error"]

__all__ = ["load_locators"]


def _apply_namespace(raw: dict, ns: Optional[str]) -> dict:
    """
    Rewrite a raw mini-library by prefixing ids/page refs/fallbacks with '<ns>.' when ns is provided.

    Expected raw mini-library shape (namespace optional):
    {
      "namespace": "home",
      "pages": { "home": ["banner", "cta"] },
      "locators": { "banner": {...}, "cta": {...} }
    }
    """
    if not ns:
        return raw

    def ns_id(x: str) -> str:
        return x if x.startswith(ns + ".") else f"{ns}.{x}"

    # Rewrite locators map: keys and inner 'id' + fallbacks
    locators = raw.get("locators", {}) or {}
    new_locators: Dict[str, Any] = {}
    for key, meta in locators.items():
        new_key = ns_id(key)
        meta = dict(meta)
        meta["id"] = ns_id(meta.get("id", key))
        if "fallbacks" in meta and isinstance(meta["fallbacks"], list):
            meta["fallbacks"] = [ns_id(fb) for fb in meta["fallbacks"]]
        new_locators[new_key] = meta

    # Rewrite pages arrays
    pages = raw.get("pages", {}) or {}
    new_pages: Dict[str, List[str]] = {}
    for page, ids in pages.items():
        new_pages[page] = [ns_id(i) for i in ids]

    out = dict(raw)
    out["locators"] = new_locators
    out["pages"] = new_pages
    return out


def _load_one_json(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _as_library(raw: dict) -> LocatorLibrary:
    """
    Convert a raw dict to a LocatorLibrary, tolerating mini-modules without 'app'.
    Extra keys (like 'namespace') are ignored by the model.
    """
    if "app" not in raw:
        # If the file is a module, inject a temporary app name (namespace or 'app')
        raw = {"app": raw.get("namespace", "app"), **{k: v for k, v in raw.items() if k != "app"}}
    return LocatorLibrary.model_validate(raw)


def _merge(libs: Iterable[LocatorLibrary], collision: CollisionPolicy = "error") -> LocatorLibrary:
    app_name = None
    merged_pages: Dict[str, List[str]] = {}
    merged_locators: Dict[str, Locator] = {}

    for lib in libs:
        app_name = app_name or lib.app

        # Merge pages
        for page, ids in lib.pages.items():
            merged_pages.setdefault(page, [])
            for lid in ids:
                if lid not in merged_pages[page]:
                    merged_pages[page].append(lid)

        # Merge locators with collision policy
        for lid, loc in lib.locators.items():
            if lid in merged_locators:
                if collision == "first":
                    continue
                elif collision == "last":
                    merged_locators[lid] = loc
                else:  # "error"
                    raise ValueError(f"Duplicate locator id during merge: {lid}")
            else:
                merged_locators[lid] = loc

    return LocatorLibrary(app=app_name or "app", pages=merged_pages, locators=merged_locators)


def load_locators(path_or_glob: str, collision: CollisionPolicy = "error") -> LocatorLibrary:
    """
    Load a single JSON file, a directory of JSONs, or a glob pattern (e.g., 'locators/**/*.json').

    - Supports optional 'namespace' per file to auto-prefix ids and references.
    - Merges modules into a single LocatorLibrary according to `collision` policy.

    Examples:
        load_locators("locators/app.json")
        load_locators("locators/")                     # loads all JSON under the folder (recursive)
        load_locators("locators/**/*.json")            # explicit glob

    Returns:
        LocatorLibrary
    """
    paths: List[str] = []
    if os.path.isdir(path_or_glob):
        # collect all JSON files under the directory
        for p in glob.glob(os.path.join(path_or_glob, "**", "*.json"), recursive=True):
            paths.append(p)
    else:
        # glob or single file
        matches = glob.glob(path_or_glob)
        paths = matches if matches else [path_or_glob]

    modules: List[LocatorLibrary] = []
    for p in sorted(set(paths)):
        raw = _load_one_json(p)
        ns = raw.get("namespace")
        raw_ns = _apply_namespace(raw, ns)
        lib = _as_library(raw_ns)
        modules.append(lib)

    return _merge(modules, collision=collision)
