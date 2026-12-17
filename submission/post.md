---
title: "Upgrade Scout: an OpenClaw agent that proves which dependency upgrades break your code, at file:line"
published: false
tags: devchallenge, openclawchallenge, python, ai
---

<!-- PRE-PUBLISH TODOs: (1) push the repo to github.com/nasiru-dev/upgrade-scout so the image URLs below resolve; (2) replace VIDEO: TODO with the YouTube link. -->

*This is a submission for the [OpenClaw Challenge: Round 2](https://dev.to/challenges/openclaw-2026-12-16).*

## What it does

**Dependabot opens blind PRs. Upgrade Scout proves which breaking changes actually hit your codebase, at `file:line`.**

Every team has a `requirements.txt` full of pins nobody dares to touch. The bot says "4 updates available", and someone has to read 87,000 characters of changelogs to find out whether `v1 → v2` breaks anything. Usually nobody does, so the pins rot.

Upgrade Scout is an OpenClaw agent that handles that triage. Point it at a Python repo and it does four things:

1. **Reads only the relevant part of each changelog.** That's the releases between your pin and the latest version, filtered to the lines that remove, rename or deprecate something.
2. **Uses Gemini for the one job that needs language understanding.** It turns those lines into a structured list of symbols (`urllib3.util.retry.Retry` + param `method_whitelist`, removed in 2.0.0).
3. **Proves impact with Python's AST plus ripgrep.** It finds the exact call sites, resolving `import ... as` aliases, attribute chains and keyword arguments. **Line numbers never come from the model.**
4. **Remembers decisions in a SQLite ledger.** You can `defer` a package with a reason, or `apply safe` to bump everything proven safe behind your own pytest suite, with automatic rollback if tests fail.

On the demo repo, one sentence (`scan`) told me that a **five-major jump** (`packaging` 21.3 → 26.4, which removed `LegacyVersion` and `LegacySpecifier`) is safe, because there are 0 call sites. It also found that the "routine" `urllib3` 1 → 2 upgrade breaks `fleetcheck/http.py:16`. A blind bump of all four deps fails CI with `TypeError`. Upgrade Scout's path ends with 3 upgrades shipped, `10 passed`, and one deferral it still remembers on the next run.

## How it works

![Turn 01: the scan verdict table](https://raw.githubusercontent.com/nasiru-dev/upgrade-scout/main/submission/screenshots/01-scan-verdicts.png)

**Where OpenClaw fits.** Upgrade Scout isn't a script with an LLM call bolted on. It is a native OpenClaw **tool plugin** (`defineToolPlugin`, built and validated with `openclaw plugins build/validate`) plus a workspace **skill**. The OpenClaw agent runs the workflow: it reads the skill, calls the tools in order, does the extraction itself between tool calls, and reports back.

```
 user: "scan ./sample-app"
   │
   ▼
 OpenClaw agent (google/gemini-3.5-flash-lite) ── reads skills/upgrade-scout/SKILL.md
   │
   ├─▶ upgrade_scout_prepare   deterministic: pins → latest versions → changelog slice
   │                          (installed, target] → risk lines only (87,140 → 10,183 chars)
   │
   ├── the agent itself turns each slice into JSON symbols   ◀── the only LLM step
   │
   ├─▶ upgrade_scout_analyze   deterministic: AST alias/attribute/keyword resolution + rg
   │                          → safe / breaks-code → SQLite ledger
   │
   ├─▶ upgrade_scout_defer     ledger: verdict=deferred + reason (remembered until a newer target)
   └─▶ upgrade_scout_apply_safe  bump safe pins → uv pip install → pytest → upgraded | rollback
```

| Piece | What it is |
|---|---|
| `plugin/src/index.ts` | OpenClaw tool plugin with 5 typed tools (TypeBox schemas). Each one runs the stdlib-only Python core. |
| `skills/upgrade-scout/SKILL.md` | The command protocol: `scan`, `defer <pkg> --reason`, `apply safe`, plus the extraction rules. |
| `scout/changelog.py` | Parses RST, Markdown and dash-style changelogs, slices them by version, keeps only risk lines, strips issue-link noise. |
| `scout/impact.py` | AST resolver (`from urllib3.util.retry import Retry as R` → `R(method_whitelist=...)` is a hit) cross-checked with `rg -w`. |
| `scout/ledger.py` | SQLite `packages` and `events` tables. This is the only memory between OpenClaw runs. |
| `scout/core.py` | Verdict rules, extraction cache keyed by changelog-slice hash, and test-gated `apply_safe` with rollback. |

**Built to keep token use low.**
- The model never sees raw changelogs. It gets 8.6x less text.
- Packages that are deferred, already extracted, or have no risk lines skip the LLM entirely. The rescan sent **zero** changelog text to Gemini.
- The agent runs with an OpenClaw tool allowlist (the 5 Upgrade Scout tools + `read`) and direct tool mode. More on why below.

**Live vs. offline.** `upgrade_scout_prepare` reads PyPI and each project's raw changelog URL from `upgrade-scout.toml`. With `offline: true` it reads the snapshots in `fixtures/` instead, so judges get exactly the demo output with no network flakiness. Those snapshots are real PyPI versions and real changelogs captured on 2026-12-17.

## Demo

VIDEO: TODO

*(60 s, silent. Every terminal panel in it is rendered from the raw `openclaw agent exec --json` envelopes and the ledger of the real run below. The renderer is `demo/render.py`.)*

![Demo replay](https://raw.githubusercontent.com/nasiru-dev/upgrade-scout/main/submission/demo/demo_replay.gif)

The sample repo, `fleetcheck`, is a small internal CLI that polls services' `/version` endpoints and checks them against a deploy policy. It has a real pytest suite and four outdated pins:

| Dependency | Upgrade | Why it's in the demo |
|---|---|---|
| `tabulate` | 0.9.0 → 0.10.0 | minor bump |
| `idna` | 3.7 → 3.22 | minor bump |
| `packaging` | 21.3 → **26.4** | the scary one: 5 majors, removes `LegacyVersion`/`LegacySpecifier` |
| `urllib3` | 1.26.20 → **2.8.1** | removes `Retry(method_whitelist=...)`, which `fleetcheck/http.py` uses |

The whole session is four separate OpenClaw processes, so there is no chat history between them:

**1. `scan`.** Gemini extracted 6 removed or renamed packaging symbols, 15 urllib3 symbols and 1 tabulate symbol. The AST found exactly one call site:

```
package     installed -> target  bump   verdict   evidence
----------------------------------------------------------
idna              3.7 -> 3.22    minor  SAFE      0 removed/deprecated symbols, 0 call sites
packaging        21.3 -> 26.4    major  SAFE      6 removed/deprecated symbols, 0 call sites
tabulate        0.9.0 -> 0.10.0  minor  SAFE      1 removed/deprecated symbols, 0 call sites
urllib3       1.26.20 -> 2.8.1   major  BREAKS    fleetcheck/http.py:16
```
> `fleetcheck/http.py:16`: Replace `method_whitelist=SAFE_METHODS` with `allowed_methods=SAFE_METHODS` in the `urllib3.util.retry.Retry` call.

**2. `defer urllib3 --reason "Retry(method_whitelist=...) must be migrated to allowed_methods first; owner: platform team"`**

![Turn 02: defer](https://raw.githubusercontent.com/nasiru-dev/upgrade-scout/main/submission/screenshots/02-defer.png)

**3. `apply safe`.** It bumped idna, packaging and tabulate, ran `uv pip install` and then pytest: `10 passed, 2 warnings in 0.13s`.

![Turn 03: apply safe + pytest](https://raw.githubusercontent.com/nasiru-dev/upgrade-scout/main/submission/screenshots/03-apply-safe-pytest.png)

**4. `scan` again, in a brand-new process.** The deferral is remembered, and no changelog text was sent to the model:

```
idna             3.22 -> 3.22    none   UPGRADED  upgraded by apply-safe at 2026-12-17T19:47:04+01:00
packaging        26.4 -> 26.4    none   UPGRADED  upgraded by apply-safe at 2026-12-17T19:47:04+01:00
tabulate       0.10.0 -> 0.10.0  none   UPGRADED  upgraded by apply-safe at 2026-12-17T19:47:04+01:00
urllib3       1.26.20 -> 2.8.1   major  DEFERRED  fleetcheck/http.py:16
```

![Turn 04: rescan remembers the deferral](https://raw.githubusercontent.com/nasiru-dev/upgrade-scout/main/submission/screenshots/04-rescan-remembered.png)
![The SQLite ledger](https://raw.githubusercontent.com/nasiru-dev/upgrade-scout/main/submission/screenshots/05-ledger.png)

**Control experiment.** The same repo with all four deps bumped blindly, which is what a "bump everything" PR does:

![Blind upgrade fails CI](https://raw.githubusercontent.com/nasiru-dev/upgrade-scout/main/submission/screenshots/06-blind-upgrade-control.png)

**What it cost.** The whole four-turn session used **76,402 Gemini tokens** (48,573 in, 1,615 out, 26,214 cached reads) over 14 model round trips on `gemini-3.5-flash-lite`. The per-turn numbers come straight from OpenClaw's `--json` envelopes and are listed in [`submission/evidence.md`](https://github.com/nasiru-dev/upgrade-scout/blob/main/submission/evidence.md).

## Track

**Workshop Wonders.** This is software-development and operations automation built from an OpenClaw plugin and skill. It also fits the track's three emphases:
- **Complexity of the problem:** cross-referencing semver ranges, free-text changelogs in three formats, and import-alias-aware call-site analysis is real work. It's the reason dependency upgrades get postponed for months.
- **Productivity gains:** reading 87,140 characters across 52 releases turns into one sentence and a table with `file:line`. The safe upgrades get applied behind your own test suite, and the one risky upgrade is parked with a reason the team can see.
- **How good it makes you look to your boss:** you show up with "3 upgrades shipped including a 5-major jump, tests green, and here is the exact line blocking the 4th", not "Dependabot has 4 open PRs".

## Setup

Repo: **https://github.com/nasiru-dev/upgrade-scout** <!-- TODO: create + push before publishing -->

```bash
npm i -g openclaw@2026.12.14          # Node 24.16+ ; tested on Node 24.24.0
export GEMINI_API_KEY=...              # your own Gemini key (free tier is enough)
git clone https://github.com/nasiru-dev/upgrade-scout && cd upgrade-scout
./openclaw/setup.sh                    # build + link plugin, lean tool policy, sample-app venv (needs uv)
./demo/run_e2e.sh                      # the exact 4-turn demo, raw envelopes -> submission/evidence/raw/
```

Or talk to it yourself: `openclaw agent exec "scan $PWD/sample-app (offline demo mode)" --cwd $PWD --model google/gemini-3.5-flash-lite --code-mode direct`.
Drop the word *offline* to hit PyPI and the live changelogs instead. Deterministic tests that need no key: `python3 -m pytest tests` (9 tests) and `cd plugin && npx vitest run`.

Note: `setup.sh` sets `tools.allow` on your default OpenClaw agent. The script prints how to undo it.

**Lessons learned (and why there is a tool allowlist).** My first run used OpenClaw's default tool profile. Gemini Flash-Lite ignored my plugin and explored the repo with `exec` and `read` for 35 round trips (**627,722 tokens**), and then applied upgrades I hadn't asked for. Restricting the agent to the 5 Upgrade Scout tools, turning off Tool Search, and using direct tool mode brought a scan down to **4 round trips and 27,930 tokens**.

A run with a broken tool path taught a second lesson: a small model will sometimes say "done" after a failed tool call. That's why every Upgrade Scout tool returns structured JSON, and every claim in this post is checked against the ledger rather than against the chat reply. The full attempt history is in `submission/evidence.md`.

**Limitations.**
- Python only.
- Static analysis can't see `getattr` or string-based dynamic access.
- Pure behaviour changes that don't name a symbol are reported but can't be proven either way.
- The model can over-extract: it once flagged `packaging.metadata.Metadata`. That costs nothing, because a symbol only matters if the AST finds a call site.

## Agent Session

<!-- Optional: upload transcript at https://dev.to/agent_sessions/new and embed here. Raw agent-exec envelopes for all four turns are in submission/evidence/raw/. -->

**Disclosures.**
- Model provider: Google Gemini (`gemini-3.5-flash-lite`) through OpenClaw's bundled Google provider, on my own API key.
- Third-party software: OpenClaw (open source); `typebox` in the plugin. The sample app depends on `urllib3`, `packaging`, `tabulate`, `idna` and `pytest`. The changelog snapshots in `fixtures/` are copies of those projects' public changelogs.
- No pre-existing work: everything was written for this challenge.
- No paid service is required.
- The demo video and GIF are rendered from the real run's logs (`demo/render.py`). They are not screen recordings.
