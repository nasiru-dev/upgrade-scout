"""Render screenshots, video frames and the demo video from the REAL run artefacts in submission/evidence.

Nothing here invents output: every terminal panel is text read from the raw OpenClaw JSON envelopes,
the ledger, or saved pytest logs.
"""
import json
import re
import sqlite3
import subprocess
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "submission" / "evidence" / "raw"
SHOTS = ROOT / "submission" / "screenshots"
DEMO = ROOT / "submission" / "demo"
FRAMES = DEMO / "frames"
APP = str(ROOT / "sample-app")
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
SANSB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
W, H = 1920, 1080
BG, FG, DIM = (13, 17, 23), (230, 237, 243), (139, 148, 158)
COLORS = {"BREAKS": (248, 81, 73), "SAFE": (63, 185, 80), "DEFERRED": (210, 153, 34), "UPGRADED": (88, 166, 255),
          "passed": (63, 185, 80), "FAILED": (248, 81, 73), "failed": (248, 81, 73), "TypeError": (248, 81, 73)}
LABEL = "REAL OUTPUT · OpenClaw 2026.12.14 · google/gemini-3.5-flash-lite · 2026-12-17"


def font(p, s):
    return ImageFont.truetype(p, s)


def draw_line(d, x, y, line, f, base=FG):
    # colour whole tokens that match a verdict / pytest keyword
    for tok in re.split(r"(\s+)", line):
        c = base
        for k, col in COLORS.items():
            if k in tok:
                c = col
        if tok.startswith("$ "):
            c = (126, 231, 135)
        d.text((x, y), tok, font=f, fill=c)
        x += d.textlength(tok, font=f)


def terminal(title, blocks, caption=None, size=24):
    img = Image.new("RGB", (W, H), (22, 27, 34))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((60, 60, W - 60, H - 110), 18, fill=BG, outline=(48, 54, 61), width=2)
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse((90 + i * 34, 84, 110 + i * 34, 104), fill=c)
    d.text((220, 80), title, font=font(SANS, 24), fill=DIM)
    f = font(MONO, size)
    y, lh = 140, int(size * 1.42)
    for kind, text in blocks:
        for raw in text.splitlines() or [""]:
            for line in (textwrap.wrap(raw, 112, subsequent_indent="  ", drop_whitespace=False) if len(raw) > 112 else [raw]):
                if y > H - 160:
                    break
                draw_line(d, 100, y, line, f, DIM if kind == "dim" else FG)
                y += lh
        y += lh // 2
    d.text((60, H - 80), LABEL, font=font(SANS, 22), fill=DIM)
    if caption:
        cw = d.textlength(caption, font=font(SANSB, 30))
        d.text((W - 60 - cw, H - 88), caption, font=font(SANSB, 30), fill=(255, 255, 255))
    return img


def card(title, lines, sub=None):
    img = Image.new("RGB", (W, H), (13, 17, 23))
    d = ImageDraw.Draw(img)
    d.text((140, 220), title, font=font(SANSB, 76), fill=(255, 255, 255))
    y = 360
    if sub:
        d.text((140, y), sub, font=font(SANS, 38), fill=(255, 166, 87)); y += 90
    for l in lines:
        d.text((140, y), l, font=font(SANS, 36), fill=FG); y += 62
    d.text((140, H - 110), "Every number on this card comes from the real run logged in submission/evidence/", font=font(SANS, 24), fill=DIM)
    return img


def env(name):
    return json.loads((RAW / f"{name}.json").read_text())


def usage_line(e):
    u = e.get("usage") or {}
    return (f"[agent exec envelope] ok={e['ok']} turns={e.get('assistantTurns')} tokens in={u.get('input')} "
            f"out={u.get('output')} cacheRead={u.get('cacheRead')} total={u.get('total')} tools={e['toolSummary']['tools']}")


def cmd(prompt):
    return "$ openclaw agent exec \"" + prompt.replace(APP, "$APP") + "\" --model google/gemini-3.5-flash-lite --code-mode direct --json"


PROMPTS = {
    "01-scan": f"scan {APP} (offline demo mode)",
    "02-defer": f"defer urllib3 --reason \"Retry(method_whitelist=...) must be migrated to allowed_methods first; owner: platform team\" in {APP}",
    "03-apply": f"apply safe in {APP}",
    "04-rescan": f"scan {APP} (offline demo mode)",
}


def turn_panel(name, caption, extra=None):
    e = env(name)
    final = e["final"].replace("```text", "").replace("```", "").strip("\n")
    return terminal(f"Turn {name[:2]} · Upgrade Scout via OpenClaw", [("pre", cmd(PROMPTS[name])), ("pre", final), ("dim", usage_line(e))] + (extra or []), caption)


