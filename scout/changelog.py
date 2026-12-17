"""Slice a changelog to the (installed, target] range and keep only API-risk lines.

Deterministic: no model involved. Its output is all the LLM ever sees, so this
is where token spend is decided.
"""
import hashlib
import re

from .versions import parse

BT = chr(96)  # backtick, used by reStructuredText roles
VER = r"v?(\d+(?:\.\d+){1,3}(?:\.post\d+)?)"
_RST_UNDER = re.compile(r"^[=~\-^*]{3,}\s*$")
_MD_HEAD = re.compile(r"^#{1,4}\s*(?:version\s+)?" + VER + r"\b", re.I)
_RST_HEAD = re.compile(r"^(?:version\s+)?" + VER + r"(?:\s|$)", re.I)
_DASH_HEAD = re.compile(r"^-\s+" + VER + r":\s*(.*)$")
RISK = re.compile(
    r"\bremov|deprecat|\brenam|\breplaced\b|no longer|breaking|incompatib|"
    r"must now be|is now required|keyword-only",
    re.I,
)
_NOISE = [
    (re.compile(r"\s*\(\s*" + BT + r"#\d+ <[^>]+>" + BT + r"__(?:,\s*" + BT + r"#\d+ <[^>]+>" + BT + r"__)*\s*\)"), ""),
    (re.compile(r"\s*\(:(?:issue|pull|pr):" + BT + r"\d+" + BT + r"(?:,\s*:(?:issue|pull|pr):" + BT + r"\d+" + BT + r")*\)"), ""),
    (re.compile(r"\s*\(gh (?:pr|issue) #\d+\)"), ""),
    (re.compile(r":(?:func|meth|class|attr|mod|data):" + BT + r"~?([^" + BT + r"<]+?)(?:\s*<[^>]+>)?" + BT), r"\1"),
]


def sections(text: str) -> list[tuple[str, list[str]]]:
    """Return [(version, body_lines)] for every version heading found."""
    lines = text.splitlines()
    heads = []  # (line_index, version, first_body_index, inline_text)
    for i, line in enumerate(lines):
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        m = _MD_HEAD.match(line)
        if m:
            heads.append((i, m.group(1), i + 1, ""))
            continue
        m = _DASH_HEAD.match(line)
        if m:
            heads.append((i, m.group(1), i + 1, m.group(2)))
            continue
        m = _RST_HEAD.match(line)
        if m and _RST_UNDER.match(nxt):
            heads.append((i, m.group(1), i + 2, ""))
    out = []
    for n, (i, ver, body, inline) in enumerate(heads):
        end = heads[n + 1][0] if n + 1 < len(heads) else len(lines)
        out.append((ver, ([inline] if inline else []) + lines[body:end]))
    return out


def _is_sub(line: str, nxt: str) -> bool:
    s = line.strip()
    if not s:
        return False
    if _RST_UNDER.match(nxt) or re.match(r"^#{2,6}\s", line):
        return True
    return bool(re.match(r"^[A-Z][\w ,&/-]{2,40}:$", s))


def _items(body: list[str]) -> list[tuple[str, str]]:
    """Group body lines into (subheading, item_text) pairs."""
    items, cur, sub = [], [], ""
    bullet = re.compile(r"^\s*[*-]\s")
    has_bullets = any(bullet.match(l) for l in body)

    def flush():
        if cur:
            items.append((sub, " ".join(s.strip() for s in cur)))
            cur.clear()

    for j, line in enumerate(body):
        nxt = body[j + 1] if j + 1 < len(body) else ""
        if _RST_UNDER.match(line):
            continue
        if _is_sub(line, nxt):
            flush()
            sub = line.strip().strip("#:").strip()
        elif not line.strip():
            flush()
        elif not has_bullets:
            flush()
            cur.append(line)
        elif bullet.match(line):
            flush()
            cur.append(bullet.sub("", line))
        elif cur:
            cur.append(line)
    flush()
    return items


def clean(s: str) -> str:
    for pat, rep in _NOISE:
        s = pat.sub(rep, s)
    return re.sub(r"\s+", " ", s).strip()


def relevant_diff(text: str, installed: str, target: str) -> dict:
    lo, hi = parse(installed), parse(target)
    picked = [(v, b) for v, b in sections(text) if lo < parse(v) <= hi]
    raw = "\n".join("\n".join(b) for _, b in picked)
    kept = []
    for ver, body in picked:
        for sub, item in _items(body):
            if RISK.search(item) or RISK.search(sub):
                kept.append(f"[{ver}] {clean(item)}")
    diff = "\n".join(kept)
    return {
        "versions": [v for v, _ in picked],
        "raw_chars": len(raw),
        "filtered_chars": len(diff),
        "diff": diff,
        "diff_sha": hashlib.sha256(diff.encode()).hexdigest()[:16],
    }
