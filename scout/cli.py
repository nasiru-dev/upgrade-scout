"""CLI behind the OpenClaw tools: python -m scout <command> --repo PATH ..."""
import argparse
import json
import sys
from pathlib import Path

from . import core, render
from .ledger import Ledger

HERE = Path(__file__).resolve().parent.parent


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="upgrade-scout")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare"); p.add_argument("--repo", required=True); p.add_argument("--offline", action="store_true")
    a = sub.add_parser("analyze"); a.add_argument("--repo", required=True); a.add_argument("--symbols-json", required=True)
    d = sub.add_parser("defer"); d.add_argument("--repo", required=True); d.add_argument("package"); d.add_argument("--reason", required=True)
    s = sub.add_parser("apply-safe"); s.add_argument("--repo", required=True); s.add_argument("--python", default=".venv/bin/python")
    l = sub.add_parser("ledger"); l.add_argument("--repo", required=True)
    args = ap.parse_args(argv)
    repo = Path(args.repo).resolve()
    try:
        if args.cmd == "prepare":
            res = core.prepare(repo, HERE / "fixtures" if args.offline else None)
        elif args.cmd == "analyze":
            raw = json.loads(args.symbols_json)
            if isinstance(raw, list):  # tolerate [{"package":..., "symbols":[...]}]
                raw = {x["package"]: x.get("symbols", []) for x in raw}
            res = core.analyze(repo, raw)
            res["table"] = render.table(res["packages"])
        elif args.cmd == "defer":
            res = core.defer(repo, args.package, args.reason)
        elif args.cmd == "apply-safe":
            py = Path(args.python)
            res = core.apply_safe(repo, py if py.is_absolute() else repo / py)
        else:
            led = Ledger(repo)
            res = {"packages": led.all(), "events": led.events()}
            res["table"] = render.table([{"package": p["name"], **p} for p in res["packages"]])
    except Exception as e:  # surfaced to the agent as a tool error
        print(json.dumps({"error": f"{type(e).__name__}: {e}"}))
        return 1
    print(json.dumps(res, indent=1, default=str))
    return 0
