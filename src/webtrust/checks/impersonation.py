"""Impersonation & kits: checks borrowed from open-source projects.

U-I01/U-I02 follow the reference-based approach of Phishpedia, PhishIntention and KnowPhish
(brand shown vs domain, credential-requiring page), using page text and logo alt/src instead of
a vision model. U-I03 runs dnstwist. U-I07 runs the IOK ruleset. U-I08 probes for left-behind
kit archives the way kitphishr does. U-I12/U-I13 index resources the way Lookyloo does.
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import List, Optional

from .. import iok
from ..domains import brand_owning, brand_sibling, brand_tokens_in, brands, data_file, lookalike_of, parse_host
from .base import GATE, Ctx, check, clear, hit, unknown


@lru_cache(maxsize=1)
def _brand_patterns():
    out = []
    for b in brands():
        for n in b["names"]:
            out.append((b, re.compile(r"(?<![A-Za-z0-9])" + re.escape(n) + r"(?![A-Za-z0-9])", re.I if len(n) > 4 else 0)))
    return out


def crp(c: Ctx) -> List[str]:
    """What the page's forms collect, if it is built to take credentials or payment."""
    kinds = set()
    for fm in c.f.forms:
        for i in fm["inputs"]:
            blob = " ".join((i["name"], i["id"], i["placeholder"], i["autocomplete"]))
            if i["type"] == "password":
                kinds.add("password")
            if re.search(r"card.?number|cc.?num|cardnumber|cc-number|cvv|cvc", blob, re.I):
                kinds.add("card")
            if re.search(r"ssn|social.?security", blob, re.I):
                kinds.add("SSN")
            if re.search(r"seed|mnemonic|recovery.?phrase|private.?key", blob, re.I):
                kinds.add("seed phrase")
            if re.search(r"\botp\b|one.?time|verification.?code|sms.?code", blob, re.I):
                kinds.add("one-time code")
    return sorted(kinds)


def brand_intent(c: Ctx) -> Optional[tuple]:
    """(brand, where) the page presents itself as, from title, site name, logo or first heading."""
    surfaces = [("title", c.f.title), ("site name", c.f.meta.get("og:site_name", "")), ("description", c.f.meta.get("og:title", ""))]
    logos = " ".join(i["alt"] + " " + i["src"].rsplit("/", 1)[-1] for i in c.f.images[:15] if re.search(r"logo|brand|header", i["alt"] + i["src"], re.I))
    surfaces.append(("logo", logos))
    heads = re.findall(r"<h1[^>]*>(.*?)</h1>", c.cap.home_html[:200000], re.I | re.S)
    surfaces.append(("heading", re.sub(r"<[^>]+>", " ", heads[0]) if heads else ""))
    for where, txt in surfaces:
        if not txt:
            continue
        for b, pat in _brand_patterns():
            if pat.search(txt):
                return b, where
    return None


def _allowed(c: Ctx) -> bool:
    if c.host.shared_platform:  # anyone can publish on a shared host, even one owned by a brand
        return c.host.site in c.allowlist
    return bool(brand_owning(c.host.registrable) or brand_sibling(c.host.registrable)) or c.host.registrable in c.allowlist \
        or c.host.site in c.allowlist


@check("U-I01")
def brand_vs_domain(c: Ctx):
    if _allowed(c):
        return clear()
    bi = brand_intent(c)
    if not bi:
        return clear()
    b, where = bi
    kinds = crp(c)
    if kinds:
        return hit(GATE, f"presents itself as {b['name']} (in the {where}) and asks for {', '.join(kinds)}, on {c.host.registrable}")
    if brand_tokens_in(c.host.host) or lookalike_of(c.host.registrable):
        return hit(GATE, f"presents itself as {b['name']} on look-alike domain {c.host.registrable}")
    if where in ("title", "site name", "logo"):
        return hit(1, f"{where} names {b['name']}, but the domain is {c.host.registrable}")
    return clear()


@check("U-I02")
def credential_page(c: Ctx):
    kinds = crp(c)
    return hit(1, "collects " + ", ".join(kinds)) if kinds else clear()


@check("U-I03")
def permutation(c: Ctx):
    if _allowed(c):
        return clear()
    lk = lookalike_of(c.host.registrable)
    return hit(GATE, f"{c.host.registrable} is a dnstwist permutation of {lk}") if lk else clear()


@lru_cache(maxsize=1)
def _refs():
    folder = data_file("brand_refs")
    try:
        return {e.name.rsplit(".", 1)[0]: e.read_text().strip() for e in folder.iterdir() if e.name.endswith(".tlsh")}
    except (FileNotFoundError, NotADirectoryError):
        return {}


