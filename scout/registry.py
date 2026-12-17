"""Latest-version and changelog lookup: live (PyPI + raw changelog URL) or offline fixtures."""
import json
import urllib.request
from pathlib import Path

UA = {"User-Agent": "upgrade-scout/0.1"}


def _get(url: str) -> str:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode("utf-8", "replace")


class Registry:
    def __init__(self, fixtures: Path | None = None):
        self.fixtures = fixtures

    @property
    def mode(self) -> str:
        return "offline-fixtures" if self.fixtures else "live"

    def latest(self, pkg: str) -> str:
        if self.fixtures:
            return json.loads((self.fixtures / "pypi" / f"{pkg}.json").read_text())["info"]["version"]
        return json.loads(_get(f"https://pypi.org/pypi/{pkg}/json"))["info"]["version"]

    def changelog(self, pkg: str, url: str) -> str:
        if self.fixtures:
            return (self.fixtures / "changelogs" / f"{pkg}.txt").read_text()
        return _get(url)
