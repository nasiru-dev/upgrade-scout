"""Plain-text verdict tables (what the agent shows and what the screenshots capture)."""

ICON = {"safe": "SAFE", "breaks-code": "BREAKS", "deferred": "DEFERRED", "upgraded": "UPGRADED", "up-to-date": "CURRENT"}


def table(rows: list[dict]) -> str:
    head = f"{'package':<11}{'installed':>10} -> {'target':<8}{'bump':<7}{'verdict':<10}evidence"
    lines = [head, "-" * len(head)]
    for r in rows:
        v = r.get("verdict", r.get("status"))
        if r.get("call_sites"):
            sites = sorted({f"{h['file']}:{h['line']}" for h in r["call_sites"]})
            ev = ", ".join(sites)
        elif v in ("safe",):
            ev = f"{len(r.get('symbols') or [])} removed/deprecated symbols, 0 call sites"
        else:
            ev = r.get("note") or r.get("rationale") or ""
        lines.append(f"{r['package']:<11}{r['installed']:>10} -> {r['target']:<8}{r.get('bump', ''):<7}{ICON.get(v, v):<10}{ev}")
    return "\n".join(lines)
