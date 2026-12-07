"""Domain parsing, the brand watchlist, and look-alike detection.

Uses two open-source libraries:
  * tldextract (BSD-3) with its bundled Public Suffix List snapshot (no network fetch),
  * dnstwist (Apache-2.0) to generate typo, homoglyph, bitsquat and other permutations
    of every watchlist domain, the same engine dnstwist users run to hunt phishing domains.
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from typing import Dict, List, Optional

import tldextract

_EXTRACT = tldextract.TLDExtract(suffix_list_urls=(), include_psl_private_domains=True)
_EXTRACT_ICANN = tldextract.TLDExtract(suffix_list_urls=(), include_psl_private_domains=False)


def data_file(name: str):
    return resources.files("webtrust.data").joinpath(name)


@lru_cache(maxsize=None)
def tables() -> dict:
    return json.loads(data_file("us_tables.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def brands() -> List[dict]:
    return json.loads(data_file("brands.json").read_text(encoding="utf-8"))["brands"]


@dataclass(frozen=True)
class Host:
    host: str          # full hostname, lower case, no trailing dot
    registrable: str   # ICANN registrable domain (what RDAP and DNS answer for)
    site: str          # registrable domain counting private suffixes (user.github.io)
    suffix: str        # ICANN public suffix (com, co.uk)
    label: str         # the registrable label without suffix
    shared_platform: Optional[str]  # e.g. "github.io" when the site lives on a shared host


def parse_host(host: str) -> Host:
    host = (host or "").lower().strip(".")
    icann = _EXTRACT_ICANN(host)
    priv = _EXTRACT(host)
    registrable = ".".join(p for p in (icann.domain, icann.suffix) if p) or host
    site = ".".join(p for p in (priv.domain, priv.suffix) if p) or host
    shared = None
    if priv.is_private and priv.suffix != icann.suffix:
        shared = priv.suffix
    for suf in tables()["shared_hosting_suffixes"]:
        if host == suf or host.endswith("." + suf):
            shared = shared or suf
    return Host(host=host, registrable=registrable, site=site, suffix=icann.suffix, label=icann.domain or host, shared_platform=shared)


def decode_idna(label: str) -> str:
    try:
        return label.encode("ascii").decode("idna") if "xn--" in label else label
    except UnicodeError:
        return label


def scripts_in(text: str) -> set:
    out = set()
    for ch in text:
        if ch.isalpha():
            try:
                out.add(unicodedata.name(ch).split(" ")[0])
            except ValueError:
                pass
    return out


def brand_owning(domain: str) -> Optional[dict]:
    """The watchlist brand that genuinely owns this domain (or a parent of it)."""
    d = domain.lower()
    for b in brands():
        for real in b["domains"]:
            if d == real or d.endswith("." + real):
                return b
    return None


def site_name(h: "Host") -> str:
    """The name the owner chose: 'acme' for acme.com, 'csinva' for csinva.github.io."""
    if h.shared_platform:
        return h.site[: -len(h.shared_platform)].rstrip(".").split(".")[-1] if h.site != h.shared_platform else ""
    return h.label


def same_owner_name(a: str, b: str) -> bool:
    """acme / acme, or a dated or numbered variant of it (fullstackopen-2019 / fullstackopen)."""
    if not a or not b:
        return False
    a, b = a.lower(), b.lower()
    return a == b or a.startswith(b + "-") or b.startswith(a + "-")


def machine_made(name: str) -> bool:
    """Subdomain names that look generated rather than chosen: long hyphen chains, digit runs, mixed noise."""
    return bool(name) and (name.count("-") >= 3 or bool(re.search(r"\d{4,}", name)) or len(name) >= 28
                           or len(re.findall(r"[a-z]\d|\d[a-z]", name)) >= 3)


def brand_sibling(registrable: str) -> Optional[dict]:
    """A brand's own name on a country-code domain (costco.co.jp, amazon.de): its regional site, not a look-alike.

    Only the exact second-level name counts, and never on a TLD that scammers favour.
    """
    parts = registrable.lower().split(".")
    if len(parts) < 2 or len(parts[-1]) != 2 or "." + parts[-1] in tables()["abused_tlds"] or parts[-1] in tables()["abused_tlds"]:
        return None
    label = parts[0]
    for b in brands():
        if any(real.split(".")[0] == label and len(label) >= 4 for real in b["domains"]):
            return b
    return None


def _tokens(label: str) -> List[str]:
    return [t for t in re.split(r"[-_.\d]+", label.lower()) if t]


def brand_tokens_in(hostname: str) -> List[dict]:
    """Brands whose distinctive token appears in the hostname (any label, including subdomains)."""
    hits = []
    labels = hostname.lower().split(".")
    joined = "".join(labels)
    for b in brands():
        for tok in b["tokens"]:
            t = tok.replace("-", "")
            if any(t == x for lab in labels for x in _tokens(lab)) or (len(t) >= 6 and t in joined.replace("-", "")):
                hits.append(b)
                break
    return hits


@lru_cache(maxsize=512)
def _perms(real: str) -> Dict[str, str]:
    """dnstwist permutations of one genuine domain: {lookalike: fuzzer}."""
    try:
        import dnstwist
        f = dnstwist.Fuzzer(real)
        f.generate()
        perms = f.permutations() if hasattr(f, "permutations") else f.domains
    except Exception:
        return {}
    out = {}
    for p in perms:
        dom = p["domain"] if isinstance(p, dict) else str(p)
        fz = p.get("fuzzer", "") if isinstance(p, dict) else ""
        if dom != real and not fz.startswith("*"):
            out[dom] = fz or "permutation"
    return out


def lookalike_of(registrable: str) -> Optional[str]:
    """Brand this domain imitates, using dnstwist on brands whose name is close to it."""
    from difflib import SequenceMatcher
    reg = registrable.lower()
    if brand_owning(reg):
        return None
    label = reg.split(".")[0]
    for b in brands():
        for real in b["domains"][:3]:
            rl = real.split(".")[0]
            if len(rl) < 4 or abs(len(rl) - len(label)) > 3:
                continue
            if SequenceMatcher(None, label, rl).ratio() < 0.7:
                continue
            fz = _perms(real).get(reg)
            if fz:
                return f"{b['name']} ({real}, {fz})"
    return None


def zip_state(zip5: str) -> Optional[str]:
    z = zip5[:3]
    for lo, hi, st in tables()["zip3_ranges"]:
        if lo <= z <= hi:
            return st
    return None
