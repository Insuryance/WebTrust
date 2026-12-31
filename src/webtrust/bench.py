"""Measure accuracy on a labelled CSV (url,label[,source]); label 1 = fake, 0 = genuine.

Writes results.jsonl (one verdict per site), latest.json (metrics), latest.md and a score
chart, and refreshes the block between <!-- BENCH:START --> and <!-- BENCH:END --> in README.md.
"""
from __future__ import annotations

import csv
import json
import math
import os
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError, as_completed
from datetime import date
from pathlib import Path
from typing import List

from .checks.base import catalog
from .makerchecker import assess, rules_version
from .net import LiveClient

FLAG = {"High risk", "Likely fake"}


SITE_DEADLINE = int(os.environ.get("WEBTRUST_SITE_DEADLINE", "300"))
_watch = ThreadPoolExecutor(64, thread_name_prefix="site")


def _one(row: dict, checker: bool, max_pages: int) -> dict:
    """One site, with a hard deadline: a site that hangs becomes an error row, not a stuck run."""
    fut = _watch.submit(_scan_one, row, checker, max_pages)
    try:
        return fut.result(timeout=SITE_DEADLINE)
    except TimeoutError:
        return {**row, "error": f"timed out after {SITE_DEADLINE} s"}


def _scan_one(row: dict, checker: bool, max_pages: int) -> dict:
    t = time.time()
    try:
        v = assess(row["url"], LiveClient(timeout=10), checker=checker, max_pages=max_pages)
    except Exception as exc:
        return {**row, "error": f"{exc.__class__.__name__}: {exc}"[:200]}
    m = v.maker
    return {
        **row, "reachable": m.facts.reachable, "probability": round(v.probability, 4), "band": v.band, "state": v.state,
        "shown": v.shown, "maker_band": m.score.band, "checker_band": v.checker_band,
        "fired": sorted(r.id for r in v.final.gates + v.final.reds + v.final.greens + v.final.absorbed),
        "gates": [r.id for r in v.final.gates], "unconfirmed": v.unconfirmed_gates, "cloaking": bool(v.cloaking),
        "verticals": sorted(m.verticals), "seconds": round(time.time() - t, 1),
        # every triggered maker check with its points, so weights can be refit offline without re-scanning
        "triggered": {r.id: r.points for r in m.results if r.triggered},
        "rendered": bool((m.cap.rendered or {}).get("use")),
        "age_source": (m.cap.rdap or {}).get("source", "rdap" if m.cap.rdap else None),
        "checker_gates": sorted(r.id for r in (v.checker.results if v.checker else []) if r.is_gate),
        "evidence": {r.id: r.evidence[:160] for r in m.results if r.is_gate},
    }


def _auc(scores: List[float], labels: List[int]) -> float:
    pos = [s for s, l in zip(scores, labels) if l]
    neg = [s for s, l in zip(scores, labels) if not l]
    if not pos or not neg:
        return float("nan")
    return sum((p > n) + 0.5 * (p == n) for p in pos for n in neg) / (len(pos) * len(neg))


def confusion(rows: List[dict], pred_fn) -> dict:
    tp = sum(1 for r in rows if r["label"] == 1 and pred_fn(r))
    fn = sum(1 for r in rows if r["label"] == 1 and not pred_fn(r))
    fp = sum(1 for r in rows if r["label"] == 0 and pred_fn(r))
    tn = sum(1 for r in rows if r["label"] == 0 and not pred_fn(r))
    n = tp + fn + fp + tn
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    return {"tp": tp, "fn": fn, "fp": fp, "tn": tn, "accuracy": (tp + tn) / n if n else 0.0, "precision": prec, "recall": rec,
            "f1": 2 * prec * rec / (prec + rec) if prec + rec else 0.0, "fpr": fp / (fp + tn) if fp + tn else 0.0}


