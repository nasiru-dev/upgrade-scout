#!/usr/bin/env bash
# Real end-to-end Upgrade Scout run: four OpenClaw agent turns on Gemini against sample-app.
# Each turn is a separate, stateless OpenClaw process; the only memory between turns is the
# Upgrade Scout ledger (sample-app/.upgrade-scout/ledger.sqlite).
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP="$ROOT/sample-app"
OUT="${OUT:-$ROOT/submission/evidence/raw}"
MODEL="${MODEL:-google/gemini-3.5-flash-lite}"
mkdir -p "$OUT"
turn() {  # turn <id> <prompt>   (a turn whose JSON already exists is not re-run)
  [ -f "$OUT/$1.json" ] && return 0
  echo "### $1: $2" | tee -a "$OUT/session.md"
  openclaw agent exec "$2" --cwd "$ROOT" --model "$MODEL" --thinking off --code-mode direct --json \
    > "$OUT/$1.json" 2> "$OUT/$1.stderr.txt"
  python3 - "$OUT/$1.json" <<'PY' | tee -a "$OUT/session.md"
import json, sys
d = json.load(open(sys.argv[1]))
u = d.get("usage") or {}
print(f"ok={d.get('ok')} model={d.get('provider')}/{d.get('model')} turns={d.get('assistantTurns')} "
      f"tokens in={u.get('input')} out={u.get('output')} cacheRead={u.get('cacheRead')} total={u.get('total')} "
      f"tools={(d.get('toolSummary') or {}).get('tools')}")
print(d.get("final") or d.get("error"))
print()
PY
  sleep "${PAUSE:-20}"
}
turn 01-scan     "scan $APP (offline demo mode)"
[ "${STOP_AFTER:-}" = 1 ] && exit 0
turn 02-defer    "defer urllib3 --reason \"Retry(method_whitelist=...) must be migrated to allowed_methods first; owner: platform team\" in $APP"
turn 03-apply    "apply safe in $APP"
turn 04-rescan   "scan $APP (offline demo mode)"
python3 -m scout ledger --repo "$APP" > "$OUT/ledger-final.json"
