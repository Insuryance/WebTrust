"""Refit the points each check carries, from a benchmark run that logged every triggered check.

    python benchmarks/calibrate.py benchmarks/runs/<run>/results.jsonl --out src/webtrust/data/weights.json

The scoring rules stay exactly as published (worst red per group, best green per group, green cap,
the same logistic curve and bands, gates as floors). Only the points move, and only within limits:

* a red stays red and a green stays green: a check can be turned down to 0 but never flipped;
* points move in half-point steps between 0 and 6 (reds) or 0 and -4 (greens);
* a check needs at least MIN_SUPPORT sites where it fired before it is refit at all;
* every move is pulled back toward the published value (an L2 penalty), so rare checks barely move.

Coordinate descent on log-loss. The output is a table keyed "ID@points" so checks with several
outcomes (U-D01 is +2, +1 or -2 depending on age) keep them separate.

Honesty rule: weights fitted on one run are only ever reported against a *different* run
(build_dataset.py --exclude), never against the sites they were fitted on.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from urllib.parse import urlparse  # noqa: E402

from webtrust.checks.base import catalog, describes_platform  # noqa: E402
from webtrust.checks.domain import TRUST_WORDS  # noqa: E402
from webtrust.domains import brand_owning, brand_tokens_in, machine_made, parse_host, site_name  # noqa: E402
from webtrust.scoring import GREEN_CAP, MIDPOINT, SLOPE  # noqa: E402

MIN_SUPPORT = 6
PENALTY = 0.001   # chosen by 5-fold cross-validation on the 2026-12-07 calibration run
# 2026-12-09: with a fixed FAKE_SHARE of 0.25 and the previous weights as prior, 5-fold CV on that
# day's calibration run gave 84.9% accuracy, 75.4% recall, 7.8% false positives (vs 83.8 / 70.2 / 5.7
# with no refit). Shares of 0.2 and 0.3 traded recall for false alarms on either side.
FLAG_AT = 0.45
FAKE_SHARE = 0.25   # see loss(); None falls back to BALANCE
BALANCE = 0.25   # chosen by cross-validation: ~79% recall at ~8% false positives on the calibration half


def key(cid, pts):
    return f"{cid}@{pts}"


def load(path):
    rows = [json.loads(line) for line in open(path)]
    rows = [r for r in rows if r.get("reachable") and "triggered" in r and "error" not in r]
    for r in rows:   # apply the current free-platform rules, so runs logged before them can be pooled
        h = parse_host(urlparse(r["url"]).hostname or "")
        if h.shared_platform:
            t = {k: v for k, v in r["triggered"].items() if k in catalog() and not describes_platform(k)}
            name = site_name(h)
            acts = any(k in t for k in ("U-I01", "U-I02", "U-B18")) or any(w in name for w in TRUST_WORDS) or brand_tokens_in(name)
            t["U-D10"] = 3 if acts else 2 if machine_made(name) else 1
            r["triggered"] = t
        regate(r, h)
    return rows


def pool(paths):
    """Rows from several runs, one per site: the latest scan wins."""
    rows = [r for path in paths for r in load(path)]
    seen, out = set(), []
    for r in reversed(rows):
        site = parse_host(urlparse(r["url"]).hostname or "").site
        if site not in seen:
            seen.add(site)
            out.append(r)
    return out[::-1]


def regate(r, h):
    """Apply the context rules added after the 2026-12-07 runs to gates logged before them."""
    t, ev = r["triggered"], r.get("evidence", {})
    young = t.get("U-D01") in (2, 1)
    secrets = "U-I02" in t or "U-B18" in t
    def demote(cid, pts):
        if t.get(cid) == "gate":
            t[cid] = pts
            r["gates"] = [g for g in r["gates"] if g != cid]
    if t.get("U-L04") == "gate":
        targets = re.findall(r"→ ([\w.-]+)", ev.get("U-L04", ""))
        name = site_name(h)
        copied = any(brand_owning(parse_host(x).registrable) or (len(site_name(parse_host(x))) >= 4 and site_name(parse_host(x)) in name)
                     for x in targets)
        if not (copied or young or secrets):
            demote("U-L04", 3)
    if t.get("BANK-02") == "gate" and not (young or secrets or h.shared_platform):
        demote("BANK-02", 3)
    if t.get("INV-05") == "gate" and not re.search(r"guaranteed (?:daily|weekly|monthly|fixed)|%|risk[- ]free|zero[- ]risk|no[- ]risk|double your",
                                                     ev.get("INV-05", ""), re.I):
        demote("INV-05", 3)
    if t.get("U-B11") == "gate":
        m = re.search(r"https?://([\w.-]+)|://([\w.-]+)", ev.get("U-B11", ""))
        host = (m.group(1) or m.group(2)) if m else None
        foreign = host and parse_host(host).registrable != h.registrable
        if not (foreign or young or h.shared_platform):
            demote("U-B11", 2)
    if t.get("U-T07") == "gate" and not (secrets or any(g != "U-T07" for g in r["gates"])):
        demote("U-T07", 3)


def prob(row, w, groups):
    reds, greens = {}, {}
    for cid, pts in row["triggered"].items():
        if pts == "gate":
            if cid not in row.get("unconfirmed", []):
                continue
            pts = 3          # a gate the checker couldn't reproduce counts as a +3 contradiction
        v = w.get(key(cid, pts), float(pts))
        g = groups.get(cid, cid)
        if v > 0:
            reds[g] = max(reds.get(g, 0.0), v)
        elif v < 0:
            greens[g] = min(greens.get(g, 0.0), v)
    total = sum(reds.values()) + max(sum(greens.values()), GREEN_CAP)
    p = 1 / (1 + math.exp(-SLOPE * (total - MIDPOINT)))
    n_gates = len(row["gates"])
    return max(p, 0.98) if n_gates >= 2 else max(p, 0.95) if n_gates else p


def loss(rows, w, base, groups):
    """Log-loss with the classes partly rebalanced (BALANCE=0: every site equal; 1: both classes equal)."""
    eps = 1e-6
    pos = sum(r["label"] for r in rows) or 1
    neg = (len(rows) - pos) or 1
    # Weight fakes so they make up FAKE_SHARE of the training mass whatever the run's mix, so the
    # probabilities (and the fixed bands) mean the same thing from one calibration run to the next.
    wf = (FAKE_SHARE / (1 - FAKE_SHARE)) * (neg / pos) if FAKE_SHARE else (neg / pos) ** BALANCE
    ll = -sum(wf * math.log(max(eps, prob(r, w, groups))) if r["label"] else math.log(max(eps, 1 - prob(r, w, groups)))
              for r in rows) / (wf * pos + neg)
    return ll + PENALTY * sum((w[k] - base[k]) ** 2 for k in w if k in base)


def metrics(rows, w, groups):
    tp = sum(1 for r in rows if r["label"] and prob(r, w, groups) >= FLAG_AT)
    fp = sum(1 for r in rows if not r["label"] and prob(r, w, groups) >= FLAG_AT)
    pos = sum(r["label"] for r in rows)
    neg = len(rows) - pos
    return {"accuracy": (tp + neg - fp) / len(rows), "recall": tp / pos, "fpr": fp / neg, "precision": tp / max(1, tp + fp)}


def fit(rows, prior=None, only=None):
    """prior: points from an earlier calibration. Checks it covers start from, and are pulled back
    toward, those values; new checks start from their published points."""
    cat = catalog()
    groups = {cid: c["group"] for cid, c in cat.items()}
    support = Counter(key(cid, pts) for r in rows for cid, pts in r["triggered"].items() if pts != "gate")
    base = {k: float(k.split("@")[1]) for k, n in support.items() if n >= MIN_SUPPORT and float(k.split("@")[1]) != 0}
    if prior:
        base.update({k: v for k, v in prior.items() if k in base})
    if only:    # refit only these checks (by id prefix); everything else keeps the prior
        base = {k: v for k, v in base.items() if k.startswith(tuple(only))}
        frozen = {k: v for k, v in (prior or {}).items() if k not in base}
    else:
        frozen = {}
    w = dict(base)
    _loss = loss

    def loss_(rows_, w_, base_, groups_):
        return _loss(rows_, {**frozen, **w_}, base_, groups_)
    best = loss_(rows, w, base, groups)
    for _ in range(6):
        moved = False
        for k in sorted(w, key=lambda k: -support[k]):
            red = float(k.split("@")[1]) > 0
            grid = [x / 2 for x in range(0, 13)] if red else [-x / 2 for x in range(0, 9)]
            for v in grid:
                if v == w[k]:
                    continue
                old = w[k]
                w[k] = v
                cur = loss_(rows, w, base, groups)
                if cur < best - 1e-6:
                    best, moved = cur, True
                else:
                    w[k] = old
        if not moved:
            break
    return w, base, groups, support


def tick(row, w, groups, th):
    """The checker's count (scoring.tick_band) on a logged row."""
    if row["gates"]:
        return 3
    red, weak, green = set(), set(), set()
    for cid, pts in row["triggered"].items():
        if pts == "gate":
            continue
        v = w.get(key(cid, pts), float(pts))
        g = groups.get(cid, cid)
        if v >= 2:
            red.add(g)
        elif v > 0:
            weak.add(g)
        elif v <= -2:
            green.add(g)
    weak -= red
    n = len(red) + len(weak) / 2 - min(len(green), 3) * 0.75
    return 3 if n >= th[2] else 2 if n >= th[1] else 1 if n >= th[0] else 0


