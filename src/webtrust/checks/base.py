"""Check registry. Every check is a small function bound to an ID in data/catalog.json.

A check returns:
  None                      -> not applicable to this site (doesn't count against coverage)
  unknown("why")            -> applicable but couldn't be evaluated (counts against coverage)
  clear()                   -> evaluated, not triggered
  hit(points, "evidence")   -> triggered; points > 0 red, < 0 green, GATE for proof of fabrication
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from typing import Callable, Dict, List, Optional, Set, Union

from ..capture import Capture
from ..domains import Host, data_file
from ..extract import Facts

GATE = "gate"
COMMERCE = re.compile(r"\b(?:checkout|add to (?:cart|bag|basket)|shopping (?:cart|bag)|pay now|buy now|order now|place (?:an |your )?order|"
                      r"deposit|withdraw(?:al)?|subscribe now|subscription plans?|pricing|investment plans?|invest now|apply now|"
                      r"donate|book now|book a (?:demo|call|consultation)|get a (?:free )?quote|free trial|contact sales|"
                      r"hire us|our services|request a quote|claim (?:your|now)|airdrop|shipping)\b", re.I)
PRICE = re.compile(r"(?:[$£€₹]\s?\d[\d,]*(?:\.\d\d)?|\b\d[\d,]*(?:\.\d\d)?\s?(?:usd|dollars)\b)", re.I)
# Checks that ask "who is the business behind this?"; they are skipped for sites that sell nothing.
BUSINESS_IDENTITY = {"U-L01", "U-A01", "U-A10", "U-P01", "U-D20", "U-C16"}
WALLET_JS = re.compile(r"eth_requestAccounts|wallet_requestPermissions|web3modal|walletconnect", re.I)
Points = Union[float, str]


@dataclass
class Result:
    id: str
    triggered: Optional[bool]
    points: Points = 0
    evidence: str = ""
    cites: List[str] = field(default_factory=list)
    # filled from the catalog
    group: str = ""
    check: str = ""
    method: str = ""
    signal: str = ""

    @property
    def is_gate(self) -> bool:
        return bool(self.triggered) and self.points == GATE

    @property
    def value(self) -> float:
        if not self.triggered or self.points == GATE:
            return 0.0
        return float(self.points)

    def to_dict(self) -> dict:
        return {"id": self.id, "group": self.group, "check": self.check, "method": self.method, "signal": self.signal,
                "triggered": self.triggered, "points": self.points, "evidence": self.evidence, "cites": self.cites}


def hit(points: Points, evidence: str = "", cites: Optional[List[str]] = None) -> Result:
    return Result("", True, points, evidence[:300], cites or [])


def clear(evidence: str = "") -> Result:
    return Result("", False, 0, evidence[:300])


def unknown(why: str = "") -> Result:
    return Result("", None, 0, why[:300])


@dataclass
class Ctx:
    cap: Capture
    f: Facts
    now: date
    host: Host                     # host of the final URL
    verticals: Set[str]
    allowlist: Set[str] = field(default_factory=set)
    history: object = None         # optional fingerprint store (see store.py)

    @property
    def text(self) -> str:
        return self.f.text

    @property
    def low(self) -> str:
        if not hasattr(self, "_low"):
            self._low = self.f.text.lower()
        return self._low

    def age_days(self) -> Optional[int]:
        c = (self.cap.rdap or {}).get("created")
        if not c:
            return None
        try:
            return (self.now - date.fromisoformat(c[:10])).days
        except ValueError:
            return None

    def young(self) -> bool:
        """Registered under a year ago (False when the date is unknown)."""
        a = self.age_days()
        return a is not None and a < 365

    def takes_secrets(self) -> bool:
        """The page collects a password, card, SSN, seed phrase or one-time code, or asks for a crypto wallet."""
        from .impersonation import crp
        return bool(crp(self)) or bool(WALLET_JS.search(self.f.all_js))

    def acts_commercially(self) -> bool:
        """Sells, takes money, collects secrets, claims to be a company, or falls in an industry pack.

        Business-identity checks (legal name, address, named people, a way to call) only make sense
        for sites like that. Personal pages and open-source project sites have none of them and
        were 11-22% of false alarms in December's runs.
        """
        if self.takes_secrets() or self.verticals or self.f.processors or self.f.legal_names:
            return True
        return bool(COMMERCE.search(self.f.text[:200_000])) or bool(PRICE.search(self.f.text[:200_000]))

    def looks_personal(self) -> bool:
        """A page with real content that sells nothing: a blog, a portfolio, a project's docs.

        A near-empty page (drainer landing pages often are) or a brand-new registered domain doesn't
        qualify: on 2026-12-31, 280 of 389 fakes were blank pages on fresh random domains, and the
        identity checks are what told them apart.
        """
        if not self.f.reachable or self.acts_commercially():
            return False
        if len(self.f.home_text.split()) < 60:
            return False
        a = self.age_days()
        return self.host.shared_platform or a is None or a >= 180

    def page_cite(self) -> List[str]:
        return [f"page:{u}" for u in list(self.cap.pages)[:1]]


@dataclass
class CheckDef:
    id: str
    fn: Callable[[Ctx], Optional[Result]]
    needs: str  # html | protocol | lookup | browser


REGISTRY: Dict[str, CheckDef] = {}


@lru_cache(maxsize=None)
def catalog() -> Dict[str, dict]:
    rows = json.loads(data_file("catalog.json").read_text(encoding="utf-8"))
    return {r["id"]: r for r in rows}


def check(cid: str, needs: str = "html"):
    if cid not in catalog():
        raise KeyError(f"{cid} is not in catalog.json")

    def deco(fn):
        REGISTRY[cid] = CheckDef(cid, fn, needs)
        return fn
    return deco


NEG = re.compile(r"\b(?:no|not|never|cannot|can't|cant|don't|dont|do not|does not|doesn't|won't|without|nor|beware|avoid|warn|scam|fraud|fake|report)\b", re.I)


def claims(text: str, patterns: List[re.Pattern], limit: int = 3) -> List[str]:
    """Phrase hits, skipping negated ones ("we never guarantee") and questions."""
    out: List[str] = []
    for pat in patterns:
        for m in pat.finditer(text):
            before = re.split(r"[.!?\n]", text[max(0, m.start() - 90):m.start()])[-1]
            if NEG.search(before[-90:]):
                continue
            after = text[m.end():m.end() + 140]
            end = re.search(r"[.!?\n]", after)
            if end and end.group() == "?":
                continue
            snip = re.sub(r"\s+", " ", (before[-40:] + m.group(0) + (after[:end.start()] if end else after[:50])).strip())[:150]
            if snip not in out:
                out.append(snip)
            if len(out) >= limit:
                return out
    return out


def rx(*patterns: str) -> List[re.Pattern]:
    return [re.compile(p, re.I) for p in patterns]


def quote(hits: List[str]) -> str:
    return " | ".join(f'"{h}"' for h in hits[:3])


PLATFORM_TLS = {"U-T03", "U-T04", "U-T05", "U-T11"}


def describes_platform(cid: str) -> bool:
    """Checks that, on a free-platform subdomain (x.github.io), would describe the platform, not the page:
    its registration, its DNS and its certificate."""
    return catalog()[cid]["method"] in ("RDAP", "DNS") or cid in PLATFORM_TLS


def run_checks(ctx: Ctx, needs: Set[str]) -> List[Result]:
    out = []
    for cid, d in REGISTRY.items():
        if d.needs not in needs:
            continue
        if ctx.host.shared_platform and describes_platform(cid):
            continue
        try:
            if cid in BUSINESS_IDENTITY and ctx.looks_personal():
                r = clear("doesn't sell, take payment or collect personal data, so a business identity isn't expected")
            else:
                r = d.fn(ctx)
        except Exception as exc:  # one broken check never breaks a scan
            r = unknown(f"check error: {exc.__class__.__name__}")
        if r is None:
            continue
        meta = catalog()[cid]
        r.id, r.group, r.check, r.method, r.signal = cid, meta["group"], meta["check"], meta["method"], meta["signal"]
        if r.triggered and not r.cites:
            r.cites = ctx.page_cite() if d.needs != "protocol" else []
        out.append(r)
    return out
