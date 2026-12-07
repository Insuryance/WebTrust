"""One scan: capture -> facts -> checks -> score. The maker and the checker each run this."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Dict, List, Optional, Set
from urllib.parse import urlparse

from . import checks  # noqa: F401  (registers every check)
from .capture import Capture, capture, normalize_url
from .checks.base import Ctx, Result, hit, run_checks, catalog
from .checks.industry import detect_verticals
from .customer import contributions
from .domains import parse_host
from .extract import Facts, extract
from .scoring import Score, score


@dataclass
class ScanResult:
    url: str
    profile: str
    cap: Capture
    facts: Facts
    verticals: Set[str]
    results: List[Result]
    score: Score
    extra: List[dict] = field(default_factory=list)

    @property
    def site(self) -> str:
        return parse_host(urlparse(self.cap.final_url or self.url).hostname or "").site


def unreachable_result(cap: Capture) -> Result:
    meta = catalog()["U-C19"]
    r = hit(0, "; ".join(cap.errors[:2]) or "site did not load")
    r.id, r.group, r.check, r.method, r.signal = "unreachable", "Site", "Website could not be loaded", "HTML", "missing"
    return r


def scan(url: str, client=None, now: Optional[date] = None, profile: str = "desktop", lookups: bool = False,
         answers: Optional[dict] = None, allowlist: Optional[Set[str]] = None, history=None,
         weights: Optional[Dict[str, float]] = None, max_pages: int = 4, cap: Optional[Capture] = None) -> ScanResult:
    url = normalize_url(url)
    now = now or date.today()
    cap = cap or capture(url, client, profile=profile, max_pages=max_pages, lookups=lookups)
    facts = extract(cap)
    final_host = parse_host(urlparse(cap.final_url or url).hostname or "")
    verticals = detect_verticals(facts.text + " " + facts.title) if facts.reachable else set()
    ctx = Ctx(cap=cap, f=facts, now=now, host=final_host, verticals=verticals, allowlist=allowlist or set(), history=history)
    needs = {"protocol"} | ({"html"} if facts.reachable else set()) | ({"lookup"} if lookups else set())
    results = run_checks(ctx, needs)
    if not facts.reachable:
        results.append(unreachable_result(cap))
    extra = contributions(answers or {}, results) if answers else []
    sc = score(results, extra, weights)
    if history is not None and facts.reachable:
        from .capture import sha
        keys = [f"track:{t}" for t in facts.tracking_ids] + [f"phone:{p}" for p in facts.phones] + \
               [f"crypto:{a}" for a in facts.crypto_addresses] + [f"res:{sha(s)}" for s in cap.scripts.values() if len(s) > 2000]
        history.record(final_host.site, keys, flagged=sc.band in ("High risk", "Likely fake") and bool(sc.gates))
    return ScanResult(url, profile, cap, facts, verticals, results, sc, extra)
