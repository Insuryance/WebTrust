"""Build docs/IMPROVEMENTS.md, the page that shows how accuracy changed and why.

    python benchmarks/history.py

Reads every archived run in benchmarks/runs/<date>-<kind>[-n]/latest.json and every change note in
benchmarks/changes/<date>.md, then writes:

* docs/IMPROVEMENTS.md       - the scoreboard, one entry per day of work, newest first
* docs/accuracy-history.svg  - accuracy, fakes caught and false alarms on every evaluation run

Only runs on sites that tuning never saw are plotted (baseline, holdout, weekly). Calibration runs
are listed for completeness but never used as evidence of improvement.

The routine for a day of work is in docs/DAILY.md.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "benchmarks" / "runs"
CHANGES = ROOT / "benchmarks" / "changes"
DOCS = ROOT / "docs"
EVAL_KINDS = ("baseline", "holdout", "weekly")

# Validated categorical slots 1-3 (dataviz reference palette). Orange and aqua sit under 3:1 on
# white, so every line is also labelled at its end in text ink and the numbers are in the table.
SERIES = [("accuracy", "Accuracy", "#257de0"), ("recall", "Fakes caught", "#f47230"), ("fpr", "False alarms", "#00b894")]
INK, INK_SOFT, GRID = "#1d2433", "#5b6170", "#e3e4dd"


def runs():
    out = []
    for d in sorted(RUNS.iterdir()):
        f = d / "latest.json"
        if not f.exists():
            continue
        m = re.match(r"(\d{4}-\d{2}-\d{2})-([a-z]+)(?:-(\d+))?$", d.name)
        if not m:
            continue
        j = json.loads(f.read_text())
        out.append({"dir": d.name, "date": m.group(1), "kind": m.group(2), "n": int(m.group(3) or 1),
                    "sites": j["n_scanned"], "fake": j["n_fake"], "real": j["n_real"], "m": j["metrics"],
                    "low_risk_fakes": (j.get("flag_at_unverified") or {}).get("fn"),
                    "agreed": (j.get("maker_checker") or {}).get("agreed"), "rules": j.get("rules_version", "")})
    return out


def label(r):
    kind = {"baseline": "First run", "holdout": "Holdout", "weekly": "Weekly", "calibration": "Calibration"}.get(r["kind"], r["kind"])
    return f"{r['date']} {kind}" + (f" {r['n']}" if r["kind"] in ("holdout", "calibration") else "")


def pct(x):
    return f"{x * 100:.1f}%"


def svg(evals):
    W, H, L, R, T, B = 760, 330, 54, 190, 24, 64
    pw, ph = W - L - R, H - T - B
    n = len(evals)
    xs = [L + (pw * i / max(1, n - 1) if n > 1 else pw / 2) for i in range(n)]
    y = lambda v: T + ph * (1 - v)  # noqa: E731
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif" role="img" aria-label="Accuracy, fakes caught and false alarms on every evaluation run">',
             f'<rect width="{W}" height="{H}" fill="#ffffff"/>']
    for v in (0, .25, .5, .75, 1):
        parts.append(f'<line x1="{L}" x2="{L + pw}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="{GRID}" stroke-width="1"/>')
        parts.append(f'<text x="{L - 8}" y="{y(v) + 4:.1f}" font-size="11" fill="{INK_SOFT}" text-anchor="end">{int(v * 100)}%</text>')
    for i, r in enumerate(evals):
        kind = {"baseline": "first run", "holdout": f"holdout {r['n']}", "weekly": "weekly"}[r["kind"]]
        parts.append(f'<text x="{xs[i]:.1f}" y="{T + ph + 18}" font-size="11" fill="{INK_SOFT}" text-anchor="middle">{r["date"][5:]}</text>')
        parts.append(f'<text x="{xs[i]:.1f}" y="{T + ph + 32}" font-size="11" fill="{INK_SOFT}" text-anchor="middle">{kind}</text>')
    ends = []
    for key, name, color in SERIES:
        pts = [(xs[i], y(r["m"][key])) for i, r in enumerate(evals)]
        if len(pts) > 1:
            parts.append(f'<polyline points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in pts)}" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round"/>')
        for a, b in pts:
            parts.append(f'<circle cx="{a:.1f}" cy="{b:.1f}" r="4" fill="{color}" stroke="#ffffff" stroke-width="2"/>')
        ends.append([pts[-1][1], name, evals[-1]["m"][key], color])
    ends.sort()
    for i in range(1, len(ends)):          # keep end labels at least 16px apart
        ends[i][0] = max(ends[i][0], ends[i - 1][0] + 16)
    for yy, name, v, color in ends:
        parts.append(f'<circle cx="{L + pw + 14}" cy="{yy - 4:.1f}" r="4" fill="{color}"/>')
        parts.append(f'<text x="{L + pw + 24}" y="{yy:.1f}" font-size="12" fill="{INK}"><tspan font-weight="700">{pct(v)}</tspan> {name}</text>')
    parts.append(f'<text x="{L}" y="{H - 8}" font-size="11" fill="{INK_SOFT}">Every point is a separate set of live sites that were not used to tune the rules.</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def main():
    rs = runs()
    evals = [r for r in rs if r["kind"] in EVAL_KINDS]
    DOCS.mkdir(exist_ok=True)
    (DOCS / "accuracy-history.svg").write_text(svg(evals) + "\n")
    latest, first = evals[-1], evals[0]
    lines = [
        "# How WebTrust gets better",
        "",
        "Each day of work ends with a test on live websites that were **not** used to tune the rules: confirmed",
        "phishing and scam pages from OpenPhish, Phishing.Database and ScamSniffer, against genuine sites from",
        "Tranco and GitHub Pages. This page records each test and what changed before it.",
        "How a day of work runs is in [DAILY.md](DAILY.md).",
        "",
        f"**Latest:** {pct(latest['m']['accuracy'])} accuracy on {latest['sites']} live sites ({label(latest)}). "
        f"**First run:** {pct(first['m']['accuracy'])}.",
        "",
        "![Accuracy, fakes caught and false alarms on every evaluation run](accuracy-history.svg)",
        "",
        "## Every test on unseen sites",
        "",
        "| Run | Sites | Accuracy | Precision | Fakes caught | Genuine sites wrongly flagged | Fakes given \"Low risk\" | Maker-checker agreed | Rules |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in reversed(evals):
        m = r["m"]
        lr = f"{r['low_risk_fakes']} of {r['fake']}" if r["low_risk_fakes"] is not None else ""
        ag = pct(r["agreed"]) if r["agreed"] is not None else ""
        lines.append(f"| [{label(r)}](../benchmarks/runs/{r['dir']}/latest.md) | {r['sites']} | {pct(m['accuracy'])} | {pct(m['precision'])} | "
                     f"{pct(m['recall'])} | {pct(m['fpr'])} | {lr} | {ag} | `{r['rules']}` |")
    lines += ["", "Runs differ by a few points even with the same rules, because each draws different live sites. "
              "Read a single change of under ~4 points as noise.", "",
              "Calibration runs, used only to fit weights: " +
              ", ".join(f"[{label(r)}](../benchmarks/runs/{r['dir']}/latest.md) ({r['sites']} sites)" for r in rs if r["kind"] == "calibration"),
              "", "## What changed, day by day", ""]
    for note in sorted(CHANGES.glob("*.md"), reverse=True):
        lines += [note.read_text().strip(), ""]
    nxt = ROOT / "benchmarks" / "NEXT.md"
    if nxt.exists():
        lines += [nxt.read_text().strip(), ""]
    (DOCS / "IMPROVEMENTS.md").write_text("\n".join(lines).rstrip() + "\n")
    print(f"wrote docs/IMPROVEMENTS.md ({len(evals)} evaluation runs, {len(list(CHANGES.glob('*.md')))} change notes)")


if __name__ == "__main__":
    main()
