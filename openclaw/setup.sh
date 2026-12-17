#!/usr/bin/env bash
# One-time setup: build + link the Upgrade Scout OpenClaw plugin and give the agent a lean tool surface.
# NOTE: tools.allow narrows the tools of your default OpenClaw agent. Undo with:
#   openclaw config unset tools.allow && openclaw config unset tools.toolSearch && openclaw config unset tools.codeMode
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
(cd "$ROOT/plugin" && npm install --no-audit --no-fund && npm run plugin:build)
openclaw plugins install -l "$ROOT/plugin" --force --accept-capabilities
openclaw config set plugins.entries.upgrade-scout.config "{\"scoutRoot\": \"$ROOT\", \"python\": \"python3\"}" --strict-json
openclaw config set tools.profile full
openclaw config set tools.allow '["upgrade_scout_prepare","upgrade_scout_analyze","upgrade_scout_defer","upgrade_scout_apply_safe","upgrade_scout_ledger","read"]' --strict-json
openclaw config set tools.toolSearch false --strict-json
openclaw config set tools.codeMode '{"enabled": false}' --strict-json
# sample-app virtualenv at its ORIGINAL (outdated) pins
uv venv -q --allow-existing "$ROOT/sample-app/.venv"
uv pip install -q --python "$ROOT/sample-app/.venv/bin/python" -r "$ROOT/sample-app/requirements.txt" -r "$ROOT/sample-app/requirements-dev.txt"
echo "Ready. Needs GEMINI_API_KEY in the environment. Run: ./demo/run_e2e.sh"