@check("U-I04")
def html_similarity(c: Ctx):
    refs = _refs()
    if not refs or _allowed(c):
        return None
    try:
        import tlsh
    except ImportError:
        return None
    h = tlsh.hash(c.cap.home_html.encode("utf-8", "replace"))
    if not h or h == "TNULL":
        return None
    for brand, ref in refs.items():
        if tlsh.diff(h, ref) < 60:
            return hit(GATE, f"page HTML is near-identical to {brand}'s genuine page (TLSH distance {tlsh.diff(h, ref)})")
    return clear()


@check("U-I06", "protocol")
def lookalike_mx(c: Ctx):
    if _allowed(c) or not (lookalike_of(c.host.registrable) or brand_tokens_in(c.host.host)):
        return None
    mx = c.cap.dns.get("mx")
    if mx is None:
        return unknown()
    return hit(2, f"look-alike domain receives mail at {mx[0]}", ["dns:mx"]) if mx else clear()


@check("U-I07")
def iok_rules(c: Ctx):
    home_url = next(iter(c.cap.pages))
    fields = iok.page_fields(c.cap.home_html, home_url, c.cap.scripts, c.cap.headers, hostname=c.host.host)
    matched = iok.match(fields)
    # Kit fingerprints and named campaigns are proof; technique rules (a captcha, a site-copier
    # comment, a website builder) also appear on ordinary sites, so they only add weight.
    # Exfiltration rules flag where form data goes (Telegram, formspree...). Plenty of personal sites
    # post a contact form to formspree; it is proof only when the page asks for secrets.
    secrets = c.takes_secrets()
    kits = [r for r in matched if iok.is_fingerprint(r) and (secrets or not iok.is_exfiltration(r))]
    if kits:
        r = kits[0]
        return hit(GATE, f"matches IOK rule \"{r.title}\"" + (f" and {len(kits) - 1} more" if len(kits) > 1 else ""),
                   [f"page:{home_url}", f"iok:{r.id}"])
    if matched:
        r = matched[0]
        return hit(1, f"uses a technique IOK tracks: \"{r.title}\"", [f"page:{home_url}", f"iok:{r.id}"])
    return clear(f"{len(iok.rules())} IOK rules checked")


@check("U-I08")
def kit_archive(c: Ctx):
    probes = c.cap.lookups.get("kit_probe")
    if probes is None:
        return None
    return hit(GATE, f"open directory or kit archive at {probes[0]}") if probes else clear()


@check("U-I09")
def visitor_screening(c: Ctx):
    js = c.f.all_js
    ip = re.findall(r"ipapi\.co|ip-api\.com|ipinfo\.io|api\.ipify\.org|ipgeolocation\.io|geolocation-db\.com|extreme-ip-lookup|freegeoip|ipwho\.is|db-ip\.com", js)
    bot = re.search(r"navigator\.webdriver|HeadlessChrome|phantom|callPhantom|__nightmare|selenium", js)
    if ip and bot:
        return hit(3, f"looks up the visitor's IP ({ip[0]}) and tests for automation before showing content")
    if bot and re.search(r"(?:location|document\.body\.innerHTML)\s*=", js):
        return hit(3, "tests for automated browsers and changes the page for them")
    return clear()


@check("U-I12")
def shared_resources(c: Ctx):
    store = c.history
    if store is None or not c.cap.scripts:
        return None
    from ..capture import sha
    keys = [f"res:{sha(s)}" for s in c.cap.scripts.values() if len(s) > 2000]
    m = store.flagged_match(keys, exclude_site=c.host.site)
    return hit(GATE, f"loads the same script file as flagged site {m['site']}") if m else clear()


@check("U-I13")
def domain_tree(c: Ctx):
    hosts = {i["host"] for i in c.f.images} | set(c.f.script_hosts)
    hosts.discard("")
    third = {h for h in hosts if parse_host(h).site != c.host.site}
    return hit(0, f"{len(third)} third-party hosts") if hosts else None


@check("U-I14")
def allowlisted(c: Ctx):
    b = None if c.host.shared_platform else brand_owning(c.host.registrable)
    if b:
        return hit(-3, f"{c.host.registrable} belongs to {b['name']}")
    if c.host.registrable in c.allowlist or c.host.site in c.allowlist:
        return hit(-3, f"{c.host.registrable} is on your verified allowlist")
    return None


@check("U-I15")
def brand_icon(c: Ctx):
    """The page's favicon is a watched brand's icon (visual.py), on a site the brand doesn't own."""
    if not c.cap.icon:
        return None
    m = c.cap.lookups.get("icon_match")
    if not m:
        return clear(f"icon doesn't match any of {len(brands())} watched brands")
    if _allowed(c):
        return clear(f"uses its own {m['brand']} icon")
    why = f"uses {m['brand']}'s icon ({m['bits']} of 128 hash bits differ) on a site {m['brand']} doesn't own"
    if c.takes_secrets() or brand_intent(c) or c.young() or c.host.shared_platform:
        return hit(GATE, why)
    return hit(3, why)
