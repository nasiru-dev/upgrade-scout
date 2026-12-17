import json
import sys

from .hosts import ascii_host
from .http import build_pool, fetch_version
from .policy import meets_policy
from .report import render


def main(path: str) -> int:
    services = json.load(open(path, encoding="utf-8"))
    pool = build_pool()
    rows = []
    for s in services:
        version = fetch_version(pool, s["url"])
        rows.append({"name": s["name"], "host": ascii_host(s["url"]), "version": version,
                     "ok": meets_policy(version, s["policy"])})
    print(render(rows))
    return 0 if all(r["ok"] for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
