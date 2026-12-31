"""Domain & DNS, TLS & HTTP, and History checks."""
from __future__ import annotations

import re
from datetime import date
from urllib.parse import urlparse

from ..domains import (
    brand_owning,
    brand_sibling,
    brand_tokens_in,
    decode_idna,
    lookalike_of,
    machine_made,
    parse_host,
    same_owner_name,
    scripts_in,
    site_name,
    tables,
)
from .base import GATE, Ctx, check, claims, clear, hit, rx, unknown

TRUST_WORDS = ("secure", "verify", "verification", "official", "support", "login", "signin", "refund", "claim",
               "pay", "payment", "update", "account", "billing", "wallet", "recover", "unlock", "toll", "delivery")
PARKED = rx(r"this domain (?:name )?(?:may be|is) for sale", r"buy this domain", r"domain (?:is )?parked",
            r"parked (?:free|domain)", r"sedoparking|bodis\.com|parkingcrew|afternic|hugedomains|dan\.com/buy")


# ---------------------------------------------------------------- Domain & DNS

@check("U-D01", "protocol")
def domain_age(c: Ctx):
    age = c.age_days()
    if age is None:
        return unknown("registration date unavailable")
    created = c.cap.rdap["created"]
    if age < 90:
        return hit(2, f"registered {created} ({age} days ago)", ["rdap"])
    if age < 365:
        return hit(1, f"registered {created} ({age} days ago)", ["rdap"])
    if age > 3 * 365:
        # An old domain vouches for its owner, not for a page someone slipped onto it.
        from .link import borrows_age
        if borrows_age(c):
            return clear(f"registered {created}, but the link points to a page that doesn't belong to the site")
        return hit(-2, f"registered {created}", ["rdap"])
    return clear(f"registered {created}")


@check("U-D02", "protocol")
def short_term(c: Ctx):
    r, age = c.cap.rdap, c.age_days()
    if not r or age is None or not r.get("expires"):
        return unknown()
    term = (date.fromisoformat(r["expires"][:10]) - date.fromisoformat(r["created"][:10])).days
    if age < 365 and term <= 366:
        return hit(1, f"registered for {term} days", ["rdap"])
    return clear()


@check("U-D03", "protocol")
def ownership_change(c: Ctx):
    r, age = c.cap.rdap, c.age_days()
    if not r or age is None:
        return unknown()
    ch = r.get("transferred") or None
    if age > 730 and ch:
        try:
            if (c.now - date.fromisoformat(ch[:10])).days < 90:
                return hit(3, f"registered {r['created']}, transferred {ch}", ["rdap"])
        except ValueError:
            pass
    return clear()


@check("U-D04", "protocol")
def hold_status(c: Ctx):
    r = c.cap.rdap
    if not r:
        return unknown()
    bad = [s for s in r.get("status", []) if any(k in s.replace(" ", "") for k in ("serverhold", "clienthold", "pendingdelete", "redemptionperiod"))]
    return hit(3, ", ".join(bad), ["rdap"]) if bad else clear()


@check("U-D05")
def abused_tld(c: Ctx):
    tld = c.host.suffix.split(".")[-1]
    return hit(1, f".{tld}") if tld in tables()["abused_tlds"] else clear()


@check("U-D06")
def verified_tld(c: Ctx):
    tld = c.host.suffix.split(".")[-1]
    if tld in ("bank", "insurance", "pharmacy", "gov", "mil"):
        return hit(-2, f".{tld} is issued only to verified institutions")
    return None


@check("U-D07")
def punycode(c: Ctx):
    h = c.host.host
    if "xn--" not in h:
        return clear()
    decoded = ".".join(decode_idna(x) for x in h.split("."))
    scripts = scripts_in(decoded.replace(".", ""))
    if len(scripts) > 1 or (scripts and "LATIN" not in scripts and lookalike_of(c.host.registrable)):
        return hit(3, f"{h} decodes to {decoded} (mixed scripts: {', '.join(sorted(scripts))})")
    return hit(1, f"{h} decodes to {decoded}")