def learned_cv(rows: List[dict], folds: int = 5, seed: int = 7) -> dict:
    """5-fold cross-validated logistic regression on which checks fired: what tuned weights could reach."""
    feats = sorted({f for r in rows for f in r["fired"]})
    if len(feats) < 2:
        return {}
    X = [[1.0 if f in set(r["fired"]) else 0.0 for f in feats] for r in rows]
    y = [r["label"] for r in rows]
    idx = list(range(len(rows)))
    random.Random(seed).shuffle(idx)
    probs = [0.0] * len(rows)
    for k in range(folds):
        test = set(idx[k::folds])
        tr = [i for i in idx if i not in test]
        w, b = [0.0] * len(feats), 0.0
        for _ in range(400):
            gw, gb = [0.0] * len(feats), 0.0
            for i in tr:
                z = b + sum(wj * xj for wj, xj in zip(w, X[i]) if xj)
                e = 1 / (1 + math.exp(-max(-30, min(30, z)))) - y[i]
                gb += e
                for j, xj in enumerate(X[i]):
                    if xj:
                        gw[j] += e
            b -= 0.5 * gb / len(tr)
            w = [wj - 0.5 * (gj / len(tr) + 0.01 * wj) for wj, gj in zip(w, gw)]
        for i in test:
            z = b + sum(wj * xj for wj, xj in zip(w, X[i]) if xj)
            probs[i] = 1 / (1 + math.exp(-max(-30, min(30, z))))
    cm = confusion([dict(r, _p=p) for r, p in zip(rows, probs)], lambda r: r["_p"] >= 0.5)
    cm["auc"] = _auc(probs, y)
    return cm


