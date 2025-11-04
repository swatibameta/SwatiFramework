# Agentic Test (LangGraph + Playwright MCP)

Agentic, LLM-planned UI testing with **natural-language specs**, **auto-healing selectors**, and **Playwright MCP** as the browser engine.  
Python orchestrates planning/execution; the Playwright MCP server is launched automatically via **npx (stdio)**.

---

## ✨ What’s here

- **Planner** (LLM) → emits normalized actions from plain English specs
- **Executor** → runs actions via **Playwright MCP** tools (`browser_navigate`, `browser_evaluate`, `browser_take_screenshot`, etc.)
- **Locator library** → page/component JSON modules with metadata + fallbacks
- **LangGraph** orchestrator → execute, retry, and mini-replan (“heal”) on failure
- **Turnkey Google demo** → one command, screenshots saved to `runs/<stamp>/`

---

## 🔧 Prerequisites

- **Python**: 3.11+
- **Node.js**: 18+ (for `npx @playwright/mcp`)
- (Optional) An LLM API key (OpenAI by default) for the NL → actions planner

Check:
```bash
python -V
node -v
```

---

## 🚀 Quickstart (Google demo, no LLM needed)

1) Create and activate a venv, install Python deps:
```bash
python -m venv .venv && source .venv/bin/activate
pip install -U pip
pip install -e .
```

2) (First time) warm up `npx` and Playwright:
```bash
npx -y @playwright/mcp@latest --help
```

3) Run the demo:
```bash
chmod +x scripts/run_google_demo.sh
./scripts/run_google_demo.sh "honda civic"
```

You should see logs and a screenshot at:
```
runs/<timestamp>/google-results.png
```

> The demo launches the Playwright MCP server **in the same terminal** via stdio and stops it automatically at the end.

---

## 🧪 Natural-language test run (full framework)

Set up your environment:
```bash
cp .env.example .env
# put your LLM key in .env (default provider is OpenAI)
# OPENAI_API_KEY=sk-...
```

Two minimal NL specs + Google locators are included:

- `tests/specs/google_search_basic.txt`
- `tests/specs/google_search_query_specific.txt`
- `locators/google/home.json`
- `locators/google/results.json`

Run:
```bash
# Headless (default)
python scripts/run_test.py run tests/specs/google_search_basic.txt -L "locators/google/*.json"

# Headed
python scripts/run_test.py run tests/specs/google_search_basic.txt -L "locators/google/*.json" --headed
```

Artifacts & logs:
```
runs/<run_id>/
  ├─ step-000.png
  ├─ step-001.png
  ├─ google-results.png     # from demo or executor screenshots
  └─ events.jsonl           # structured logs (plan_built, step_result, etc.)
```

---

## 🗂 Project structure

```
src/agentic_test/
  __init__.py
  types.py                     # Action/TestPlan/RunState models
  executor.py                  # Executes actions, healing/fuzzy locator
  config.py, utils.py
  locators/
    schema.py                  # Locator + LocatorLibrary models
    loader.py                  # Load/merge namespaced locator modules
  llm/
    prompts.py                 # System prompts + few-shots
    planner.py                 # provider-agnostic planner/replanner
    llm_client.py              # OpenAI/Azure/Anthropic/Gemini adapters
  mcp/
    mcp_client.py              # Facade mapping to Playwright MCP tools (JS fallbacks)
    stdio_transport.py         # Async stdio launcher (npx @playwright/mcp)
    stdio_adapter.py           # Sync transport wrapping a single async session
graph.py                       # LangGraph: parse → execute → heal
scripts/
  run_test.py                  # CLI: run NL test end-to-end
  google_demo.py               # Minimal stdio demo (no planner)
  run_google_demo.sh           # One-command wrapper
locators/google/
  home.json
  results.json
tests/specs/
  google_search_basic.txt
  google_search_query_specific.txt
pyproject.toml
.env.example
README.md
```

---

## ⚙️ Configuration

All knobs are in `.env` (loaded by `python-dotenv`) and CLI flags:

- **LLM provider/model**  
  `LLM_PROVIDER=openai`, `MODEL=gpt-4o-mini`, `OPENAI_API_KEY=...`  
  (Anthropic/Gemini supported via optional extras; see `pyproject.toml`)

- **Retries/Timeouts** (optional)  
  `RETRIES_MAX_ATTEMPTS`, `RETRY_BASE_MS`, `RETRY_FACTOR`, `RETRY_MAX_MS`  
  `TIMEOUT_ACTION_MS`, `TIMEOUT_NAV_MS`, `TIMEOUT_ASSERT_MS`

- **Screenshots**  
  `SCREENSHOT_ON=failure,step_end`

- **Artifacts root**  
  `RUN_DIR=runs` (overridden per-run by scripts)

---

## 🧠 How natural-language becomes actions

- You write:  
  ```
  Open https://www.google.com/ncr
  Type "playwright" into google.search_input
  Click google.search_button
  Wait for google.results_container
  Expect to see text "Playwright" in google.result_heading
  ```
- Planner emits normalized steps (e.g., `navigate`, `fill`, `click`, `wait_for`, `assert_text`).
- Executor resolves locator ids against the **locator library**, tries fallbacks, and uses fuzzy resolution if needed.
- Playwright MCP executes actions (via native tools or `browser_evaluate` for simple JS fallbacks).

---

## 🧰 Tips & Troubleshooting

- **It just hangs / does nothing**
  - First run may download npm packages; try warming up:
    ```bash
    npx -y @playwright/mcp@latest --help
    ```
  - Ensure `node` and `npx` are on PATH (`command -v node`, `command -v npx`)
  - Run with verbose shell logs: `bash -x scripts/run_google_demo.sh "query"`

- **Playwright browsers not installed**
  - If the server logs complain, install Playwright browsers once:
    ```bash
    npx -y playwright install --with-deps
    ```

- **Want pinned server version?**  
  Add a `package.json` and install `@playwright/mcp` + `playwright` as devDeps, then change the launcher args in `stdio_transport.py` from `@latest` to the local package name.

- **Headed mode**
  - Use `--headed` on `scripts/run_test.py` or `scripts/run_google_demo.sh --headed`.

- **Logs**
  - Adjust verbosity with `LOGLEVEL=DEBUG` in `.env`.

---

## 📌 Roadmap (nice-to-haves)

- Use Playwright MCP **refs/snapshots** for precise element targeting (reduce JS fallbacks).
- DOM snapshot → LLM **auto-healing** of broken locators.
- Trace capture + HTML report generation.
- Parallel runs & multiple browsers (Chromium/WebKit/Firefox).

---

## 🛡️ Notes

- This framework launches an external browser automation server via `npx @playwright/mcp`. Keep it pinned for CI reproducibility, and review changes when updating versions.
- For secure/internal sites, run with **headless**, restrict hosts where possible, and treat credentials carefully.

---

## 📄 License

MIT