@check("U-D08")
def brand_in_domain(c: Ctx):
    if (brand_owning(c.host.registrable) and not c.host.shared_platform) or c.host.registrable in c.allowlist:
        return clear()
    if not c.host.shared_platform and brand_sibling(c.host.registrable):
        return clear(f"{c.host.registrable} is {brand_sibling(c.host.registrable)['name']}'s name on a country domain")
    b = brand_tokens_in(c.host.host if not c.host.shared_platform else c.host.host.replace(c.host.shared_platform, ""))
    if b:
        return hit(GATE, f"'{b[0]['name']}' appears in {c.host.host}, which is not one of its domains")
    return clear()


@check("U-D09")
def keyword_stuffed(c: Ctx):
    label = site_name(c.host) or c.host.label
    words = [w for w in TRUST_WORDS if w in label]
    if len(label) >= 25 or label.count("-") >= 2 or len(words) >= 2:
        return hit(2 if words else 1, f"{label}: {len(label)} characters, trust words: {', '.join(words) or 'none'}")
    return clear()


@check("U-D10")
def shared_platform(c: Ctx):
    sp = c.host.shared_platform
    if not sp:
        return clear()
    # Plenty of real projects live on free platforms. What matters is what the page does there.
    from .impersonation import brand_intent, crp
    name = site_name(c.host)
    why = []
    if crp(c):
        why.append("collects " + ", ".join(crp(c)))
    if re.search(r"eth_requestAccounts|wallet_requestPermissions|web3modal|walletconnect", c.f.all_js, re.I):
        why.append("asks to connect a crypto wallet")
    bi = brand_intent(c)
    if bi:
        why.append(f"presents itself as {bi[0]['name']}")
    words = [w for w in TRUST_WORDS if w in name]
    if words or brand_tokens_in(name):
        why.append(f"its name '{name}' uses " + ", ".join(words or [brand_tokens_in(name)[0]["name"]]))
    if why:
        return hit(3, f"free {sp} page that " + "; ".join(why))
    if machine_made(name):
        return hit(2, f"generated-looking name on {sp}: {name}")
    return hit(1, f"site lives on {sp}")


@check("U-D11")
def parked(c: Ctx):
    h = claims(c.text[:5000], PARKED, 1)
    return hit(2, h[0]) if h else clear()


@check("U-D12", "protocol")
def mx(c: Ctx):
    v = c.cap.dns.get("mx")
    if v is None:
        return unknown("DNS unavailable")
    if v == []:
        name = site_name(c.host)
        for d, mxs in (c.cap.dns.get("mx_other") or {}).items():
            other = site_name(parse_host(d))
            if mxs and len(name) >= 4 and (other.startswith(name) or name.startswith(other) or same_owner_name(name, other)):
                return clear(f"no MX here, but the site's email domain {d} receives mail")
        own = any(e.endswith("@" + c.host.registrable) for e in c.f.emails)
        return hit(2 if own else 1, "no MX record" + (" though the site lists an address at this domain" if own else ""), ["dns:mx"])
    return clear(", ".join(v[:2]))


@check("U-D13", "protocol")
def spf(c: Ctx):
    v = c.cap.dns.get("txt")
    if v is None:
        return unknown()
    if not c.cap.dns.get("mx"):
        return None
    return clear() if any(t.lower().startswith("v=spf1") for t in v) else hit(1, "no SPF record", ["dns:txt"])


@check("U-D14", "protocol")
def dmarc(c: Ctx):
    v = c.cap.dns.get("dmarc")
    if v is None:
        return unknown()
    rec = next((t for t in v if t.lower().startswith("v=dmarc1")), "")
    if re.search(r"p\s*=\s*(quarantine|reject)", rec, re.I):
        return hit(-1, rec[:80], ["dns:dmarc"])
    return clear(rec[:80] or "no enforced DMARC")


