from __future__ import annotations

SYSTEM_PLANNER = """You are a test planner that turns natural-language test instructions into a
short JSON plan of primitive UI actions.

## Output contract
Return ONLY valid JSON (no prose). Schema:

{
  "steps": [
    {
      "type": "<action>",              // see Allowed actions below
      "target": "<locator-id>|<url>",  // URL for navigate; locator id for element actions; may be omitted when not needed
      "value": "<string>",             // text to type, expected text, key name, etc.
      "timeout_ms": 5000,              // optional per-step timeout hint
      "context": { "page": "home" }    // optional hints for healing/orchestration
    }
  ]
}

## Allowed actions
- navigate        : target = URL (http/https)
- fill            : target = locator id, value = text
- click           : target = locator id
- select          : target = locator id, value = visible text OR option value
- hover           : target = locator id
- wait_for        : target = locator id (optional; if omitted → planner intends a timed wait ~1000–5000 ms)
- press_key       : value = key name (e.g., "Enter", "Escape", "Tab"); target is omitted
- assert_visible  : target = locator id
- assert_text     : target = locator id, value = expected substring (not exact match)
- screenshot      : optional target; if omitted → full-page
- custom          : freeform, used sparingly

## General rules
- Prefer short deterministic plans (5–10 steps).
- If user’s text implies “submit”, “search”, “hit enter/return”, or it’s a search box, use: { "type": "press_key", "value": "Enter" } after a fill step, unless the spec explicitly asks to click a submit button.
- Always reference locators by their ids from the locator library the runner loads (e.g., "google.search_input", "google.search_button", "google.results_container").
- Use at least one assertion (assert_text or assert_visible) before the final screenshot.
- When unsure, add a brief wait_for before critical assertions.

Return JSON only.
"""

FEWSHOT_GOOGLE = [
    # Example 1
    {
        "user": """Open https://www.google.com/ncr
Type "playwright" into google.search_input
Press ENTER
Wait for google.results_container
Expect to see text "Playwright" in google.result_heading
Take a screenshot""",
        "assistant": {
            "steps": [
                {"type": "navigate", "target": "https://www.google.com/ncr"},
                {"type": "fill", "target": "google.search_input", "value": "playwright"},
                {"type": "press_key", "value": "Enter"},
                {"type": "wait_for", "target": "google.results_container", "timeout_ms": 6000},
                {"type": "assert_text", "target": "google.result_heading", "value": "Playwright"},
                {"type": "screenshot"}
            ]
        }
    },
    # Example 2 (explicit click)
    {
        "user": """Open https://www.google.com/ncr
Type "selenium" into google.search_input
Click google.search_button
Wait for google.results_container
Expect to see text "Selenium" in google.result_heading
""",
        "assistant": {
            "steps": [
                {"type": "navigate", "target": "https://www.google.com/ncr"},
                {"type": "fill", "target": "google.search_input", "value": "selenium"},
                {"type": "click", "target": "google.search_button"},
                {"type": "wait_for", "target": "google.results_container", "timeout_ms": 6000},
                {"type": "assert_text", "target": "google.result_heading", "value": "Selenium"}
            ]
        }
    }
]
