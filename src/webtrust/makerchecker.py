"""Maker-checker: every verdict is made twice, independently, before it is shown.

maker    scan from a desktop profile, scored by the weighted rules (scoring.score)
checker  a second, separate capture (phone profile, social-media referrer, later in time) that
         * re-runs every check on its own evidence, so gates must reproduce,
         * reaches its own band with a different method (scoring.tick_band) without seeing the maker's,
         * and compares the two captures for cloaking (U-T07), confirmed by a third crawler capture.

Agreement table
  same band             -> publish automatically ("agreed")
  one band apart        -> publish the riskier band ("riskier_published")
  two or more apart     -> hold for a person ("under_review"); never shown as Low risk
  gate not reproduced   -> downgraded to a +3 contradiction and re-scored
"""
from __future__ import annotations

import copy
import hashlib
from pathlib import Path
import json
import time
from dataclasses import dataclass, field
from datetime import date
from typing import List, Optional

from . import __version__
from .capture import capture
from .checks.base import GATE, Result, catalog, hit
from .customer import contributions
from .domains import data_file
from .extract import similarity
from .scanner import ScanResult, scan
from .scoring import BAND_INDEX, BANDS, Score, points_of, score, tick_band


def rules_version() -> str:
    h = hashlib.sha256()
    h.update(__version__.encode())
    h.update(data_file("catalog.json").read_bytes())
    # Everything that can change a verdict: the catalog, the calibrated points, the brand and US
    # tables, the kit rules' source commit, and the check code itself.
    for name in ("weights.json", "brands.json", "us_tables.json", "iok/SOURCE_COMMIT"):
        try:
            h.update(data_file(name).read_bytes())
        except FileNotFoundError:
            pass
    pkg = Path(__file__).parent
    for f in sorted(list(pkg.glob("checks/*.py")) + [pkg / n for n in ("scoring.py", "makerchecker.py", "capture.py", "extract.py", "render.py")]):
        if f.exists():
            h.update(f.read_bytes())
    return f"{__version__}+{h.hexdigest()[:8]}"


@dataclass
class Verdict:
    url: str
    probability: float
    band: str
    state: str                  # agreed | riskier_published | under_review | maker_only
    shown: str                  # what a user sees
    maker: ScanResult
    checker: Optional[ScanResult]
    final: Score
    checker_band: Optional[str] = None
    unconfirmed_gates: List[str] = field(default_factory=list)
    mismatches: List[str] = field(default_factory=list)
    cloaking: Optional[str] = None
    rules_version: str = ""
    notes: List[str] = field(default_factory=list)

    def to_dict(self, evidence: bool = True) -> dict:
        def res(r: Result):
            d = r.to_dict()
            counted = points_of(r)
            if not r.is_gate and r.triggered and counted != r.value:
                d["published_points"], d["points"] = r.points, counted   # the calibrated value is what was counted
            return d
        m, c = self.maker, self.checker
        d = {
            "url": self.url, "site": m.site, "probability": round(self.probability, 4), "risk_score": min(99, max(1, round(self.probability * 100))),
            "band": self.band, "verdict": self.shown, "state": self.state, "confidence": round(self.final.confidence, 3),
            "score": self.final.score, "rules_version": self.rules_version, "verticals": sorted(m.verticals),
            "gates": [res(r) for r in self.final.gates] + [e for e in self.final.extra if e.get("gate")],
            "red_flags": [res(r) for r in self.final.reds], "green_flags": [res(r) for r in self.final.greens],
            "also_seen": [res(r) for r in self.final.absorbed],
            "customer": [e for e in self.final.extra if e["source"] != "combination"],
            "combinations": [e for e in self.final.extra if e["source"] == "combination"],
            "unknown": [r.id for r in m.results if r.triggered is None],
            "maker": {"profile": m.profile, "band": m.score.band, "probability": round(m.score.probability, 4)},
            "checker": None if c is None else {"profile": c.profile, "band": self.checker_band, "method": "independent red-group count on its own capture"},
            "unconfirmed_gates": self.unconfirmed_gates, "mismatches": self.mismatches, "cloaking": self.cloaking, "notes": self.notes,
            "checks_run": len(m.results), "checks_in_catalog": len(catalog()),
        }
        if evidence:
            d["evidence"] = {"maker": m.cap.summary(), "checker": c.cap.summary() if c else None}
        return d


SHOW_UNDER_REVIEW = "Unverified: under review"


def _downgrade(results: List[Result], gate_ids: List[str]) -> List[Result]:
    out = []
    for r in results:
        if r.id in gate_ids and r.is_gate:
            r = copy.copy(r)
            r.points = 3
            r.evidence = f"not reproduced by the checker; counted as a contradiction. {r.evidence}"
        out.append(r)
    return out


def _cloak_result(evidence: str, gate: bool) -> Result:
    meta = catalog()["U-T07"]
    r = hit(GATE if gate else 3, evidence, ["page:maker", "page:checker"])
    r.id, r.group, r.check, r.method, r.signal = "U-T07", meta["group"], meta["check"], meta["method"], meta["signal"]
    return r


