"""Legal identity, Address & phone, and People checks."""
from __future__ import annotations

import re
from urllib.parse import urlparse

from ..domains import brand_owning, parse_host, same_owner_name, site_name, tables
from .base import GATE, Ctx, check, claims, clear, hit, rx, unknown

TEMPLATE = rx(r"\[(?:company|business|website|your)[ _]?(?:name|company|website)\]", r"\byour company (?:llc|inc|name)\b",
              r"\b(?:company|business) name here\b", r"\binsert (?:company|business) name\b",
              r"\blorem ipsum\b(?=.*privacy)")
FOREIGN_LAW = re.compile(r"hong kong|cyprus|seychelles|vanuatu|saint vincent|st\.? vincent|belize|marshall islands|"
                         r"british virgin|cayman|malta|estonia|united kingdom|england|singapore|china|india|nigeria|philippines|"
                         r"pakistan|bangladesh|vietnam|indonesia|turkey|russia|ukraine|dubai|united arab emirates|lithuania", re.I)
US_CLAIM = re.compile(r"\b(?:US-based|U\.S\.-based|American(?:-owned| company| owned)|based in (?:the )?(?:US|U\.S\.|USA|United States)|"
                      r"headquartered in [A-Z][a-z]+,? (?:" + "|".join(tables()["states"].keys()) + r"|" +
                      "|".join(tables()["states"].values()) + r"))\b")
NAMED_ROLE = re.compile(r"(?:Founder|Co-?founder|CEO|Chief Executive(?: Officer)?|President|Managing (?:Director|Partner)|Owner|"
                        r"Principal|Director|Partner|CFO|COO|CTO)\s*[:,\-–—|]?\s*((?:Dr\.|Mr\.|Ms\.|Mrs\.)?\s?[A-Z][a-z]+(?:\s[A-Z]\.)?\s[A-Z][a-z]+)")
NAME_ROLE = re.compile(r"((?:Dr\.|Mr\.|Ms\.|Mrs\.)?\s?[A-Z][a-z]+(?:\s[A-Z]\.)?\s[A-Z][a-z]+)\s*[,\-–—|(\n]\s*(?:our\s+|the\s+)?"
                       r"(?:Founder|Co-?founder|CEO|Chief Executive|President|Managing Director|Owner|Principal|Director|Partner)")
STOP = {"Our", "The", "We", "Meet", "About", "Team", "Contact", "Read", "More", "Learn", "Why", "How", "Home", "Free", "Get", "Your", "With"}
NON_US_TZ = re.compile(r"\b(IST|GMT\s?\+\s?[1-9]|UTC\s?\+\s?[1-9]|CET|CEST|EET|PKT|WIB|SGT|HKT|GMT\+8|BST|AEST)\b")
US_TZ = re.compile(r"\b(?:EST|EDT|ET|CST|CDT|CT|MST|MDT|MT|PST|PDT|PT|Eastern|Pacific|Central|Mountain)\b")


# ---------------------------------------------------------------- Legal identity

def _takes_money(c: Ctx) -> bool:
    return bool(re.search(r"\b(?:checkout|add to cart|pay now|buy now|deposit|subscribe|pricing|invest|apply now|donate|book now|order now)\b", c.low)) \
        or bool(c.f.processors)


@check("U-L01")
def legal_name(c: Ctx):
    if c.f.legal_names:
        return clear(c.f.legal_names[0])
    return hit(2, "no Inc., LLC or Corp. name on a site that takes money") if _takes_money(c) else hit(1, "no legal entity name anywhere")


@check("U-L02")
def consistent_name(c: Ctx):
    names = {re.sub(r"[^a-z0-9]", "", n.lower().split(" inc")[0].split(" llc")[0].split(" corp")[0]) for n in c.f.legal_names}
    names = {n for n in names if len(n) >= 4}
    if len(names) < 2:
        return None if not names else clear()
    # Accept prefixes of each other (Acme vs Acme Holdings)
    ns = sorted(names, key=len)
    distinct = [n for i, n in enumerate(ns) if not any(n.startswith(m) or m.startswith(n) for m in ns[:i])]
    return hit(3, "; ".join(c.f.legal_names[:3])) if len(distinct) >= 3 else clear()


@check("U-L03")
def template_leftovers(c: Ctx):
    h = [m.group(0) for p in TEMPLATE for m in [p.search(c.text)] if m]
    return hit(GATE, f"template text left in place: \"{h[0]}\"") if h else clear()


