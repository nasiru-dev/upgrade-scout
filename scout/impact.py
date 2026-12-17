"""Deterministic code-impact search: AST import/attribute/call resolution, cross-checked with ripgrep.

Line numbers come from Python's own parser, never from the model.
"""
import ast
import json
import shutil
import subprocess
from pathlib import Path

SKIP_DIRS = {".venv", "venv", ".git", "node_modules", "__pycache__", ".upgrade-scout", "site-packages", ".tox"}


def py_files(repo: Path):
    for p in sorted(repo.rglob("*.py")):
        if not SKIP_DIRS.intersection(p.relative_to(repo).parts):
            yield p


class _Refs(ast.NodeVisitor):
    """Collect fully-qualified references (via import aliases) and call keywords."""

    def __init__(self):
        self.alias: dict[str, str] = {}
        self.refs: list[tuple[int, str]] = []  # (line, qualified name)
        self.calls: list[tuple[str, str, int]] = []  # (qualified callee, keyword, line)

    def visit_Import(self, node):
        for a in node.names:
            if a.asname:
                self.alias[a.asname] = a.name
            else:
                root = a.name.split(".")[0]
                self.alias[root] = root
            self.refs.append((node.lineno, a.name))

    def visit_ImportFrom(self, node):
        if node.level or not node.module:
            return
        for a in node.names:
            q = f"{node.module}.{a.name}"
            self.alias[a.asname or a.name] = q
            self.refs.append((node.lineno, q))

    def resolve(self, node) -> str | None:
        if isinstance(node, ast.Name):
            return self.alias.get(node.id)
        if isinstance(node, ast.Attribute):
            base = self.resolve(node.value)
            return f"{base}.{node.attr}" if base else None
        return None


def _collect(tree: ast.AST) -> _Refs:
    v = _Refs()
    for node in ast.walk(tree):  # imports first so aliases exist before resolution
        if isinstance(node, ast.Import):
            v.visit_Import(node)
        elif isinstance(node, ast.ImportFrom):
            v.visit_ImportFrom(node)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Name, ast.Attribute)) and isinstance(getattr(node, "ctx", None), ast.Load):
            q = v.resolve(node)
            if q:
                v.refs.append((node.lineno, q))
        elif isinstance(node, ast.Call):
            q = v.resolve(node.func)
            if q:
                for kw in node.keywords:
                    if kw.arg:
                        v.calls.append((q, kw.arg, kw.value.lineno))
    return v


def _rg_lines(repo: Path, word: str) -> set[tuple[str, int]]:
    rg = shutil.which("rg")
    if not rg:
        return set()
    args = [rg, "--json", "-w", "-F", "--type", "py"]
    for d in SKIP_DIRS:
        args += ["--glob", f"!{d}/**"]
    out = subprocess.run(args + [word, str(repo)], capture_output=True, text=True).stdout
    found = set()
    for line in out.splitlines():
        ev = json.loads(line)
        if ev.get("type") == "match":
            path = Path(ev["data"]["path"]["text"]).resolve().relative_to(repo.resolve())
            found.add((str(path), ev["data"]["line_number"]))
    return found


def find_call_sites(repo: Path, import_root: str, symbols: list[dict]) -> list[dict]:
    """Return one hit per (symbol, file, line). Symbols: {symbol, param?, change?, version?}."""
    trees = {}
    for p in py_files(repo):
        try:
            trees[p] = (_collect(ast.parse(p.read_text(), filename=str(p))), p.read_text().splitlines())
        except SyntaxError:
            continue
    hits = []
    for sym in symbols:
        dotted = sym["symbol"].strip().strip("()")
        parts = dotted.split(".")
        param = (sym.get("param") or "").strip() or None
        # "Retry.method_whitelist" with no param: also try it as (Retry, keyword method_whitelist)
        alt = (parts[-2], parts[-1]) if not param and len(parts) >= 2 and parts[-2][:1].isupper() else None
        word = param or parts[-1]
        rg = _rg_lines(repo, word)
        for path, (v, src) in trees.items():
            rel = str(path.relative_to(repo))
            seen = set()

            def add(line, how):
                if line in seen:
                    return
                seen.add(line)
                hits.append({
                    "symbol": dotted, "param": param, "change": sym.get("change", "removed"),
                    "version": sym.get("version"), "file": rel, "line": line, "match": how,
                    "code": src[line - 1].strip(), "rg_confirmed": (rel, line) in rg,
                })

            def in_pkg(q):
                return q.split(".")[0] == import_root

            if param:
                for q, kw, line in v.calls:
                    if in_pkg(q) and q.split(".")[-1] == parts[-1] and kw == param:
                        add(line, f"keyword {param}= in call to {q}")
            else:
                for line, q in v.refs:
                    if in_pkg(q) and q.split(".")[-1] == parts[-1]:
                        add(line, f"reference to {q}")
                if alt:
                    for q, kw, line in v.calls:
                        if in_pkg(q) and q.split(".")[-1] == alt[0] and kw == alt[1]:
                            add(line, f"keyword {alt[1]}= in call to {q}")
    hits.sort(key=lambda h: (h["file"], h["line"]))
    return hits
