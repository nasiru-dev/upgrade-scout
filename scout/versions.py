"""Tiny, dependency-free version helpers (PEP 440 subset: release + .postN)."""
import re

_V = re.compile(r"^v?(\d+(?:\.\d+)*)(?:\.post(\d+))?$")


def parse(v: str) -> tuple:
    m = _V.match(v.strip())
    if not m:
        raise ValueError(f"unsupported version: {v!r}")
    rel = tuple(int(x) for x in m.group(1).split("."))
    rel = rel + (0,) * (4 - len(rel)) if len(rel) < 4 else rel
    return rel + (int(m.group(2) or 0),)


def bump_kind(old: str, new: str) -> str:
    a, b = parse(old), parse(new)
    if b <= a:
        return "none"
    if a[0] != b[0]:
        return "major"
    if a[1] != b[1]:
        return "minor"
    return "patch"
