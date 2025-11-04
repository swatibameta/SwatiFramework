#!/usr/bin/env bash
# One-command Google Search demo using Playwright MCP (STDIO) + Python client.
# Usage:
#   ./scripts/run_google_demo.sh "honda civic"
#   ./scripts/run_google_demo.sh --headed "playwright mcp"
# Notes:
#   - We deliberately disable xtrace while sourcing .env to avoid leaking secrets.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# ----------------------- Securely load .env -----------------------
if [[ -f .env ]]; then
  # Temporarily disable xtrace to avoid echoing secrets
  set +x
  set -a; source .env; set +a
fi

# Enable verbose tracing AFTER env is loaded (secrets won't be echoed)
set -x

# ----------------------- Sanity checks ----------------------------
command -v node >/dev/null 2>&1 || { echo "[ERR] Node.js (>=18) is required."; exit 1; }
command -v npx  >/dev/null 2>&1 || { echo "[ERR] npx not found on PATH."; exit 1; }
python - <<'PY'
import sys
assert sys.version_info >= (3, 11), "Python 3.11+ required."
PY

# Warm up npx so the first run doesn't prompt for confirmation
npx -y @playwright/mcp@latest --help >/dev/null 2>&1 || true

export PYTHONPATH="$ROOT/src:${PYTHONPATH:-}"

# ----------------------- Run directory ----------------------------
STAMP="$(date +%Y%m%d-%H%M%S)"
export RUN_DIR="${RUN_DIR:-$ROOT/runs/$STAMP}"
mkdir -p "$RUN_DIR"

# ----------------------- Args parsing -----------------------------
# Accept either order:
#   --headed "query"
#   "query" --headed
HEADED_FLAG=""
QUERY="${GOOGLE_QUERY:-playwright mcp}"

for arg in "$@"; do
  if [[ "$arg" == "--headed" ]]; then
    HEADED_FLAG="--headed"
  else
    QUERY="$arg"
  fi
done

echo "[INFO] RUN_DIR: $RUN_DIR"
echo "[INFO] Query : $QUERY"
echo "[INFO] Mode  : ${HEADED_FLAG:---headless}"

# ----------------------- Execute demo -----------------------------
GOOGLE_QUERY="$QUERY" python scripts/google_demo.py ${HEADED_FLAG:+"$HEADED_FLAG"}

echo "[INFO] Done. Artifacts in: $RUN_DIR"