def assess(url: str, client=None, now: Optional[date] = None, answers: Optional[dict] = None, checker: bool = True,
           delay: float = 0.0, lookups: bool = False, allowlist=None, history=None, weights=None, max_pages: int = 4) -> Verdict:
    now = now or date.today()
    maker = scan(url, client, now, "desktop", lookups, None, allowlist, history, weights, max_pages)
    rv = rules_version()
    if not checker:
        final = score(maker.results, contributions(answers or {}, maker.results) if answers else [], weights)
        return Verdict(maker.url, final.probability, final.band, "maker_only", final.verdict, maker, None, final, rules_version=rv)

    if delay:
        time.sleep(delay)
    chk = scan(url, client, now, "mobile", lookups, None, allowlist, None, weights, max_pages)

    notes, mismatches = [], []
    maker_res = {r.id: r for r in maker.results}
    chk_res = {r.id: r for r in chk.results}

    # 1. Gates must reproduce on the checker's own capture.
    unconfirmed = [r.id for r in maker.results if r.is_gate and not (chk_res.get(r.id) and chk_res[r.id].is_gate)]
    # 2. Exact checks (DNS, RDAP, TLS) must agree.
    for cid, r in maker_res.items():
        c = chk_res.get(cid)
        if c is not None and catalog().get(cid, {}).get("method") in ("DNS", "RDAP", "TLS") and r.triggered is not None and c.triggered is not None and r.triggered != c.triggered:
            mismatches.append(cid)
    # 3. Cloaking: do the two visitors see the same site?
    cloak, cloak_gate = None, False
    if maker.facts.reachable and chk.facts.reachable:
        sim = similarity(maker.facts.home_text, chk.facts.home_text)
        site_diff = maker.site != chk.site
        if site_diff or (sim < 0.2 and min(len(maker.facts.home_text.split()), len(chk.facts.home_text.split())) >= 40):
            third = capture(url, client, profile="crawler", max_pages=1, protocols=False, probes=False)
            from .extract import extract
            tf = extract(third)
            from urllib.parse import urlparse
            from .domains import parse_host
            third_site = parse_host(urlparse(third.final_url or url).hostname or "").site
            third_sim = similarity(maker.facts.home_text, tf.home_text) if tf.reachable else 0.0
            if site_diff:
                cloak = f"desktop visitors land on {maker.site}, phone visitors on {chk.site}, search crawlers on {third_site}"
                cloak_gate = third_site != maker.site or third_site != chk.site
            else:
                third_sim_chk = similarity(chk.facts.home_text, tf.home_text) if tf.reachable else 0.0
                cloak = f"desktop and phone visitors see different pages ({sim:.0%} text overlap; crawler overlap {max(third_sim, third_sim_chk):.0%})"
                # Phone and desktop layouts legitimately differ. It is cloaking proper when the search
                # crawler is shown something that neither person saw.
                # And it is the phishing kind when what people see is risky: anti-bot pages that just
                # block crawlers (big portals do this) stay a +3.
                risky = any(r.is_gate or (r.id == "U-I02" and r.triggered) for r in maker.results + chk.results)
                cloak_gate = tf.reachable and third_sim < 0.2 and third_sim_chk < 0.2 and risky
    elif maker.facts.reachable != chk.facts.reachable:
        notes.append("the site answered one capture but not the other")

    maker_results = _downgrade(maker.results, unconfirmed)
    chk_results = list(chk.results)
    if cloak:
        maker_results.append(_cloak_result(cloak, cloak_gate))
        chk_results.append(_cloak_result(cloak, cloak_gate))
    extra = contributions(answers or {}, maker_results) if answers else []
    final = score(maker_results, extra, weights)

    # 4. The checker's own, blind verdict by a different method.
    cb = tick_band(chk_results) if chk.facts.reachable or maker.facts.reachable else "Unverified"
    if extra and any(e.get("gate") for e in extra):
        cb = "Likely fake"
    gap = abs(BAND_INDEX[final.band] - BAND_INDEX[cb])
    if gap == 0:
        state, band, prob = "agreed", final.band, final.probability
    elif gap == 1:
        state = "riskier_published"
        band = final.band if BAND_INDEX[final.band] > BAND_INDEX[cb] else cb
        lo, hi = {n: (BANDS[i - 1][0] if i else 0.0, b) for i, (b, n) in enumerate(BANDS)}[band]
        prob = min(max(final.probability, lo + 0.01), hi - 0.001)
    else:
        state, band, prob = "under_review", final.band, final.probability
    if unconfirmed:
        notes.append(f"{len(unconfirmed)} gate(s) did not reproduce and were downgraded: {', '.join(unconfirmed)}")
    if state == "under_review":
        shown = SHOW_UNDER_REVIEW
    elif final.insufficient and band == "Low risk":
        shown = "Not enough evidence"
    else:
        shown = band
    return Verdict(maker.url, prob, band, state, shown, maker, chk, final, cb, unconfirmed, mismatches, cloak, rv, notes)
