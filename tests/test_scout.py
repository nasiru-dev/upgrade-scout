"""Unit tests for Upgrade Scout's deterministic tools (no network, no LLM)."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

from scout import changelog, core, impact, manifest
from scout.versions import bump_kind, parse

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "fixtures"
BT = chr(96)


def test_versions():
    assert parse("2.8.1") > parse("1.26.20")
    assert parse("2.9.0.post1") > parse("2.9.0")
    assert bump_kind("1.26.20", "2.8.1") == "major"
    assert bump_kind("3.7", "3.22") == "minor"
    assert bump_kind("2.0", "2.0") == "none"


def test_rst_slice_is_range_bounded_and_filtered():
    d = changelog.relevant_diff((FIX / "changelogs/urllib3.txt").read_text(), "1.26.20", "2.8.1")
    assert d["versions"][0] == "2.8.1" and d["versions"][-1] == "2.0.0"
    assert "method_whitelist" in d["diff"]
    assert d["filtered_chars"] < d["raw_chars"] / 4  # token budget: at least 4x smaller


def test_md_and_dash_changelogs():
    idna = changelog.relevant_diff((FIX / "changelogs/idna.txt").read_text(), "3.7", "3.22")
    assert idna["versions"][0] == "3.22" and "3.7" not in idna["versions"]
    tab = changelog.relevant_diff((FIX / "changelogs/tabulate.txt").read_text(), "0.9.0", "0.10.0")
    assert tab["versions"] == ["0.10.0"] and "PRESERVE_STERILITY" in tab["diff"]


def test_noise_stripped():
    assert changelog.clean("Removed X (:issue:" + BT + "407" + BT + ")") == "Removed X"


def _mini_repo(tmp_path: Path) -> Path:
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "net.py").write_text(
        "import urllib3 as u3\n"
        "from urllib3.util.retry import Retry as R\n"
        "a = R(total=1,\n      method_whitelist={'GET'})\n"
        "b = u3.util.Retry(method_whitelist=None)\n"
        "c = R(allowed_methods={'GET'})\n"
        "# method_whitelist mentioned in a comment only\n"
    )
    (tmp_path / "app" / "ver.py").write_text("from packaging.version import Version\nVersion('1')\n")
    return tmp_path


def test_impact_finds_exact_keyword_lines(tmp_path):
    repo = _mini_repo(tmp_path)
    hits = impact.find_call_sites(repo, "urllib3", [{"symbol": "urllib3.util.retry.Retry", "param": "method_whitelist", "change": "removed"}])
    assert [(h["file"], h["line"]) for h in hits] == [("app/net.py", 4), ("app/net.py", 5)]
    assert all(h["rg_confirmed"] for h in hits)


def test_impact_dotted_param_fallback_and_zero_hits(tmp_path):
    repo = _mini_repo(tmp_path)
    hits = impact.find_call_sites(repo, "urllib3", [{"symbol": "Retry.method_whitelist"}])
    assert [h["line"] for h in hits] == [4, 5]
    assert impact.find_call_sites(repo, "packaging", [{"symbol": "packaging.version.LegacyVersion"}]) == []
    assert len(impact.find_call_sites(repo, "packaging", [{"symbol": "Version"}])) == 2  # import + call


def test_write_pins_preserves_file(tmp_path):
    req = tmp_path / "requirements.txt"
    req.write_text("# c\nidna==3.7\nurllib3==1.26.20  # keep\n")
    manifest.write_pins(req, {"idna": "3.22"})
    assert req.read_text() == "# c\nidna==3.22\nurllib3==1.26.20  # keep\n"


def test_full_offline_pipeline_and_memory(tmp_path):
    repo = tmp_path / "sample-app"
    shutil.copytree(ROOT / "sample-app", repo, ignore=shutil.ignore_patterns(".venv", ".upgrade-scout", "__pycache__"))
    first = core.prepare(repo, FIX)
    need = {r["package"] for r in first["packages"] if r["status"] == "needs-extraction"}
    assert need == {"idna", "packaging", "tabulate", "urllib3"}
    syms = {
        "urllib3": [{"symbol": "urllib3.util.retry.Retry", "param": "method_whitelist", "change": "removed", "version": "2.0.0"}],
        "packaging": [{"symbol": "packaging.version.LegacyVersion", "change": "removed", "version": "22.0"}],
        "tabulate": [{"symbol": "tabulate.PRESERVE_STERILITY", "change": "removed", "version": "0.10.0"}],
        "idna": [],
    }
    res = core.analyze(repo, syms)
    v = {r["package"]: r["verdict"] for r in res["packages"]}
    assert v == {"urllib3": "breaks-code", "packaging": "safe", "tabulate": "safe", "idna": "safe"}
    u = next(r for r in res["packages"] if r["package"] == "urllib3")
    assert [(h["file"], h["line"]) for h in u["call_sites"]] == [("fleetcheck/http.py", 16)]
    core.defer(repo, "urllib3", "needs allowed_methods migration")
    second = core.prepare(repo, FIX)
    st = {r["package"]: r["status"] for r in second["packages"]}
    assert st["urllib3"] == "deferred-remembered" and st["packaging"] == "cached-extraction"
    res2 = core.analyze(repo, {})  # nothing to extract: zero LLM work on rescan
    assert {r["package"]: r["verdict"] for r in res2["packages"]}["urllib3"] == "deferred"


def test_cli_error_is_json(tmp_path):
    out = subprocess.run([sys.executable, "-m", "scout", "defer", "--repo", str(tmp_path), "x", "--reason", "r"],
                         cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 1 and "error" in json.loads(out.stdout)
