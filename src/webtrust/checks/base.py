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