@check("U-L04")
def tags_point_elsewhere(c: Ctx):
    found = []
    for k in ("canonical", "og:url"):
        v = c.f.meta.get(k, "")
        h = urlparse(v).hostname if v.startswith("http") else None
        # The same name elsewhere (brand.co.uk -> brand.com, me.github.io -> me.io) is the owner's own site.
        if h and parse_host(h).site != c.host.site and not h.endswith(("google.com", "facebook.com")) \
                and not same_owner_name(site_name(parse_host(h)), site_name(c.host)):
            found.append((k, h))
    if not found:
        return clear()
    text = "; ".join(f"{k} → {h}" for k, h in found)
    # A cloned page keeps the original's tags. So do sister brands, parent companies and site templates,
    # so this is proof only when it points at a watched brand, the name copies the target, the page takes
    # secrets, or the domain is under a year old.
    name = site_name(c.host)
    copied = any(brand_owning(parse_host(h).registrable) or (len(site_name(parse_host(h))) >= 4 and site_name(parse_host(h)) in name)
                 for _, h in found)
    if copied or c.takes_secrets() or c.young():
        return hit(GATE, text)
    return hit(3, text)


@check("U-L05")
def governing_law(c: Ctx):
    if not c.f.governing_law:
        return None
    foreign = [g for g in c.f.governing_law if FOREIGN_LAW.search(g)]
    if foreign and US_CLAIM.search(c.text):
        return hit(3, f"governed by the laws of {foreign[0]} while claiming to be a US business")
    if foreign:
        return hit(1, f"governed by the laws of {foreign[0]}")
    return clear(c.f.governing_law[0])


@check("U-L06")
def privacy_policy(c: Ctx):
    has = any(re.search(r"privacy", (a["text"] + " " + a["href"]).lower()) for a in c.f.anchors)
    collects = any(i["type"] in ("email", "tel", "password") or "email" in i["name"] for fm in c.f.forms for i in fm["inputs"])
    if has:
        return clear()
    return hit(1, "collects personal data with no privacy policy link") if collects else clear()


@check("U-L07")
def formation_state(c: Ctx):
    return hit(-1, f"a {c.f.formation_state} entity") if c.f.formation_state else clear()


@check("U-L08")
def ein_prefix(c: Ctx):
    if not c.f.eins:
        return None
    bad = [e for e in c.f.eins if e[:2] not in tables()["valid_ein_prefixes"]]
    return hit(GATE, f"EIN {bad[0]} uses a prefix the IRS never issues") if bad else clear(c.f.eins[0])


@check("U-L13")
def copyright_holder(c: Ctx):
    m = re.search(r"(?:©|copyright)\s*(?:\d{4}(?:\s*[-–]\s*\d{4})?)?\s*([A-Z][A-Za-z0-9&.' ]{2,50})", c.text)
    if not m or not c.f.legal_names:
        return None
    holder = re.sub(r"[^a-z0-9]", "", m.group(1).lower())[:8]
    names = re.sub(r"[^a-z0-9]", "", " ".join(c.f.legal_names).lower())
    site = re.sub(r"[^a-z0-9]", "", c.host.label.lower())
    return clear() if (holder in names or holder in site or site[:6] in holder) else hit(1, f"© {m.group(1).strip()} vs {c.f.legal_names[0]}")


# ---------------------------------------------------------------- Address & phone

@check("U-A01")
def us_address(c: Ctx):
    return clear(c.f.addresses[0]["text"]) if c.f.addresses else hit(1, "no US street address")


@check("U-A02")
def zip_state(c: Ctx):
    if not c.f.addresses:
        return None
    bad = [a for a in c.f.addresses if a["zip_state"] and a["zip_state"] != a["state"]]
    if bad:
        a = bad[0]
        return hit(3, f"ZIP {a['zip']} is in {a['zip_state']}, but the address says {a['state']}")
    return clear()


@check("U-A03")
def conflicting_addresses(c: Ctx):
    states = {a["state"] for a in c.f.addresses}
    branchy = re.search(r"\b(?:offices|locations|branches|stores|warehouses|headquarters and)\b", c.low)
    if len(states) >= 3 and not branchy:
        return hit(2, f"addresses in {', '.join(sorted(states))} with no branch labels")
    return clear() if c.f.addresses else None


@check("U-A04")
def mailbox(c: Ctx):
    for a in c.f.addresses:
        if re.search(r"\b(?:PMB|P\.?\s?O\.?\s?Box|Box)\b|#\s?\d{3,5}\b", a["text"], re.I):
            return hit(1, a["text"])
    return clear() if c.f.addresses else None