def summarise(rows: List[dict], out: Path) -> dict:
    ok = [r for r in rows if r.get("reachable") and "error" not in r]
    m = confusion(ok, lambda r: r["band"] in FLAG)
    m["auc"] = _auc([r["probability"] for r in ok], [r["label"] for r in ok])
    maker = confusion(ok, lambda r: r["maker_band"] in FLAG)
    loose = confusion(ok, lambda r: r["band"] != "Low risk")
    n = len(ok) or 1
    auto = [r for r in ok if r["state"] != "under_review"]
    mc = {"agreed": sum(r["state"] == "agreed" for r in ok) / n, "riskier": sum(r["state"] == "riskier_published" for r in ok) / n,
          "under_review": sum(r["state"] == "under_review" for r in ok) / n,
          "auto_accuracy": confusion(auto, lambda r: r["band"] in FLAG)["accuracy"] if auto else 0.0,
          "gates_downgraded": sum(len(r["unconfirmed"]) for r in ok), "cloaking_found": sum(r["cloaking"] for r in ok)}
    by_source = []
    for s in sorted({r.get("source", "") for r in ok}):
        rs = [r for r in ok if r.get("source", "") == s]
        by_source.append({"source": s, "label": rs[0]["label"], "n": len(rs), "flag_rate": sum(r["band"] in FLAG for r in rs) / len(rs)})
    cat = catalog()
    fakes, reals = [r for r in ok if r["label"] == 1], [r for r in ok if r["label"] == 0]
    tops = []
    for cid in sorted({f for r in ok for f in r["fired"]}):
        fr = sum(cid in r["fired"] for r in fakes) / max(1, len(fakes))
        rr = sum(cid in r["fired"] for r in reals) / max(1, len(reals))
        tops.append({"id": cid, "check": cat.get(cid, {}).get("check", cid), "fake_rate": fr, "real_rate": rr, "lift": fr - rr})
    tops.sort(key=lambda t: -abs(t["lift"]))
    errors_fp = [{"url": r["url"], "band": r["band"], "gates": r["gates"], "fired": r["fired"][:8]} for r in ok if r["label"] == 0 and r["band"] in FLAG]
    errors_fn = [{"url": r["url"], "band": r["band"], "source": r.get("source")} for r in ok if r["label"] == 1 and r["band"] not in FLAG]
    hist = {"fake": [0] * 10, "real": [0] * 10}
    for r in ok:
        hist["fake" if r["label"] else "real"][min(9, int(r["probability"] * 10))] += 1
    result = {
        "date": date.today().isoformat(), "rules_version": rules_version(), "split": os.environ.get("WEBTRUST_SPLIT", ""), "n_total": len(rows), "n_scanned": len(ok),
        "n_unreachable": len(rows) - len(ok), "n_fake": len(fakes), "n_real": len(reals),
        "metrics": m, "maker_only": maker, "flag_at_unverified": loose, "learned_cv": learned_cv(ok), "maker_checker": mc,
        "by_source": by_source, "top_checks": tops[:25], "false_positives": errors_fp[:25], "false_negatives": errors_fn[:25],
        "histogram": hist, "median_seconds": sorted(r["seconds"] for r in ok)[len(ok) // 2] if ok else None,
    }
    (out / "latest.json").write_text(json.dumps(result, indent=1))
    (out / "latest.md").write_text(markdown(result))
    (out / "scores.svg").write_text(svg(result))
    return result


def pct(x: float) -> str:
    return "n/a" if x != x else f"{x * 100:.1f}%"


def markdown(r: dict) -> str:
    m, mo, lc, mc = r["metrics"], r["maker_only"], r.get("learned_cv") or {}, r["maker_checker"]
    lines = [
        f"Live run on **{r['date']}** (rules `{r['rules_version']}`): **{r['n_scanned']} websites** that were online at scan time, "
        f"{r['n_fake']} confirmed fakes and {r['n_real']} genuine sites ({r['n_unreachable']} more went offline before they could be scanned). "
        "A site counts as flagged when its published band is High risk or Likely fake.",
        "",
    ]
    if r.get("split") == "holdout":
        lines += ["These sites come from the **holdout** half of every source. The calibrated points in "
                  "[`data/weights.json`](src/webtrust/data/weights.json) were fitted on the other half, so no site here was used to tune the rules.", ""]
    lines += [
        "| | Accuracy | Precision | Recall (fakes caught) | False-positive rate | ROC AUC |",
        "|---|---:|---:|---:|---:|---:|",
        f"| **Maker-checker (shipped rules)** | **{pct(m['accuracy'])}** | {pct(m['precision'])} | {pct(m['recall'])} | {pct(m['fpr'])} | {m['auc']:.3f} |",
        f"| Maker pass only | {pct(mo['accuracy'])} | {pct(mo['precision'])} | {pct(mo['recall'])} | {pct(mo['fpr'])} | |",
    ]
    if lc:
        lines.append(f"| Weights learned on this run (5-fold CV) | {pct(lc['accuracy'])} | {pct(lc['precision'])} | {pct(lc['recall'])} | {pct(lc['fpr'])} | {lc['auc']:.3f} |")
    lines += [
        "",
        f"Confusion matrix (shipped rules): {m['tp']} fakes flagged, {m['fn']} fakes missed, {m['fp']} genuine sites wrongly flagged, {m['tn']} genuine sites passed.",
        "",
        f"\"Low risk\" is the only verdict that tells someone to go ahead: {r['flag_at_unverified']['fn']} of {r['n_fake']} fakes "
        f"({pct(1 - r['flag_at_unverified']['recall'])}) received it. The other missed fakes were shown as Unverified.",
        "",
        f"Maker-checker: {pct(mc['agreed'])} agreed, {pct(mc['riskier'])} one band apart, {pct(mc['under_review'])} sent to human review; "
        f"accuracy on the automatically decided sites was {pct(mc['auto_accuracy'])}. {mc['gates_downgraded']} gates failed to reproduce and were downgraded; "
        f"{mc['cloaking_found']} sites showed different content to different visitors.",
        "",
        "| Source | Label | Sites | Flagged |", "|---|---|---:|---:|",
    ]
    lines += [f"| {s['source']} | {'fake' if s['label'] else 'genuine'} | {s['n']} | {pct(s['flag_rate'])} |" for s in r["by_source"]]
    lines += ["", "![Score distribution](benchmarks/results/scores.svg)"]
    return "\n".join(lines)


def svg(r: dict) -> str:
    W, H, pad = 720, 260, 40
    hf, hr = r["histogram"]["fake"], r["histogram"]["real"]
    mx = max(hf + hr + [1])
    bw = (W - 2 * pad) / 10
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Helvetica,Arial,sans-serif" font-size="12">',
           f'<rect width="{W}" height="{H}" fill="#fbfaf5"/>',
           f'<text x="{pad}" y="22" font-size="14" font-weight="700" fill="#1d2433">Fraud probability given to each site</text>',
           f'<rect x="{W - 250}" y="12" width="12" height="12" fill="#be2a2e"/><text x="{W - 233}" y="22" fill="#1d2433">confirmed fakes</text>',
           f'<rect x="{W - 130}" y="12" width="12" height="12" fill="#34509b"/><text x="{W - 113}" y="22" fill="#1d2433">genuine</text>']
    base = H - pad
    for i in range(10):
        x = pad + i * bw
        for j, (v, col) in enumerate(((hr[i], "#34509b"), (hf[i], "#be2a2e"))):
            h = (base - 40) * v / mx
            out.append(f'<rect x="{x + 4 + j * (bw - 8) / 2:.1f}" y="{base - h:.1f}" width="{(bw - 8) / 2:.1f}" height="{h:.1f}" fill="{col}"/>')
            if v:
                out.append(f'<text x="{x + 4 + j * (bw - 8) / 2 + (bw - 8) / 4:.1f}" y="{base - h - 4:.1f}" text-anchor="middle" fill="#1d2433">{v}</text>')
        out.append(f'<text x="{x + bw / 2:.1f}" y="{base + 16}" text-anchor="middle" fill="#4a5266">{i * 10}-{i * 10 + 10}%</text>')
    out.append(f'<line x1="{pad}" x2="{W - pad}" y1="{base}" y2="{base}" stroke="#1d2433"/>')
    out.append("</svg>")
    return "\n".join(out)


