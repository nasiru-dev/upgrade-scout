"""The four workflow steps, each callable from the CLI (and therefore from the OpenClaw tools)."""
import json
import subprocess
from pathlib import Path

from . import changelog, impact, manifest
from .ledger import Ledger, now
from .registry import Registry
from .versions import bump_kind, parse

BREAKING = {"removed", "renamed", "signature"}


def _pending_path(repo: Path) -> Path:
    return repo / ".upgrade-scout" / "pending.json"


def prepare(repo: Path, offline_fixtures: Path | None) -> dict:
    """Step 1 (deterministic): outdated pins + the relevant, risk-filtered changelog slice."""
    cfg = manifest.load_config(repo).get("packages", {})
    reg = Registry(offline_fixtures)
    _, pins = manifest.read_pins(repo)
    led = Ledger(repo)
    out = []
    for name, installed in sorted(pins.items()):
        pc = cfg.get(name, {})
        target = reg.latest(name)
        row = {"package": name, "import": pc.get("import", name.replace("-", "_")),
               "installed": installed, "target": target, "bump": bump_kind(installed, target)}
        prev = led.get(name)
        if parse(target) <= parse(installed):
            row["status"] = "up-to-date"
            if prev and prev["verdict"] == "upgraded":
                row["note"] = f"upgraded by apply-safe at {prev['updated_at']}"
            out.append(row)
            continue
        d = changelog.relevant_diff(reg.changelog(name, pc.get("changelog", "")), installed, target)
        row.update({"versions_in_range": len(d["versions"]), "raw_chars": d["raw_chars"],
                    "filtered_chars": d["filtered_chars"], "diff_sha": d["diff_sha"]})
        if prev and prev["verdict"] == "deferred" and prev["deferred_target"] == target:
            row["status"] = "deferred-remembered"
            row["note"] = f"deferred at {prev['updated_at']}: {prev['defer_reason']}"
        elif prev and prev["diff_sha"] == d["diff_sha"] and prev["target"] == target:
            row["status"] = "cached-extraction"
        elif not d["diff"]:
            row["status"] = "no-risk-lines"
        else:
            row["status"] = "needs-extraction"
            row["diff"] = d["diff"]
        out.append(row)
    res = {"repo": str(repo), "mode": reg.mode, "packages": out}
    _pending_path(repo).write_text(json.dumps(res, indent=1))
    led.event("*", "prepare", f"mode={reg.mode} outdated={sum(r['status'] != 'up-to-date' for r in out)}")
    return res


def analyze(repo: Path, extracted: dict[str, list[dict]]) -> dict:
    """Steps 3+4: deterministic call-site search for each package, verdicts persisted to the ledger."""
    pend = json.loads(_pending_path(repo).read_text())
    led = Ledger(repo)
    missing = [r["package"] for r in pend["packages"]
               if r["status"] == "needs-extraction" and r["package"] not in extracted]
    if missing:
        raise ValueError(f"symbols missing for: {', '.join(missing)} (pass [] if none)")
    rows = []
    for r in pend["packages"]:
        name, st = r["package"], r["status"]
        prev = led.get(name)
        if st == "up-to-date":
            rows.append({**r, "verdict": prev["verdict"] if prev and prev["verdict"] == "upgraded" else "up-to-date",
                         "call_sites": [], "symbols": []})
            continue
        if st == "cached-extraction" or st == "deferred-remembered":
            symbols, source = prev["symbols"], "ledger cache (no LLM call)"
        elif st == "no-risk-lines":
            symbols, source = [], "no risk lines in changelog slice (no LLM call)"
        else:
            symbols, source = extracted[name], "LLM extraction via OpenClaw"
        hits = impact.find_call_sites(repo, r["import"], symbols)
        breaking = [h for h in hits if h["change"] in BREAKING]
        if st == "deferred-remembered":
            verdict, why = "deferred", prev["defer_reason"]
        elif breaking:
            verdict = "breaks-code"
            why = "; ".join(f"{h['symbol']}{'(' + h['param'] + '=)' if h['param'] else ''} {h['change']} in {h['version']} -> {h['file']}:{h['line']}" for h in breaking)
        else:
            n = len(symbols)
            verdict = "safe"
            why = f"{n} breaking/deprecated symbol(s) in changelog, 0 call sites in repo" if n else "no API removals in changelog slice"
            if hits:
                why += f"; {len(hits)} deprecation warning site(s)"
        led.upsert(name, installed=r["installed"], target=r["target"], bump=r["bump"], verdict=verdict,
                   rationale=why, call_sites=hits, symbols=symbols, diff_sha=r.get("diff_sha"))
        led.event(name, "scan", f"{verdict} ({source})")
        rows.append({**r, "verdict": verdict, "rationale": why, "call_sites": hits, "symbols": symbols,
                     "symbol_source": source})
        rows[-1].pop("diff", None)
    return {"repo": str(repo), "mode": pend["mode"], "ledger": str(led.path), "packages": rows}


def defer(repo: Path, package: str, reason: str) -> dict:
    led = Ledger(repo)
    prev = led.get(package)
    if not prev:
        raise ValueError(f"{package} is not in the ledger; run a scan first")
    led.upsert(package, verdict="deferred", defer_reason=reason, deferred_target=prev["target"])
    led.event(package, "defer", reason)
    return led.get(package)


def apply_safe(repo: Path, python: Path) -> dict:
    """Bump every 'safe' package, install, run pytest; roll everything back if tests fail."""
    led = Ledger(repo)
    safe = {p["name"]: p["target"] for p in led.all() if p["verdict"] == "safe"}
    if not safe:
        return {"applied": [], "note": "nothing marked safe"}
    man, _ = manifest.read_pins(repo)
    backup = man.read_text()
    manifest.write_pins(man, safe)

    def sh(*cmd):
        return subprocess.run(cmd, cwd=repo, capture_output=True, text=True)

    inst = sh("uv", "pip", "install", "--python", str(python), "-r", man.name)
    tests = sh(str(python), "-m", "pytest", "-q") if inst.returncode == 0 else None
    ok = inst.returncode == 0 and tests.returncode == 0
    tail = (tests.stdout.strip().splitlines()[-1] if tests and tests.stdout.strip() else inst.stderr[-400:])
    if ok:
        for name, target in safe.items():
            led.upsert(name, verdict="upgraded", installed=target, rationale=f"applied {target}; pytest: {tail}")
            led.event(name, "apply", f"-> {target}; pytest: {tail}")
    else:
        man.write_text(backup)
        sh("uv", "pip", "install", "--python", str(python), "-r", man.name)
        for name in safe:
            led.event(name, "rollback", f"pytest failed: {tail}")
    return {"applied": sorted(safe) if ok else [], "rolled_back": not ok, "targets": safe,
            "pytest": tail, "pytest_output": (tests.stdout[-1500:] if tests else inst.stderr[-1500:]),
            "manifest": str(man)}