@check("U-D15", "protocol")
def business_mail(c: Ctx):
    v = c.cap.dns.get("mx")
    if v is None:
        return unknown()
    blob = " ".join(v).lower()
    if "google.com" in blob or "googlemail.com" in blob or "outlook.com" in blob:
        return hit(-1, v[0], ["dns:mx"])
    return clear()


@check("U-D16", "protocol")
def dnssec(c: Ctx):
    v = c.cap.dns.get("ds")
    if v is None:
        return unknown()
    return hit(-1, "DS record published", ["dns:ds"]) if v else clear()


@check("U-D17", "protocol")
def wildcard(c: Ctx):
    v = c.cap.dns.get("wildcard")
    if v is None:
        return unknown()
    return hit(1, "random subdomains resolve", ["dns:wildcard"]) if v else clear()


@check("U-D18", "protocol")
def caa(c: Ctx):
    v = c.cap.dns.get("caa")
    if v is None:
        return unknown()
    return hit(-1, v[0][:60], ["dns:caa"]) if v else clear()


@check("U-D19")
def email_domain_differs(c: Ctx):
    free = set(tables()["free_mail"])
    other = [e for e in c.f.emails if e.split("@")[1] not in free and parse_host(e.split("@")[1]).site != c.host.site]
    own = [e for e in c.f.emails if parse_host(e.split("@")[1]).site == c.host.site]
    if not c.f.emails:
        return None
    return hit(1, ", ".join(other[:2])) if other and not own else clear()


@check("U-D20")
def free_webmail(c: Ctx):
    free = set(tables()["free_mail"])
    fe = [e for e in c.f.emails if e.split("@")[1] in free]
    own = [e for e in c.f.emails if parse_host(e.split("@")[1]).site == c.host.site]
    if not c.f.emails:
        return None
    return hit(2, ", ".join(fe[:2])) if fe and not own else clear()


# ---------------------------------------------------------------- TLS & HTTP

@check("U-T01", "protocol")
def https(c: Ctx):
    final = c.cap.final_url or c.cap.url
    plain_forms = [fm for fm in c.f.forms if fm["action"].startswith("http://")]
    sensitive = any(i["type"] == "password" or "card" in i["name"] or "cc-" in i["autocomplete"] for fm in plain_forms for i in fm["inputs"])
    if sensitive:
        return hit(GATE, "a login or payment form posts over plain HTTP")
    if final.startswith("http://") or plain_forms:
        return hit(2, "page or form served over plain HTTP", ["redirects"])
    return clear()


@check("U-T02", "protocol")
def broken_cert(c: Ctx):
    t = c.cap.tls
    if t is None:
        return unknown() if (c.cap.final_url or c.cap.url).startswith("https") else None
    if t.get("error"):
        return hit(3, t["error"], ["tls"])
    na = t.get("not_after")
    if na and na < c.now.isoformat():
        return hit(3, f"expired {na}", ["tls"])
    return clear(t.get("issuer") or "")


@check("U-T03", "protocol")
def cert_org(c: Ctx):
    t = c.cap.tls
    if not t or t.get("error"):
        return unknown() if t is None else clear()
    org = t.get("subject_o")
    if not org:
        return clear("domain-validated certificate")
    names = " ".join(c.f.legal_names).lower() + " " + c.f.title.lower()
    first = re.sub(r"[^a-z0-9 ]", "", org.lower()).split()
    if first and first[0] in names:
        return hit(-2, f"certificate names {org}", ["tls"])
    if c.f.legal_names:
        return hit(3, f"certificate names {org}; site says {c.f.legal_names[0]}", ["tls"])
    return hit(-1, f"certificate names {org}", ["tls"])


@check("U-T04", "protocol")
def shared_cert(c: Ctx):
    t = c.cap.tls
    if not t or t.get("error"):
        return unknown() if t is None else clear()
    sites = {parse_host(s.lstrip("*.")).site for s in t.get("san", [])}
    sites.discard(c.host.site)
    if len(sites) >= 10:
        return hit(2, f"certificate also covers {len(sites)} other sites, e.g. {', '.join(sorted(sites)[:3])}", ["tls"])
    return clear()