def update_readme(md: str, readme: Path = Path("README.md")) -> None:
    if not readme.exists():
        return
    s = readme.read_text()
    a, b = "<!-- BENCH:START -->", "<!-- BENCH:END -->"
    if a in s and b in s:
        s = s[: s.index(a) + len(a)] + "\n" + md + "\n" + s[s.index(b):]
        readme.write_text(s)


def run(csv_path: str, out_dir: str, workers: int = 16, limit: int = None, checker: bool = True, max_pages: int = 3,
        readme: bool = True, shard: str = None) -> int:
    """Scan every labelled site. With shard="i/n", scan only every n-th site starting at i and write
    results-<i>.jsonl without a summary; `merge` combines the shards. Several small runners finish
    faster and survive what one big runner didn't (the 2026-12-28 run was shut down after 66 min)."""
    rows = []
    with open(csv_path, newline="") as f:
        for r in csv.DictReader(f):
            rows.append({"url": r["url"], "label": int(r["label"]), "source": r.get("source", "")})
    if limit:
        rows = rows[:limit]
    name = "results.jsonl"
    if shard:
        i, n = (int(x) for x in shard.split("/"))
        rows = rows[i::n]
        name = f"results-{i}.jsonl"
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    # Fetch the watched brands' icons once, before any site, so no scan waits on them.
    from . import visual
    n = len(visual.references(LiveClient(timeout=10)))
    print(f"brand icons ready for {n} brands", file=sys.stderr)
    done = []
    with ThreadPoolExecutor(workers) as ex, open(out / name, "w") as fh:
        futs = [ex.submit(_one, r, checker, max_pages) for r in rows]
        for k, fu in enumerate(as_completed(futs), 1):
            res = fu.result()
            done.append(res)
            fh.write(json.dumps(res) + "\n")
            fh.flush()                      # a runner that dies still leaves what it scanned
            if k % 25 == 0:
                print(f"{k}/{len(rows)} scanned", file=sys.stderr)
    timed_out = sum(1 for r in done if str(r.get("error", "")).startswith("timed out"))
    if timed_out:
        print(f"{timed_out} site(s) hit the {SITE_DEADLINE} s deadline", file=sys.stderr)
    if shard:
        print(f"shard {shard}: {len(done)} sites -> {out / name}")
        code = 0
    else:
        code = report(done, out, readme)
    if timed_out:      # threads of sites that hung are still running; don't wait for them
        sys.stdout.flush()
        os._exit(code)
    return code


def merge(out_dir: str, readme: bool = True) -> int:
    """Combine results-*.jsonl shards in out_dir into results.jsonl and the summary."""
    out = Path(out_dir)
    done = []
    for f in sorted(out.glob("results-*.jsonl")):
        done += [json.loads(line) for line in f.read_text().splitlines() if line.strip()]
        f.unlink()
    (out / "results.jsonl").write_text("".join(json.dumps(r) + "\n" for r in done))
    return report(done, out, readme)


def report(done: List[dict], out: Path, readme: bool) -> int:
    result = summarise(done, out)
    if readme:
        update_readme(markdown(result))
    m = result["metrics"]
    print(f"accuracy {pct(m['accuracy'])}  precision {pct(m['precision'])}  recall {pct(m['recall'])}  fpr {pct(m['fpr'])}  on {result['n_scanned']} sites")
    return 0
