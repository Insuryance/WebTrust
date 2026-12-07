"""Turn a Capture into plain facts. No judgement here; checks/ does that."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Optional
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from .capture import Capture
from .domains import parse_host, tables, zip_state

STOCK_HOSTS = ("unsplash.com", "pexels.com", "pixabay.com", "shutterstock.com", "freepik.com", "istockphoto.com",
               "gettyimages.com", "stock.adobe.com", "depositphotos.com", "dreamstime.com", "123rf.com", "picsum.photos")
SOCIAL = {"facebook.com": "facebook", "instagram.com": "instagram", "twitter.com": "x", "x.com": "x",
          "linkedin.com": "linkedin", "youtube.com": "youtube", "tiktok.com": "tiktok", "pinterest.com": "pinterest",
          "threads.net": "threads", "github.com": "github"}
PROCESSORS = {"js.stripe.com": "Stripe", "checkout.stripe.com": "Stripe", "paypal.com/sdk": "PayPal", "paypalobjects.com": "PayPal",
              "checkout.shopify.com": "Shopify", "cdn.shopify.com": "Shopify", "squareup.com": "Square", "web.squarecdn.com": "Square",
              "braintreegateway.com": "Braintree", "adyen.com": "Adyen", "authorize.net": "Authorize.net", "klarna.com": "Klarna",
              "affirm.com": "Affirm", "plaid.com": "Plaid"}
# Phrases that name a verification seal (word-bounded, so "bbb" inside a hash or "truste" inside
# "trusted" don't count). Review widgets such as Trustpilot are not seals.
SEALS = ("bbb accredited", "bbb rating", "better business bureau", "norton secured", "norton safe", "mcafee secure",
         "trustedsite", "trustwave", "verisign secured", "geotrust", "truste certified", "trustarc", "sitelock",
         "comodo secure", "digicert secured", "ssl secure", "verified secure", "secure checkout badge")
SEAL_RX = re.compile(r"(?<![a-z0-9])(" + "|".join(re.escape(x).replace(r"\ ", r"[\s_-]*") for x in SEALS) + r")(?![a-z0-9])")
SEAL_ISSUERS = ("bbb.org", "norton.com", "trustedsite.com", "mcafeesecure.com", "trustwave.com", "truste.com",
                "trustarc.com", "trustpilot.com", "sitelock.com", "digicert.com", "sectigo.com", "geotrust.com", "seal.godaddy.com")
LEGAL_ENTITY = re.compile(r"((?:(?:[A-Z][A-Za-z0-9'’-]*|&|and|of)\s){0,5}[A-Z][A-Za-z0-9'’-]*,?\s(?:Inc|LLC|L\.L\.C|Corp|Corporation|Ltd|LP|LLP|PLLC|PC|Co)\.?)(?=[\s,.;)]|$)")
ENTITY_LEAD = {"of", "and", "&", "the", "by", "privacy", "policy", "terms", "copyright", "state", "notice", "operated", "owned", "from", "all", "rights"}
FORMATION = re.compile(r"\ban?\s+(" + "|".join(sorted(set(tables()["states"].values()), key=len, reverse=True)) +
                       r")\s+(?:limited liability company|corporation|LLC|company|limited partnership|benefit corporation)", re.I)
GOV_LAW = re.compile(r"govern(?:ed|s)?\s+by\s+(?:and\s+construed\s+in\s+accordance\s+with\s+)?the\s+laws?\s+of\s+(?:the\s+)?([A-Z][A-Za-z .]{2,40})", re.I)
EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,24}")
PHONE = re.compile(r"(?<![\d-])(?:\+?1[\s.-]?)?\(?([2-9]\d{2})\)?[\s.-]?(\d{3})[\s.-]?(\d{4})(?![\d-])")
ADDRESS = re.compile(r"\b\d{1,6}\s+[A-Za-z0-9.' -]{3,60}?,?\s+(?:[A-Za-z .'-]{2,40},\s*)?([A-Z]{2})\s+(\d{5})(?:-\d{4})?\b")
UPLOAD = re.compile(r"/wp-content/uploads/(20\d{2})/(\d{2})/")
COPYRIGHT = re.compile(r"(?:©|&copy;|\(c\)|copyright)\s*(?:\w+\s+)?((?:19|20)\d{2})(?:\s*[-–]\s*((?:19|20)\d{2}))?", re.I)
SINCE = re.compile(r"\b(?:since|established(?:\s+in)?|est\.?|founded(?:\s+in)?|serving\s+\w+\s+since)\s+((?:18|19|20)\d{2})\b", re.I)
YEARS_EXP = re.compile(r"\b(\d{2,3})\+?\s+years?\s+(?:of\s+)?(?:experience|in\s+business|serving)", re.I)
BIG_COUNT = re.compile(r"\b(\d{1,3}(?:,\d{3})+|\d+(?:\.\d)?\s?[kKmM])\+?\s+(?:happy\s+|satisfied\s+)?(?:customers|clients|students|users|investors|members|traders|orders)\b", re.I)
TRACKING = re.compile(r"\b(G-[A-Z0-9]{8,12}|UA-\d{4,10}-\d{1,4}|GTM-[A-Z0-9]{5,9}|AW-\d{9,11}|ca-pub-\d{10,20})\b")
FBQ = re.compile(r"fbq\(\s*['\"]init['\"]\s*,\s*['\"](\d{10,20})['\"]")
CRYPTO_ADDR = re.compile(r"\b(?:bc1[a-z0-9]{25,60}|[13][a-km-zA-HJ-NP-Z1-9]{25,34}|0x[a-fA-F0-9]{40}|T[A-Za-z1-9]{33})\b")
ROUTING = re.compile(r"\b(?:routing|ABA|RTN)\s*(?:number|no\.?|#)?\s*[:\-–]?\s*(\d{9})\b", re.I)
EIN = re.compile(r"\b(?:EIN|Employer Identification Number|Tax ID|FEIN)\s*(?:number|no\.?|#)?\s*[:\-–]?\s*(\d{2}-\d{7})\b", re.I)
CASHTAG = re.compile(r"(?<![\w$])\$[A-Za-z][A-Za-z0-9_]{2,19}\b")


@dataclass
class Facts:
    reachable: bool
    title: str = ""
    text: str = ""              # visible text of all pages joined
    home_text: str = ""
    lang: str = ""
    meta: Dict[str, str] = field(default_factory=dict)
    generator: str = ""
    links_internal: List[str] = field(default_factory=list)
    links_external: List[str] = field(default_factory=list)
    anchors: List[dict] = field(default_factory=list)       # {href, text, host}
    forms: List[dict] = field(default_factory=list)          # {action, action_host, method, inputs:[...], in_iframe}
    iframes: List[str] = field(default_factory=list)
    images: List[dict] = field(default_factory=list)         # {src, alt, host}
    inline_js: str = ""
    all_js: str = ""
    script_hosts: List[str] = field(default_factory=list)
    emails: List[str] = field(default_factory=list)
    phones: List[str] = field(default_factory=list)
    addresses: List[dict] = field(default_factory=list)     # {text, state, zip}
    legal_names: List[str] = field(default_factory=list)
    formation_state: Optional[str] = None
    governing_law: List[str] = field(default_factory=list)
    copyright_years: List[int] = field(default_factory=list)
    since_years: List[int] = field(default_factory=list)
    upload_months: List[str] = field(default_factory=list)
    sitemap_dates: List[str] = field(default_factory=list)
    post_dates: List[str] = field(default_factory=list)
    socials: Dict[str, str] = field(default_factory=dict)    # platform -> href
    tracking_ids: List[str] = field(default_factory=list)
    processors: List[str] = field(default_factory=list)
    seals: List[dict] = field(default_factory=list)          # {label, linked_to}
    crypto_addresses: List[str] = field(default_factory=list)
    routing_numbers: List[str] = field(default_factory=list)
    eins: List[str] = field(default_factory=list)
    cashtags: List[str] = field(default_factory=list)
    page_count: int = 0
    word_count: int = 0


def _text(soup: BeautifulSoup) -> str:
    for t in soup(["script", "style", "noscript", "template", "svg"]):
        t.decompose()
    return re.sub(r"[ \t]+", " ", soup.get_text("\n", strip=True))


def extract(cap: Capture) -> Facts:
    if not cap.reachable:
        return Facts(reachable=False)
    f = Facts(reachable=True, page_count=len(cap.pages))
    site = parse_host(urlparse(cap.final_url or cap.url).hostname or "").site
    texts, inline_js = [], []
    email_set, phone_set, addr = set(), set(), {}
    for i, (url, html) in enumerate(cap.pages.items()):
        soup = BeautifulSoup(html, "html.parser")
        if i == 0:
            f.title = (soup.title.get_text(" ", strip=True) if soup.title else "")[:300]
            html_tag = soup.find("html")
            f.lang = (html_tag.get("lang") or "").lower() if html_tag else ""
            for m in soup.find_all("meta"):
                k = (m.get("name") or m.get("property") or m.get("http-equiv") or "").lower()
                if k and m.get("content") is not None:
                    f.meta.setdefault(k, m["content"][:500])
            can = soup.find("link", rel=lambda r: r and "canonical" in (r if isinstance(r, list) else [r]))
            if can and can.get("href"):
                f.meta["canonical"] = urljoin(url, can["href"])
            f.generator = f.meta.get("generator", "")
        for s in soup.find_all("script"):
            if s.get("src"):
                f.script_hosts.append(urlparse(urljoin(url, s["src"])).hostname or "")
            elif s.string:
                inline_js.append(s.string[:200_000])
        for a in soup.find_all("a", href=True):
            href = urljoin(url, a["href"].strip())
            low = href.lower()
            label = a.get_text(" ", strip=True)[:120]
            imgs = " ".join((im.get("alt") or "") + " " + (im.get("src") or "") for im in a.find_all("img"))
            if low.startswith("mailto:"):
                email_set.add(low[7:].split("?")[0])
                continue
            if low.startswith("tel:"):
                phone_set.add(re.sub(r"\D", "", low)[-10:])
                continue
            h = (urlparse(href).hostname or "").lower()
            f.anchors.append({"href": href, "text": label, "host": h, "img": imgs[:200]})
            (f.links_internal if parse_host(h).site == site else f.links_external).append(href)
            for sh, name in SOCIAL.items():
                if h == sh or h.endswith("." + sh):
                    f.socials.setdefault(name, href)
        for fm in soup.find_all("form"):
            action = urljoin(url, fm.get("action") or url)
            inputs = [{"type": (i.get("type") or "text").lower(), "name": (i.get("name") or "").lower(), "id": (i.get("id") or "").lower(),
                       "placeholder": (i.get("placeholder") or "").lower(), "autocomplete": (i.get("autocomplete") or "").lower(),
                       "checked": i.has_attr("checked")}
                      for i in fm.find_all(["input", "select", "textarea"])]
            f.forms.append({"action": action, "action_host": (urlparse(action).hostname or "").lower(),
                            "method": (fm.get("method") or "get").lower(), "inputs": inputs, "page": url,
                            "text": fm.get_text(" ", strip=True)[:400].lower()})
        # inputs outside forms (single-page apps)
        loose = [i for i in soup.find_all("input") if not i.find_parent("form")]
        if loose:
            f.forms.append({"action": url, "action_host": parse_host(urlparse(url).hostname or "").host, "method": "js",
                            "inputs": [{"type": (i.get("type") or "text").lower(), "name": (i.get("name") or "").lower(),
                                        "id": (i.get("id") or "").lower(), "placeholder": (i.get("placeholder") or "").lower(),
                                        "autocomplete": (i.get("autocomplete") or "").lower(), "checked": i.has_attr("checked")} for i in loose],
                            "page": url, "text": ""})
        for fr in soup.find_all("iframe", src=True):
            f.iframes.append(urljoin(url, fr["src"]))
        for im in soup.find_all(["img", "source"]):
            src = im.get("src") or im.get("data-src") or (im.get("srcset") or "").split(" ")[0]
            if src:
                full = urljoin(url, src)
                f.images.append({"src": full, "alt": (im.get("alt") or "")[:150], "host": (urlparse(full).hostname or "").lower(),
                                 "linked": (im.find_parent("a") or {}).get("href") if im.find_parent("a") else None})
        for m in UPLOAD.finditer(html):
            f.upload_months.append(f"{m.group(1)}-{m.group(2)}")
        for t in soup.find_all("time", datetime=True):
            f.post_dates.append(t["datetime"][:10])
        for k in ("article:published_time", "og:published_time"):
            mt = soup.find("meta", attrs={"property": k})
            if mt and mt.get("content"):
                f.post_dates.append(mt["content"][:10])
        for ids in TRACKING.findall(html):
            f.tracking_ids.append(ids)
        for m in FBQ.findall(html):
            f.tracking_ids.append(f"fb:{m}")
        t = _text(soup)
        texts.append(t)
        if i == 0:
            f.home_text = t

    f.text = "\n".join(texts)
    f.inline_js = "\n".join(inline_js)
    f.all_js = f.inline_js + "\n" + "\n".join(cap.scripts.values())
    f.word_count = len(f.text.split())
    for e in EMAIL.findall(f.text):
        if not re.search(r"\.(png|jpe?g|gif|webp|svg|css|js)$", e, re.I):
            email_set.add(e.lower())
    f.emails = sorted(email_set)
    for a, b, c in PHONE.findall(f.text):
        phone_set.add(a + b + c)
    f.phones = sorted(p for p in phone_set if len(p) == 10)
    for m in ADDRESS.finditer(f.text):
        st, z = m.group(1), m.group(2)
        if st in tables()["states"]:
            addr.setdefault(m.group(0).strip()[:160], {"text": m.group(0).strip()[:160], "state": st, "zip": z, "zip_state": zip_state(z)})
    f.addresses = list(addr.values())[:8]
    names = set()
    for m in LEGAL_ENTITY.findall(f.text):
        toks = re.sub(r"\s+", " ", m.strip(" ,.")).split(" ")
        while len(toks) > 2 and toks[0].lower() in ENTITY_LEAD:
            toks.pop(0)
        if toks and toks[0].lower() not in ENTITY_LEAD and not re.match(r"(?i)(our|your|a|an|this|any|such)$", toks[0]):
            names.add(" ".join(toks))
    f.legal_names = sorted(names)[:10]
    fm_ = FORMATION.search(f.text)
    f.formation_state = fm_.group(1).title() if fm_ else None
    f.governing_law = sorted({m.strip(" .") for m in GOV_LAW.findall(f.text)})[:5]
    years = set()
    for a, b in COPYRIGHT.findall(f.text):
        for y in (a, b):
            if y and 1990 <= int(y) <= 2100:
                years.add(int(y))
    f.copyright_years = sorted(years)
    f.since_years = sorted({int(y) for y in SINCE.findall(f.text) if 1850 <= int(y) <= 2100})
    if cap.sitemap:
        f.sitemap_dates = sorted(re.findall(r"<lastmod>\s*(\d{4}-\d{2}-\d{2})", cap.sitemap))
    f.processors = sorted({name for key, name in PROCESSORS.items() if key in (cap.home_html + f.all_js + " ".join(f.iframes))})
    for im in f.images:
        if im["src"].startswith("data:"):
            continue
        lab = (im["alt"] + " " + im["src"].rsplit("/", 1)[-1].rsplit(".", 1)[0]).lower()
        m = SEAL_RX.search(lab)
        if m:
            linked = im.get("linked") or ""
            f.seals.append({"label": m.group(1), "linked_to": (urlparse(linked).hostname or "") if linked else ""})
    f.crypto_addresses = sorted(set(CRYPTO_ADDR.findall(f.text)))[:5]
    f.routing_numbers = sorted(set(ROUTING.findall(f.text)))
    f.eins = sorted(set(EIN.findall(f.text)))
    f.cashtags = sorted({c for c in CASHTAG.findall(f.text) if not re.match(r"\$\d", c)})[:5] if re.search(r"cash\s?app", f.text, re.I) else []
    f.tracking_ids = sorted(set(f.tracking_ids))
    f.script_hosts = sorted(set(h for h in f.script_hosts if h))
    return f


def word_shingles(text: str, n: int = 3) -> set:
    w = re.findall(r"[a-z0-9]+", text.lower())
    return {" ".join(w[i:i + n]) for i in range(max(0, len(w) - n + 1))}


def similarity(a: str, b: str) -> float:
    sa, sb = word_shingles(a), word_shingles(b)
    if not sa and not sb:
        return 1.0
    return len(sa & sb) / max(1, len(sa | sb))


def most_common_link_host(f: Facts) -> Optional[str]:
    c = Counter(a["host"] for a in f.anchors if a["host"])
    return c.most_common(1)[0][0] if c else None
