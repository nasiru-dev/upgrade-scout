# Evidence: Upgrade Scout end-to-end run

Everything below came from one real run on **2026-12-17 (WAT, UTC+1)**. The raw files are in `submission/evidence/raw/`.

| Item | Value |
|---|---|
| OpenClaw | `OpenClaw 2026.12.14 (2b74bd8)`, installed with `npm i -g openclaw@latest` on Node v24.24.0 |
| Integration | Native OpenClaw **tool plugin** (`plugin/`, `defineToolPlugin`, 5 tools) + workspace **skill** (`skills/upgrade-scout/SKILL.md`) |
| Model | `google/gemini-3.5-flash-lite` (OpenClaw's bundled Google provider, `GEMINI_API_KEY` from env), `--thinking off` |
| Entry point | `openclaw agent exec ... --code-mode direct --json`, one separate process per turn (`demo/run_e2e.sh`) |
| Tool policy | `tools.allow` = the 5 `upgrade_scout_*` tools + `read`; `tools.toolSearch: false`; code mode off |
| Mode | `offline` (PyPI versions and changelogs from `fixtures/`, snapshotted from the live sources on 2026-12-17) |

## The four turns (from each `agent exec --json` envelope)

| Turn | Prompt | Assistant turns | Input | Output | Cache read | Total | Tools called |
|---|---|---|---|---|---|---|---|
| 01 | `scan $APP (offline demo mode)` | 4 | 16,799 | 1,011 | 10,120 | 27,930 | skills_read, upgrade_scout_prepare, upgrade_scout_analyze |
| 02 | `defer urllib3 --reason "..." in $APP` | 3 | 10,084 | 117 | 4,024 | 14,225 | skills_read, upgrade_scout_defer |
| 03 | `apply safe in $APP` | 3 | 9,618 | 111 | 4,022 | 13,751 | skills_read, upgrade_scout_apply_safe |
| 04 | `scan $APP (offline demo mode)` | 4 | 12,072 | 376 | 8,048 | 20,496 | skills_read, upgrade_scout_prepare, upgrade_scout_analyze |
| **Total** | | **14** | **48,573** | **1,615** | **26,214** | **76,402** | |

The `total` field is OpenClaw's own sum (input + output + cache read). About 7,800 tokens of each turn is OpenClaw's fixed system prompt.
The envelopes have no `costUsd` field for this model, so I don't quote a cost.

## Verdicts (turn 01)

```
package     installed -> target  bump   verdict   evidence
----------------------------------------------------------
idna              3.7 -> 3.22    minor  SAFE      0 removed/deprecated symbols, 0 call sites
packaging        21.3 -> 26.4    major  SAFE      6 removed/deprecated symbols, 0 call sites
tabulate        0.9.0 -> 0.10.0  minor  SAFE      1 removed/deprecated symbols, 0 call sites
urllib3       1.26.20 -> 2.8.1   major  BREAKS    fleetcheck/http.py:16
```

The call site came from Python's AST and ripgrep confirmed it (`rg_confirmed: true`). It is:
`fleetcheck/http.py:16`, keyword `method_whitelist=` in a call to `urllib3.util.retry.Retry`, code `method_whitelist=SAFE_METHODS,`.
urllib3's 2.0.0 changelog says: *"Removed deprecated Retry options method_whitelist, DEFAULT_REDIRECT_HEADERS_BLACKLIST."*

## Changelog slicing (deterministic, before any LLM call)

| Package | Releases in range | Raw changelog chars | Risk lines sent to Gemini (chars) | Slice sha256[:16] |
|---|---|---|---|---|
| idna 3.7 → 3.22 | 15 | 5,574 | 865 | 5f7ccfee66fd031a |
| packaging 21.3 → 26.4 | 13 | 32,937 | 1,535 | 1248fc3d42cfe5c3 |
| tabulate 0.9.0 → 0.10.0 | 1 | 366 | 89 | a793fd729cac7e2c |
| urllib3 1.26.20 → 2.8.1 | 23 | 48,263 | 7,694 | 94a1cf1c54dbfc45 |
| **Total** | 52 | **87,140** | **10,183** (8.6x smaller) | |

## Symbols Gemini extracted (stored in the ledger, reused on rescan)

- **packaging (6):** `packaging.version.LegacyVersion`, `packaging.specifiers.LegacySpecifier`, `packaging.requirements.Requirement.url`, `packaging.utils.format_full_version` (renamed), `packaging._structures`, `packaging.metadata.Metadata`. None of them is used in sample-app.
  The last item is a model over-reach (the changelog line says Metadata's optional attributes now default to None). It is harmless because nothing uses it, but it shows why line numbers never come from the model.
- **urllib3 (15):** includes `urllib3.util.retry.Retry` with param `method_whitelist`, which is the only one with a call site. The rest are `AppEngineManager`, `HTTPResponse.getheaders/getheader/from_httplib`, `urllib3.request`, `ssl_.DEFAULT_CIPHERS`, and others.
- **tabulate (1):** `tabulate.PRESERVE_STERILITY`. **idna:** none (its range only drops Python versions and deprecates an argument sample-app doesn't pass).

## State across runs

- Turn 02 wrote `verdict=deferred` and the reason to `sample-app/.upgrade-scout/ledger.sqlite`.
- Turn 03 bumped 3 pins, ran `uv pip install` and then `pytest -q`, which reported `10 passed, 2 warnings in 0.13s`. It then marked those packages `upgraded`. The pins after the run are in `requirements-after-run.txt`.
- Turn 04 was a fresh OpenClaw process with no session history. `prepare` reported urllib3 as `deferred-remembered` from the ledger, so Gemini received **no changelog text** on the rescan. The event row reads `deferred (ledger cache (no LLM call))`.
- Copy of the final ledger: `ledger-after-run.sqlite`. JSON dump: `raw/ledger-final.json`.

## Control experiment: bump everything blindly

The same sample-app with all four deps at their latest versions (`blind-upgrade-pytest.txt`):
```
FAILED tests/test_http.py::test_retry_only_idempotent_methods - TypeError: Re...
FAILED tests/test_http.py::test_pool_carries_retry_policy - TypeError: Retry....
2 failed, 8 passed in 0.17s
```

## Unit tests

- `unit-tests-scout.txt`: 9/9 passed. Covers changelog slicing for RST, Markdown and dash formats, noise stripping, AST keyword and alias resolution, ripgrep confirmation, pin rewriting, the full offline pipeline with deferral memory, and JSON errors.
- `unit-tests-plugin.txt`: vitest 1/1 passed (the plugin manifest declares the 5 tools).
- `sample-app-pytest-before.txt`: sample-app at its original pins, 10 passed.

## Disclosed development attempts (not the demo run)

Full disclosure, since keeping tokens low was a goal:
1. **Attempt 0** (`attempt-0/`) used OpenClaw's default `coding` tool profile with code mode and tool search on. The model ignored the plugin and explored with `exec`/`read`. It spent 627,722 tokens and even ran `apply safe` unasked. **That run is why the tool allowlist exists.**
2. A second run with the same setup spent 674,513 tokens (hit a 429).
3. In a third run the plugin pointed at the wrong Python path, so every tool failed (`No module named scout`). It totalled 629,190 tokens over 4 turns. In that run the model claimed "I have deferred urllib3" even though the tool had failed. The raw logs were not kept.
4. **Attempt 1** (`attempt-1/`) was the first fully working run (26,160 + 14,225 + 13,751 + rescan tokens). Gemini extracted only 1 packaging symbol (it missed `LegacyVersion`), and the rescan skipped `analyze`. I tightened `SKILL.md` to ask for every removed name and to always call `analyze`, then reran from scratch. That rerun is the run above.

Total Gemini usage during development, including the demo run and two tiny connectivity checks, was about 2.1M tokens (OpenClaw `total`, cached reads included). The demo run is 76,402 of that.

## Reproduce

```bash
export GEMINI_API_KEY=...            # your own key
./openclaw/setup.sh                   # builds + links the plugin, sets the lean tool policy, creates sample-app/.venv
./demo/run_e2e.sh                     # 4 OpenClaw turns -> submission/evidence/raw/
python3 demo/render.py                # screenshots + video from those raw files
```