def band_index(p):
    return 3 if p >= 0.90 else 2 if p >= 0.45 else 1 if p >= 0.15 else 0


def fit_checker(rows, w, groups):
    """Checker thresholds: the most maker-checker agreement among settings that don't raise the
    published false-alarm rate more than a point above the maker's own.

    Agreement alone picked 1.5 / 2 / 4 on 2026-12-31, which counted two red groups as High risk.
    Because a one-band disagreement publishes the riskier band, that pushed the holdout false-alarm
    rate from 7.2% (maker alone) to 13.5%. The calibration run already showed it (4.5% -> 7.7%).
    """
    maker = [band_index(prob(r, w, groups)) for r in rows]
    neg = [i for i, r in enumerate(rows) if not r["label"]] or [0]
    maker_fpr = sum(maker[i] >= 2 for i in neg) / len(neg)

    def published(m, c):
        gap = abs(m - c)
        return m if gap == 0 else max(m, c) if gap == 1 else 1

    best = None
    for a in (1, 1.5, 2, 2.5):
        for b in (2, 2.5, 3, 3.5, 4, 4.5, 5):
            for c in (3, 4, 5, 6, 7, 8):
                if not a < b < c:
                    continue
                checker = [tick(r, w, groups, (a, b, c)) for r in rows]
                fpr = sum(published(maker[i], checker[i]) >= 2 for i in neg) / len(neg)
                if fpr > maker_fpr + 0.01:
                    continue
                agree = sum(m == k for m, k in zip(maker, checker)) / len(rows)
                if best is None or agree > best[0]:
                    best = (agree, (a, b, c))
    return best or (0.0, (2.0, 4.5, 7.0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results", nargs="+", help="one or more results.jsonl files from calibration runs")
    ap.add_argument("--out", default="src/webtrust/data/weights.json")
    ap.add_argument("--only", nargs="*", help="refit only checks whose id starts with these prefixes (e.g. U-U U-J)")
    ap.add_argument("--prior", help="an earlier weights.json to start from (keeps what earlier runs learned)")
    a = ap.parse_args()
    rows = pool(a.results)
    if not rows:
        sys.exit("no rows with a 'triggered' log; re-run the benchmark with the current code")
    prior = {k: float(v) for k, v in json.loads(Path(a.prior).read_text())["points"].items()} if a.prior else None
    w, base, groups, support = fit(rows, prior, a.only)
    if prior:   # report and keep changes relative to the published points, as before
        published = {k: float(k.split("@")[1]) for k in w}
        carried = {k: v for k, v in prior.items() if k not in w}
        w = {**carried, **w}
        base = {**{k: float(k.split("@")[1]) for k in carried}, **published}
    before, after = metrics(rows, base, groups), metrics(rows, w, groups)
    print(f"{len(rows)} sites; in-sample accuracy {before['accuracy']:.3f} -> {after['accuracy']:.3f} "
          f"(recall {after['recall']:.3f}, false positives {after['fpr']:.3f}) - judge it on a held-out run, not this number")
    changed = {k: v for k, v in w.items() if v != base[k]}
    for k in sorted(changed, key=lambda k: -abs(changed[k] - base[k])):
        print(f"  {k:16} {base[k]:+.1f} -> {changed[k]:+.1f}   (fired on {support[k]} sites)")
    out = {"fitted_on": a.results, "prior": a.prior, "fake_share": FAKE_SHARE, "sites": len(rows), "rule": "published points unless listed; key is ID@published-points",
           "points": {k: v for k, v in sorted(changed.items())}}
    agree, th = fit_checker(rows, {**{k: float(k.split("@")[1]) for k in base}, **w}, groups)
    out["checker_thresholds"] = list(th)
    print(f"checker thresholds {th}: maker and checker agree on {agree:.1%} of these sites")
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    print(f"wrote {len(changed)} changed weights to {a.out}")


if __name__ == "__main__":
    main()