def ledger_panel():
    db = sqlite3.connect(ROOT / "submission" / "evidence" / "ledger-after-run.sqlite")
    rows = db.execute("SELECT ts, package, action, detail FROM events WHERE package != '*' ORDER BY id").fetchall()
    lines = ["$ sqlite3 sample-app/.upgrade-scout/ledger.sqlite \"SELECT ts, package, action, detail FROM events\""]
    for ts, p, a, det in rows:
        lines.append(f"{ts[11:19]}  {p:<10} {a:<7} {det[:92]}")
    pk = db.execute("SELECT name, verdict, defer_reason FROM packages ORDER BY name").fetchall()
    lines.append("")
    lines.append("$ ... \"SELECT name, verdict, defer_reason FROM packages\"")
    for n, v, r in pk:
        lines.append(f"{n:<10} {v.upper():<9} {r or ''}")
    return terminal("Persistent upgrade ledger (SQLite) · the only memory between OpenClaw runs", [("pre", "\n".join(lines))], "State survives every run", size=21)


def blind_panel():
    t = (ROOT / "submission" / "evidence" / "blind-upgrade-pytest.txt").read_text().strip()
    return terminal("Control experiment · what a blind 'bump everything' PR does", [
        ("pre", "$ pip install packaging==26.4 urllib3==2.8.1 tabulate==0.10.0 idna==3.22 && pytest -q"), ("pre", t),
        ("dim", "Same sample-app, all four deps bumped blindly: CI fails with TypeError at the Retry(...) call that Upgrade Scout pinned to fleetcheck/http.py:16.")],
        "Blind bump = red CI")


def main():
    SHOTS.mkdir(parents=True, exist_ok=True); FRAMES.mkdir(parents=True, exist_ok=True)
    for f in FRAMES.glob("*.png"):
        f.unlink()
    tok = {k: 0 for k in ("input", "output", "cacheRead", "total")}
    for n in PROMPTS:
        u = env(n)["usage"]
        for k in tok:
            tok[k] += u.get(k) or 0
    shots = {
        "01-scan-verdicts.png": turn_panel("01-scan", "Scan: 1 break, pinned to file:line"),
        "02-defer.png": turn_panel("02-defer", "Defer with a reason"),
        "03-apply-safe-pytest.png": turn_panel("03-apply", "Apply safe: 3 bumps, pytest green",
                                                [("pre", "$ cat sample-app/requirements.txt   # after the run\n" + (ROOT / "submission" / "evidence" / "requirements-after-run.txt").read_text().strip())]),
        "04-rescan-remembered.png": turn_panel("04-rescan", "Rescan: deferral remembered"),
        "05-ledger.png": ledger_panel(),
        "06-blind-upgrade-control.png": blind_panel(),
    }
    for name, img in shots.items():
        img.save(SHOTS / name)
    title = card("Upgrade Scout", [
        "Dependabot opens blind PRs.",
        "Upgrade Scout proves which breaking changes actually hit your code, at file:line.",
        "", "An OpenClaw tool plugin + skill · Gemini extracts symbols · AST finds call sites",
        "OpenClaw Challenge: Round 2 · Workshop Wonders"], None)
    setup = card("The setup (real, reproducible)", [
        "sample-app/ (fleetcheck): 4 pinned deps, 10 pytest tests",
        "  tabulate 0.9.0 -> 0.10.0  and  idna 3.7 -> 3.22   (minor bumps)",
        "  packaging 21.3 -> 26.4   (scary major: LegacyVersion removed)",
        "  urllib3 1.26.20 -> 2.8.1  (major: Retry(method_whitelist=) removed)",
        "Changelogs: 87,000 raw chars -> about 10,200 risk lines sent to Gemini",
        "4 separate OpenClaw runs; the SQLite ledger is the only memory"], None)
    end = card("Result", [
        "4 outdated deps triaged. 1 real break found at fleetcheck/http.py:16.",
        "3 upgrades applied (incl. a 5-major packaging jump), pytest 10/10 passed.",
        "Deferral remembered on the next run with zero re-extraction.",
        f"Whole session: {tok['total']:,} Gemini tokens ({tok['input']:,} in / {tok['output']:,} out, {tok['cacheRead']:,} cached reads).",
        "Blind bump of all four: 2 tests fail with TypeError.",
        "Code, fixtures and raw run logs: repo link in the DEV post"], None)
    seq = [(title, 5), (setup, 7), (shots["01-scan-verdicts.png"], 10), (shots["02-defer.png"], 5),
           (shots["03-apply-safe-pytest.png"], 6), (shots["04-rescan-remembered.png"], 8),
           (shots["05-ledger.png"], 6), (shots["06-blind-upgrade-control.png"], 6), (end, 7)]
    lst = []
    for i, (img, dur) in enumerate(seq):
        p = FRAMES / f"{i:02d}.png"; img.save(p)
        lst.append(f"file '{p}'\nduration {dur}")
    lst.append(f"file '{FRAMES / f'{len(seq) - 1:02d}.png'}'")
    (FRAMES / "list.txt").write_text("\n".join(lst) + "\n")
    out = DEMO / "upgrade_scout_demo.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(FRAMES / "list.txt"),
                    "-vf", "fps=30,format=yuv420p", "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-tune", "stillimage",
                    "-an", "-t", str(sum(d for _, d in seq)), "-movflags", "+faststart", str(out)], check=True)
    gif = DEMO / "demo_replay.gif"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(out), "-vf",
                    "fps=2,scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=64[p];[b][p]paletteuse",
                    str(gif)], check=True)
    print(json.dumps({"tokens": tok, "video": str(out), "gif": str(gif), "shots": sorted(shots)}))


if __name__ == "__main__":
    main()