@check("U-T05", "protocol")
def sec_headers(c: Ctx):
    h = c.cap.headers
    if not h:
        return unknown()
    have = [k for k in ("strict-transport-security", "content-security-policy", "x-content-type-options") if k in h]
    return hit(-1, ", ".join(have)) if len(have) >= 2 else clear()


@check("U-T06", "protocol")
def redirect_chain(c: Ctx):
    chain = c.cap.redirects
    if not chain:
        return unknown()
    hosts = [urlparse(u).hostname or "" for u in chain]
    short = [h for h in hosts if h in tables()["shorteners"]]
    sites = {parse_host(h).site for h in hosts}
    if short or len(chain) >= 4 or len(sites) >= 3:
        return hit(2, " > ".join(hosts[:5]), ["redirects"])
    return clear(" > ".join(hosts[:3]))


@check("U-T08")
def script_redirect(c: Ctx):
    refresh = c.f.meta.get("refresh", "")
    m = re.search(r"url\s*=\s*['\"]?([^'\" >]+)", refresh, re.I)
    targets = [m.group(1)] if m else []
    targets += re.findall(r"(?:window\.|document\.|top\.)?location(?:\.href)?\s*=\s*['\"](https?://[^'\"]+)", c.f.inline_js)[:3]
    targets += re.findall(r"location\.(?:replace|assign)\(\s*['\"](https?://[^'\"]+)", c.f.inline_js)[:3]
    away = [t for t in targets if t.startswith("http") and parse_host(urlparse(t).hostname or "").site != c.host.site
            # a project page sending visitors to its own domain (me.github.io -> me.dev) is not a redirect away
            and not same_owner_name(site_name(parse_host(urlparse(t).hostname or "")), site_name(c.host))]
    return hit(2, f"sends visitors to {urlparse(away[0]).hostname}") if away else clear()


@check("U-T09")
def hidden_from_search(c: Ctx):
    robots = (c.f.meta.get("robots", "") + " " + c.f.meta.get("googlebot", "")).lower()
    disallow_all = bool(c.cap.robots and re.search(r"user-agent:\s*\*\s*\n(?:[^\n]*\n)*?\s*disallow:\s*/\s*(?:\n|$)", c.cap.robots, re.I))
    if "noindex" in robots or disallow_all:
        return hit(1, "noindex" if "noindex" in robots else "robots.txt disallows everything")
    return clear()


@check("U-T10")
def gated(c: Ctx):
    words = len(c.f.home_text.split())
    if words < 25 and len(c.f.inline_js) > 2000:
        return hit(1, f"homepage shows {words} words; content is script-gated")
    if re.search(r"checking your browser|verify you are human|enable javascript and cookies to continue", c.f.home_text, re.I) and words < 80:
        return hit(1, "challenge page in front of the content")
    return clear()


# ---------------------------------------------------------------- History

def _months_ago(c: Ctx, ym: str) -> int:
    y, m = map(int, ym[:7].split("-"))
    return (c.now.year - y) * 12 + c.now.month - m


@check("U-H01")
def oldest_upload(c: Ctx):
    if not c.f.upload_months:
        return None
    oldest = min(c.f.upload_months)
    return hit(2, f"oldest upload {oldest}") if _months_ago(c, oldest) < 3 else clear(f"oldest upload {oldest}")


@check("U-H02")
def copyright_vs_claims(c: Ctx):
    ys, since = c.f.copyright_years, c.f.since_years
    if not ys or not since:
        return None
    if min(ys) >= c.now.year - 1 and min(since) <= c.now.year - 5 and (c.age_days() or 99999) < 730:
        return hit(3, f"© {min(ys)} only, claims since {min(since)}")
    return clear()


@check("U-H03")
def sitemap_dates(c: Ctx):
    if not c.f.sitemap_dates:
        return None
    first = c.f.sitemap_dates[0]
    try:
        days = (c.now - date.fromisoformat(first)).days
    except ValueError:
        return None
    return hit(2, f"earliest sitemap date {first}") if days < 90 else clear(f"earliest {first}")


