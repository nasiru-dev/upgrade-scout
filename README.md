# Upgrade Scout

> Dependabot opens blind PRs; Upgrade Scout proves which breaking changes actually hit your codebase at `file:line`.

An [OpenClaw](https://github.com/openclaw/openclaw) tool plugin + skill for triaging Python dependency upgrades.
Built for the DEV **OpenClaw Challenge: Round 2** (Workshop Wonders).

| Path | What |
|---|---|
| `plugin/` | OpenClaw tool plugin (`defineToolPlugin`): `upgrade_scout_prepare`, `_analyze`, `_defer`, `_apply_safe`, `_ledger` |
| `skills/upgrade-scout/SKILL.md` | The agent's command protocol (`scan`, `defer <pkg> --reason`, `apply safe`) |
| `scout/` | Stdlib-only deterministic core: manifest, changelog slicer, AST + ripgrep impact, SQLite ledger, test-gated apply |
| `fixtures/` | PyPI version + changelog snapshots (2026-12-17) for the reproducible offline demo |
| `sample-app/` | `fleetcheck`, a realistic target repo with 4 outdated pins and a pytest suite |
| `demo/run_e2e.sh` | The real 4-turn OpenClaw + Gemini session |
| `demo/render.py` | Renders screenshots, the 60 s video and the GIF from the raw run logs |
| `submission/` | DEV post, evidence (raw envelopes, ledger, test logs), screenshots, video |

## Quick start

```bash
npm i -g openclaw@2026.12.14
export GEMINI_API_KEY=...
./openclaw/setup.sh
./demo/run_e2e.sh            # OUT=/tmp/run ./demo/run_e2e.sh to keep the committed evidence untouched
```

To rerun from scratch, delete `sample-app/.upgrade-scout/` and restore the original pins in `sample-app/requirements.txt`.

Deterministic tests (no API key needed): `python3 -m pytest tests` and `cd plugin && npx vitest run`.
