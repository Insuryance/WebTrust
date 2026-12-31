"""Combine check results into a probability, a band and a confidence.

Rules (the same ones the published framework uses):
  * Within a group (a layer or an industry pack) only the worst red counts, so overlapping
    signals can't stack. Greens likewise count once per group.
  * Total green credit is capped at -8: real credentials can be borrowed.
  * Any gate sets a floor of 95%, two gates 98%.
  * p = 1 / (1 + e^(-0.4 * (score - 7)))
  * "Low risk" needs enough coverage, including the identity and money checks; otherwise the
    verdict is "Not enough evidence".
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Dict, List, Optional

from .checks.base import Result

BANDS = [(0.15, "Low risk"), (0.45, "Unverified"), (0.90, "High risk"), (1.01, "Likely fake")]
BAND_INDEX = {name: i for i, (_, name) in enumerate(BANDS)}
GREEN_CAP = -8.0
SLOPE, MIDPOINT = 0.4, 7.0


@dataclass
class Score:
    score: float
    probability: float
    band: str
    confidence: float
    gates: List[Result]
    reds: List[Result]          # the result that counted in each group
    greens: List[Result]
    absorbed: List[Result]      # triggered reds that didn't count because a worse one in the group did
    extra: List[dict] = field(default_factory=list)   # customer-side / combination contributions
    insufficient: bool = False

    @property
    def verdict(self) -> str:
        return "Not enough evidence" if self.insufficient else self.band


@lru_cache(maxsize=1)
def calibrated_points() -> Dict[str, float]:
    """Points refit on a benchmark run (benchmarks/calibrate.py), keyed "ID@published-points"."""
    from .domains import data_file
    try:
        return {k: float(v) for k, v in json.loads(data_file("weights.json").read_text())["points"].items()}
    except (FileNotFoundError, KeyError, ValueError):
        return {}


def points_of(r: Result, weights: Optional[Dict[str, float]] = None) -> float:
    """The points a triggered check carries: an explicit override, else the calibrated table, else the catalog."""
    if not r.triggered or r.is_gate or not r.value:
        return r.value
    table = calibrated_points() if weights is None else weights
    for k in (f"{r.id}@{r.points}", r.id):
        if k in table:
            return table[k]
    return r.value


def band_for(p: float) -> str:
    return next(name for bound, name in BANDS if p < bound)


def score(results: List[Result], extra: Optional[List[dict]] = None, weights: Optional[Dict[str, float]] = None,
          slope: float = SLOPE, midpoint: float = MIDPOINT) -> Score:
    extra = extra or []
    gates = [r for r in results if r.is_gate]
    by_group_red: Dict[str, List[Result]] = {}
    by_group_green: Dict[str, List[Result]] = {}

    def val(r: Result) -> float:
        return points_of(r, weights)

    for r in results:
        if not r.triggered or r.is_gate:
            continue
        v = val(r)
        if v > 0:
            by_group_red.setdefault(r.group, []).append(r)
        elif v < 0:
            by_group_green.setdefault(r.group, []).append(r)
    reds, absorbed, greens = [], [], []
    for rs in by_group_red.values():
        rs.sort(key=lambda r: -val(r))
        reds.append(rs[0])
        absorbed.extend(rs[1:])
    for rs in by_group_green.values():
        rs.sort(key=val)
        greens.append(rs[0])
    red_sum = sum(val(r) for r in reds) + sum(e["points"] for e in extra if e["points"] > 0)
    green_sum = sum(val(r) for r in greens) + sum(e["points"] for e in extra if e["points"] < 0)
    total = red_sum + max(green_sum, GREEN_CAP)
    extra_gates = [e for e in extra if e.get("gate")]
    n_gates = len(gates) + len(extra_gates)
    p = 1.0 / (1.0 + math.exp(-slope * (total - midpoint)))
    if n_gates >= 2:
        p = max(p, 0.98)
    elif n_gates == 1:
        p = max(p, 0.95)
    applicable = [r for r in results if r.signal != "info"]
    checked = [r for r in applicable if r.triggered is not None]
    confidence = len(checked) / len(applicable) if applicable else 0.0
    b = band_for(p)
    key = {r.id: r for r in results}
    identity_known = any(key.get(i) and key[i].triggered is not None for i in ("U-L01", "U-D01"))
    insufficient = (n_gates == 0 and b == "Low risk" and (confidence < 0.6 or not identity_known)) or not results
    return Score(round(total, 2), p, b, confidence, gates, sorted(reds, key=lambda r: -val(r)), sorted(greens, key=val),
                 absorbed, extra, insufficient)


def tick_band(results: List[Result]) -> str:
    """A deliberately different method used by the checker: count independent red groups.

    This is the "how many ticks" view from the framework (no red groups = low; many = high; any
    gate = likely fake). It never adds points up, so it can't share score()'s blind spots, but it
    reads each check's calibrated strength to decide what counts as a red, a weak red or a green.
    Thresholds were chosen on the calibration half (highest maker-checker agreement, 2026-12-07);
    the first holdout run showed that counting the uncalibrated catalog points made the two
    methods disagree on half of all sites and pushed false alarms from 9% to 14%.
    """
    if any(r.is_gate for r in results):
        return "Likely fake"
    red, weak, green = set(), set(), set()
    for r in results:
        if not r.triggered or r.is_gate:
            continue
        v = points_of(r)
        if v >= 2:
            red.add(r.group)
        elif v > 0:
            weak.add(r.group)
        elif v <= -2:
            green.add(r.group)
    weak -= red
    n = len(red) + len(weak) / 2 - min(len(green), 3) * 0.75
    low, high, fake = checker_thresholds()
    if n >= fake:
        return "Likely fake"
    if n >= high:
        return "High risk"
    if n >= low:
        return "Unverified"
    return "Low risk"


@lru_cache(maxsize=1)
def checker_thresholds():
    """Red-group counts for Unverified / High risk / Likely fake in the checker's count.

    Fitted with the points by benchmarks/calibrate.py (highest maker-checker agreement), because a
    refit that turns absence flags down also lowers the checker's counts: on 2026-12-31 the old
    fixed thresholds with new points left maker and checker agreeing on only 53% of sites.
    """
    from .domains import data_file
    try:
        t = json.loads(data_file("weights.json").read_text())["checker_thresholds"]
        return float(t[0]), float(t[1]), float(t[2])
    except (FileNotFoundError, KeyError, ValueError, IndexError):
        return 2.0, 4.5, 7.0
