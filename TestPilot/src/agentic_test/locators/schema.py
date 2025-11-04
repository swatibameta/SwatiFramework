from __future__ import annotations

from typing import Dict, List, Optional, Any, Literal
from pydantic import BaseModel, Field, model_validator


LocatorBy = Literal["css", "xpath", "role", "text", "testid"]


class Locator(BaseModel):
    """
    A single logical UI element with selector(s) plus semantic context for the LLM.

    - id:        unique key for this locator (should match its key in LocatorLibrary.locators)
    - selector:  primary selector (CSS/XPath/role/text/testid based on `by`)
    - by:        how to interpret `selector`
    - roles:     semantic hints (e.g., ["button","primary"]), useful for planning/healing
    - page:      optional page/screen tag (e.g., "login", "dashboard")
    - priority:  lower number = higher preference when multiple candidates exist
    - fallbacks: ordered list of alternative locator ids to try if the primary fails
    - meta:      free-form metadata (labels, aria attributes, notes) for prompts/healing
    """
    id: str
    selector: str
    by: LocatorBy = "css"
    description: Optional[str] = None
    roles: List[str] = Field(default_factory=list)
    page: Optional[str] = None
    priority: int = 1
    fallbacks: List[str] = Field(default_factory=list)
    meta: Dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _normalize(self) -> "Locator":
        # clamp priority to sensible bounds
        if self.priority < 1:
            object.__setattr__(self, "priority", 1)
        return self


class LocatorLibrary(BaseModel):
    """
    Container for all app locators plus optional page groupings.

    Example JSON shape:

    {
      "app": "demo-app",
      "pages": { "login": ["login.username", "login.password", "login.submit"] },
      "locators": {
        "login.username": {
          "id": "login.username",
          "selector": "#username",
          "by": "css",
          "description": "Username field on login form",
          "roles": ["textbox"],
          "page": "login",
          "priority": 1,
          "fallbacks": ["login.username.alt"]
        },
        "login.username.alt": {
          "id": "login.username.alt",
          "selector": "input[name='user']",
          "by": "css",
          "priority": 2
        }
      }
    }
    """
    app: str
    pages: Dict[str, List[str]] = Field(default_factory=dict)   # page -> [locator ids]
    locators: Dict[str, Locator] = Field(default_factory=dict)  # id   -> Locator

    @model_validator(mode="after")
    def _fixup_and_validate(self) -> "LocatorLibrary":
        # Ensure each Locator.id matches its dict key; if missing/mismatch, normalize to the key.
        normalized: Dict[str, Locator] = {}
        for key, loc in self.locators.items():
            if loc.id != key:
                loc = loc.model_copy(update={"id": key})
            normalized[key] = loc
        # Prune fallbacks that don't exist; keep order.
        for key, loc in normalized.items():
            if loc.fallbacks:
                valid = [fb for fb in loc.fallbacks if fb in normalized]
                if valid != loc.fallbacks:
                    normalized[key] = loc.model_copy(update={"fallbacks": valid})
        object.__setattr__(self, "locators", normalized)

        # Optional: ensure pages only reference known ids (silently drop unknowns)
        fixed_pages: Dict[str, List[str]] = {}
        for page, ids in self.pages.items():
            fixed_pages[page] = [lid for lid in ids if lid in normalized]
        object.__setattr__(self, "pages", fixed_pages)
        return self

    # Convenience helpers used by the executor/planner (optional)
    def known_ids(self) -> List[str]:
        return list(self.locators.keys())

    def get(self, locator_id: str) -> Optional[Locator]:
        return self.locators.get(locator_id)
