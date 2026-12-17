"""Persistent upgrade ledger (SQLite) shared by every scan/defer/apply run."""
import json
import sqlite3
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS packages (
  name TEXT PRIMARY KEY, installed TEXT, target TEXT, bump TEXT,
  verdict TEXT, rationale TEXT, call_sites TEXT, symbols TEXT, diff_sha TEXT,
  defer_reason TEXT, deferred_target TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, package TEXT, action TEXT, detail TEXT
);
"""


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class Ledger:
    def __init__(self, repo: Path):
        d = repo / ".upgrade-scout"
        d.mkdir(exist_ok=True)
        self.path = d / "ledger.sqlite"
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def get(self, name: str) -> dict | None:
        r = self.db.execute("SELECT * FROM packages WHERE name=?", (name,)).fetchone()
        if not r:
            return None
        d = dict(r)
        for k in ("call_sites", "symbols"):
            d[k] = json.loads(d[k]) if d[k] else []
        return d

    def all(self) -> list[dict]:
        return [self.get(r["name"]) for r in self.db.execute("SELECT name FROM packages ORDER BY name")]

    def upsert(self, name: str, **fields) -> None:
        cur = self.get(name) or {"name": name}
        cur.update(fields)
        cur["updated_at"] = now()
        for k in ("call_sites", "symbols"):
            cur[k] = json.dumps(cur.get(k) or [])
        cols = ["name", "installed", "target", "bump", "verdict", "rationale", "call_sites", "symbols",
                "diff_sha", "defer_reason", "deferred_target", "updated_at"]
        self.db.execute(
            f"INSERT OR REPLACE INTO packages ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
            [cur.get(c) for c in cols],
        )
        self.db.commit()

    def event(self, package: str, action: str, detail: str = "") -> None:
        self.db.execute("INSERT INTO events (ts, package, action, detail) VALUES (?,?,?,?)",
                        (now(), package, action, detail))
        self.db.commit()

    def events(self, limit: int = 50) -> list[dict]:
        rows = self.db.execute("SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in reversed(rows)]
