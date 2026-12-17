"""Render the fleet status table."""
from tabulate import tabulate


def render(rows: list[dict]) -> str:
    table = [[r["name"], r["host"], r["version"], "ok" if r["ok"] else "OUT OF POLICY"] for r in rows]
    return tabulate(table, headers=["service", "host", "version", "status"], tablefmt="github")