@check("U-A05")
def ra_address(c: Ctx):
    for a in c.f.addresses:
        low = re.sub(r"\s+", " ", a["text"].lower().replace("street", "st").replace("drive", "dr").replace("north", "n").replace("avenue", "ave").replace("road", "rd").replace("highway", "hwy"))
        if any(ra in low for ra in tables()["registered_agent_addresses"]):
            return hit(1, f"{a['text']} is a bulk registered-agent address")
    return clear() if c.f.addresses else None


@check("U-A07")
def phone_valid(c: Ctx):
    if not c.f.phones:
        return None
    for p in c.f.phones:
        area, exch, line = p[:3], p[3:6], p[6:]
        if area[1:] == "11" or area[1] == "9" or exch[1:] == "11":
            return hit(3, f"({area}) {exch}-{line} is not a valid US number")
        if exch == "555" and line.startswith("01"):
            return hit(3, f"({area}) {exch}-{line} is in the range reserved for fiction")
    return clear()


@check("U-A09")
def chat_only(c: Ctx):
    chats = [a for a in c.f.anchors if a["host"] in ("wa.me", "api.whatsapp.com", "t.me", "telegram.me", "signal.me", "line.me")]
    if chats and not c.f.phones:
        return hit(2, f"{len(chats)} chat-app links and no callable number")
    return clear()


@check("U-A10")
def form_only(c: Ctx):
    if not c.f.phones and not c.f.emails and not c.f.addresses:
        return hit(2, "no phone, email or address anywhere")
    return clear()


@check("U-A11")
def non_us_hours(c: Ctx):
    m = NON_US_TZ.search(c.text)
    if m and re.search(r"\b(?:hours|support|open|available|mon|monday)\b", c.text[max(0, m.start() - 120):m.end() + 40], re.I) and not US_TZ.search(c.text[max(0, m.start() - 120):m.end() + 60]):
        return hit(1, f"hours given in {m.group(1)}")
    return clear()


# ---------------------------------------------------------------- People

def _people(c: Ctx):
    names = set()
    for pat in (NAMED_ROLE, NAME_ROLE):
        for m in pat.finditer(c.text):
            n = m.group(1).strip()
            toks = re.sub(r"^(?:Dr|Mr|Ms|Mrs)\.\s?", "", n).split()
            if len(toks) >= 2 and not any(t.strip(".") in STOP for t in toks):
                names.add(n)
    return sorted(names)


@check("U-P01")
def named_people(c: Ctx):
    p = _people(c)
    return clear(", ".join(p[:3])) if p else hit(1, "nobody named")


@check("U-P02")
def stock_photos(c: Ctx):
    content = [i for i in c.f.images if not re.search(r"logo|icon|favicon|badge|sprite|flag|avatar|pixel|\.svg", i["src"], re.I)]
    stock = [i for i in content if any(h in i["host"] for h in ("unsplash.com", "pexels.com", "pixabay.com", "shutterstock.com", "freepik.com", "istockphoto.com", "gettyimages.com", "depositphotos.com", "dreamstime.com", "123rf.com"))
             or re.search(r"shutterstock_\d|istockphoto-\d|gettyimages-\d|depositphotos_\d|pexels-photo|unsplash", i["src"], re.I)]
    if not content:
        return None
    team = [i for i in stock if re.search(r"team|founder|ceo|staff|our people|advisor|agent|doctor|attorney", i["alt"], re.I)]
    if team:
        return hit(GATE, f"stock photo captioned \"{team[0]['alt']}\"")
    if len(stock) >= 2 and len(stock) / len(content) >= 0.5:
        return hit(1, f"{len(stock)} of {len(content)} photos are stock images")
    return clear()


@check("U-P05")
def profile_links(c: Ctx):
    prof = [a for a in c.f.anchors if a["host"].endswith("linkedin.com") and "/in/" in a["href"]]
    return hit(-1, f"{len(prof)} personal LinkedIn profiles linked") if prof else clear()


@check("U-P07")
def testimonials(c: Ctx):
    if not re.search(r"testimonial|what (?:our )?(?:clients|customers) say|reviews?\b", c.low):
        return None
    firsts = re.findall(r"[—–-]\s?([A-Z][a-z]+)(?:\s[A-Z]\.)?\s*(?:\n|$)", c.text)
    if len(firsts) >= 3:
        return hit(2, f"testimonials signed with first names only ({', '.join(firsts[:3])})")
    return clear()