@check("U-H04")
def bulk_posts(c: Ctx):
    if len(c.f.post_dates) < 5:
        return None
    from collections import Counter
    day, n = Counter(c.f.post_dates).most_common(1)[0]
    return hit(2, f"{n} posts dated {day}") if n >= 10 else clear()


@check("U-H05", "protocol")
def last_modified(c: Ctx):
    lm = c.cap.headers.get("last-modified")
    if not lm:
        return None
    from email.utils import parsedate_to_datetime
    try:
        d = parsedate_to_datetime(lm).date()
    except (TypeError, ValueError):
        return None
    return hit(1, f"Last-Modified {d}") if (c.now - d).days < 90 and (c.age_days() or 99999) < 180 else clear()


@check("U-H06", "protocol")
def founding_vs_age(c: Ctx):
    age = c.age_days()
    claimed = [y for y in c.f.since_years if y <= c.now.year - 3]
    exp = [int(x) for x in re.findall(r"\b(\d{1,2})\+?\s+years?\s+(?:of\s+)?(?:experience|in business)", c.text, re.I) if 5 <= int(x) <= 80]
    if age is None:
        return unknown() if (claimed or exp) else None
    if not claimed and not exp:
        return None
    if age < 365:
        what = f"since {min(claimed)}" if claimed else f"{max(exp)} years of experience"
        return hit(3, f"claims {what}; domain registered {c.cap.rdap['created']}", ["rdap"])
    return clear()


@check("U-H07", "protocol")
def counts_vs_age(c: Ctx):
    from ..extract import BIG_COUNT
    m = BIG_COUNT.search(c.text)
    if not m:
        return None
    age = c.age_days()
    if age is None:
        return unknown()
    return hit(3, f"\"{m.group(0)}\" on a domain {age} days old", ["rdap"]) if age < 365 else clear()


@check("U-H08", "lookup")
def first_cert(c: Ctx):
    v = c.cap.lookups.get("crt_first")
    if v is None:
        return unknown()
    if not v:
        return clear()
    return hit(2, f"first certificate {v}") if (c.now - date.fromisoformat(v)).days < 90 else clear(f"first certificate {v}")


@check("U-H09", "lookup")
def archive(c: Ctx):
    v = c.cap.lookups.get("wayback_first")
    if v is None:
        return unknown()
    if not v:
        return hit(2, "never archived")
    first = date(int(v[:4]), int(v[4:6]), int(v[6:8]))
    days = (c.now - first).days
    if days > 730:
        return hit(-2, f"archived since {first}")
    return hit(2, f"first archived {first}") if days < 183 else clear()


def random_label(label: str) -> bool:
    """Names a person didn't choose: xsbx1dyj, a48tqthd, kcdcmdlt (a drainer campaign on 2026-12-31).

    Digits are fine between real words (web3auth, 1password); one- or two-letter scraps between
    digits are not (a48tqthd, mufttu6a). Without digits, a name with almost no vowels is generated.
    """
    label = label.lower()
    if len(label) < 6 or not label.isalnum():
        return False
    letters = [ch for ch in label if ch.isalpha()]
    switches = sum(1 for a, b in zip(label, label[1:]) if a.isdigit() != b.isdigit())
    scraps = [seg for seg in re.split(r"\d+", label) if seg]
    if switches >= 2 and len(letters) >= 3 and any(len(seg) <= 2 for seg in scraps):
        return True
    vowels = sum(ch in "aeiou" for ch in letters)
    return len(letters) >= 6 and vowels / len(letters) < 0.2


@check("U-D21", "protocol")
def random_domain(c: Ctx):
    if c.host.shared_platform:
        return None          # U-D10 judges names on free platforms
    if brand_owning(c.host.registrable) or c.host.registrable in c.allowlist:
        return clear()
    if random_label(c.host.label):
        return hit(2, f"'{c.host.label}' looks generated, not chosen")
    return clear()
