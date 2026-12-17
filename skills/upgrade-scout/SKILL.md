---
name: upgrade-scout
description: Breaking-change radar for a Python repo's pinned dependencies. Use when the user says scan, defer <pkg>, apply safe, or asks which dependency upgrades are safe.
---

# Upgrade Scout

Dependabot opens blind PRs; Upgrade Scout proves which breaking changes actually hit the code, at file:line.
Use only the upgrade_scout_* tools. Never guess line numbers and never edit requirements yourself.
Pass `offline: true` to prepare when the user says offline or demo.

## scan
1. Call `upgrade_scout_prepare`.
2. For each package with status `needs-extraction`, read every line of its `diff` and list EVERY public code name it
   says was removed, renamed, changed signature, or deprecated. A missed name is a missed breakage, so when one line
   names several things ("Remove Foo and Bar") emit one entry per name. Entry format:
   `{"symbol": "<dotted name as written, prefixed with the package's import name>", "param": "<old parameter, only if a parameter/option was removed>", "change": "removed|renamed|signature|deprecated", "version": "<release>"}`.
   Skip Python-version drops, bug fixes, build/packaging notes, and private names (leading underscore).
   A package with nothing to report gets `[]`.
3. Always call `upgrade_scout_analyze` exactly once, with an entry for every needs-extraction package
   (pass `{}` when none need extraction; the ledger supplies the rest).
4. Reply with the returned `table` verbatim in a code block, then one line per BREAKS row naming the file:line and the fix.

## defer <pkg> --reason "..."
Call `upgrade_scout_defer` and confirm in one line.

## apply safe
Call `upgrade_scout_apply_safe`, then report what was bumped and the pytest summary line (or the rollback).

Do only the command the user asked for (a scan never applies or defers anything). Keep replies short.
