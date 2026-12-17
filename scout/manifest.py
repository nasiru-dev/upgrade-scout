"""Read and rewrite pinned dependencies in requirements.txt or pyproject.toml."""
import re
import tomllib
from pathlib import Path

_PIN = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*==\s*([^\s;#]+)")


def read_pins(repo: Path) -> tuple[Path, dict[str, str]]:
    req = repo / "requirements.txt"
    if req.exists():
        pins = {}
        for line in req.read_text().splitlines():
            m = _PIN.match(line)
            if m:
                pins[m.group(1).lower()] = m.group(2)
        return req, pins
    pp = repo / "pyproject.toml"
    if pp.exists():
        deps = tomllib.loads(pp.read_text()).get("project", {}).get("dependencies", [])
        pins = {}
        for d in deps:
            m = _PIN.match(d)
            if m:
                pins[m.group(1).lower()] = m.group(2)
        return pp, pins
    raise FileNotFoundError(f"no requirements.txt or pyproject.toml in {repo}")


def write_pins(manifest: Path, updates: dict[str, str]) -> None:
    """Rewrite only the version of the given packages, preserving everything else."""
    text = manifest.read_text()
    for name, ver in updates.items():
        pat = re.compile(r"(?im)^(\s*\"?" + re.escape(name) + r"\s*==\s*)([^\s;#\"]+)")
        text, n = pat.subn(lambda m: m.group(1) + ver, text)
        if n != 1:
            raise ValueError(f"could not find a unique pin for {name} in {manifest}")
    manifest.write_text(text)


def load_config(repo: Path) -> dict:
    cfg = repo / "upgrade-scout.toml"
    return tomllib.loads(cfg.read_text()) if cfg.exists() else {"packages": {}}
