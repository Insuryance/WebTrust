"""Evidence capture: everything a scan looks at, collected once and hashed.

The maker and the checker each build their own Capture from scratch (different profile,
different time), which is what makes the maker-checker comparison independent.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from .domains import Host, parse_host
from .net import BlockedHost, LiveClient

ACCEPT_ANY = "*/*"

KEY_PAGE = re.compile(r"about|contact|team|terms|privacy|legal|refund|return|shipping|faq|company|who-we-are|"
                      r"our-story|disclosure|licen[cs]e|imprint|leadership|pricing|fees|careers|support", re.I)


def normalize_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        raise ValueError("empty URL")
    if "://" not in url:
        url = "https://" + url
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ValueError(f"not a web URL: {url}")
    return url


def sha(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8", "replace")).hexdigest()[:16]


@dataclass
class Capture:
    url: str
    profile: str
    host: Host
    captured_at: str
    status: Optional[int] = None
    final_url: Optional[str] = None
    headers: Dict[str, str] = field(default_factory=dict)
    redirects: List[str] = field(default_factory=list)
    pages: Dict[str, str] = field(default_factory=dict)      # url -> html, homepage first
    scripts: Dict[str, str] = field(default_factory=dict)    # external script url -> source
    robots: Optional[str] = None
    sitemap: Optional[str] = None
    rdap: Optional[dict] = None
    dns: Dict[str, Optional[list]] = field(default_factory=dict)
    tls: Optional[dict] = None
    lookups: Dict[str, object] = field(default_factory=dict)  # optional public lookups (wayback, crt.sh)
    errors: List[str] = field(default_factory=list)
    root_url: Optional[str] = None      # the site's own homepage, fetched when the link points deeper
    root_html: Optional[str] = None
    rendered: Optional[dict] = None     # headless-browser view of the landing page (render.py)
    icon: Optional[dict] = None         # the page's favicon as perceptual hashes (visual.py)

    @property
    def reachable(self) -> bool:
        return bool(self.pages)

    @property
    def home_html(self) -> str:
        return next(iter(self.pages.values()), "")

    def evidence(self) -> Dict[str, str]:
        """Content hashes of every evidence item, so a reason can cite exactly what it saw."""
        ev = {f"page:{u}": sha(h) for u, h in self.pages.items()}
        ev.update({f"script:{u}": sha(s) for u, s in self.scripts.items()})
        if self.root_html is not None:
            ev[f"root:{self.root_url}"] = sha(self.root_html)
        if self.rendered:
            ev["rendered"] = sha(self.rendered.get("html", "") + json.dumps(self.rendered.get("requests", [])))
        if self.rdap is not None:
            ev["rdap"] = sha(json.dumps(self.rdap, sort_keys=True))
        for k, v in self.dns.items():
            ev[f"dns:{k}"] = sha(json.dumps(v))
        if self.tls is not None:
            ev["tls"] = sha(json.dumps(self.tls, sort_keys=True))
        if self.redirects:
            ev["redirects"] = sha(" > ".join(self.redirects))
        return ev

    def summary(self) -> dict:
        return {"profile": self.profile, "captured_at": self.captured_at, "status": self.status,
                "final_url": self.final_url, "redirects": self.redirects, "pages": list(self.pages),
                "scripts": list(self.scripts), "rdap": self.rdap, "dns": self.dns, "tls": self.tls,
                "lookups": self.lookups, "errors": self.errors, "root_url": self.root_url,
                "rendered": {k: v for k, v in (self.rendered or {}).items() if k != "html"} or None,
                "icon": self.icon,
                "evidence": self.evidence()}


# ---------------------------------------------------------------- RDAP

PRIVACY = ("redacted", "privacy", "proxy", "withheld", "data protected", "not disclosed", "gdpr", "domains by proxy")


def _walk(entities):
    for e in entities or []:
        yield e
        yield from _walk(e.get("entities"))


def _vcard(e: dict) -> Optional[str]:
    v = e.get("vcardArray")
    if isinstance(v, list) and len(v) == 2:
        for item in v[1]:
            if isinstance(item, list) and item and item[0] in ("fn", "org") and len(item) >= 4 and item[3]:
                return str(item[3])
    return None


def parse_rdap(text: str) -> Optional[dict]:
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(data, dict) or data.get("errorCode"):
        return None
    ev = {}
    for e in data.get("events", []):
        if isinstance(e, dict) and e.get("eventAction") and e.get("eventDate"):
            ev.setdefault(e["eventAction"], e["eventDate"][:10])
    registrar, privacy, registrant = None, False, None
    for ent in _walk(data.get("entities")):
        roles = ent.get("roles", [])
        if "registrar" in roles and not registrar:
            registrar = _vcard(ent)
        if "registrant" in roles:
            blob = json.dumps(ent).lower()
            privacy = privacy or any(h in blob for h in PRIVACY)
            registrant = registrant or _vcard(ent)
    if registrant is None:
        privacy = True
    return {"created": ev.get("registration"), "expires": ev.get("expiration"), "changed": ev.get("last changed"),
            "transferred": ev.get("transfer"), "registrar": registrar, "registrant": registrant,
            "privacy": privacy, "status": [s.lower() for s in data.get("status", [])]}


# ---------------------------------------------------------------- capture

def _links(html: str, base: str, site: str, limit: int) -> List[str]:
    soup = BeautifulSoup(html, "html.parser")
    out, seen = [], {base.rstrip("/")}
    for a in soup.find_all("a", href=True):
        u = urljoin(base, a["href"]).split("#")[0]
        p = urlparse(u)
        if p.scheme not in ("http", "https") or parse_host(p.hostname or "").site != site:
            continue
        if not KEY_PAGE.search(p.path) or u.rstrip("/") in seen:
            continue
        seen.add(u.rstrip("/"))
        out.append(u)
        if len(out) >= limit:
            break
    return out


def _script_srcs(html: str, base: str) -> List[str]:
    soup = BeautifulSoup(html, "html.parser")
    return [urljoin(base, s["src"]) for s in soup.find_all("script", src=True)]


SKIP_SCRIPT = re.compile(r"googletagmanager|google-analytics|gstatic|jquery|bootstrap|cloudflare|recaptcha|"
                         r"facebook\.net|hotjar|clarity\.ms|cdn\.shopify|wp-includes|wp-content/plugins/elementor", re.I)


def _site_sources(cap, client, profile, home, host, max_pages, max_scripts, render, safe, pool):
    final_site = parse_host(urlparse(home.url).hostname or "").site
    origin = f"{urlparse(home.url).scheme}://{urlparse(home.url).netloc}"
    landing = urlparse(home.url)
    links = _links(home.text, home.url, final_site, max(0, max_pages - 1))
    srcs = [x for x in _script_srcs(home.text, home.url) if not SKIP_SCRIPT.search(x)][:max_scripts]
    f_pages = [pool.submit(safe, f"page {link}", client.get, link, profile) for link in links]
    f_scripts = [(x, pool.submit(safe, f"script {x}", client.get, x, profile, "*/*", 400_000)) for x in srcs]
    # A link deep into a site may be a page planted on someone else's server: keep the real homepage to compare.
    f_root = pool.submit(safe, "root", client.get, origin + "/", profile) if (landing.path.strip("/") or landing.query) else None
    f_robots = pool.submit(safe, "robots", client.get, origin + "/robots.txt", profile, "text/plain", 100_000)
    f_sitemap = pool.submit(safe, "sitemap", client.get, origin + "/sitemap.xml", profile, "application/xml", 300_000)
    f_icon = None
    if profile != "crawler":
        # The favicon, and whether it is a watched brand's icon (fetched live from the brand's own site).
        from . import visual
        f_icon = pool.submit(safe, "icon", visual.fetch_icon, client, home.text, home.url, profile)
    f_render = None
    if render and profile != "crawler":
        from .render import render_page
        f_render = pool.submit(safe, "render", render_page, home.url, profile, home.text)

    for f in f_pages:                       # keep link order so results don't depend on timing
        r = f.result()
        if r is not None and r.ok and r.text.strip():
            cap.pages.setdefault(r.url, r.text)
    for x, f in f_scripts:
        r = f.result()
        if r is not None and r.ok:
            cap.scripts[x] = r.text
    if f_root is not None:
        r = f_root.result()
        if r is not None and r.ok and r.text.strip():
            cap.root_url, cap.root_html = r.url, r.text
    r = f_robots.result()
    if r is not None and r.status == 200 and "<html" not in r.text[:500].lower():
        cap.robots = r.text
    r = f_sitemap.result()
    if r is not None and r.status == 200 and ("<urlset" in r.text[:3000] or "<sitemapindex" in r.text[:3000]):
        cap.sitemap = r.text
    if f_icon is not None:
        from . import visual
        from .domains import brand_owning
        cap.icon = f_icon.result()
        if cap.icon and not brand_owning(host.registrable):
            refs = safe("brand icons", visual.references, client) or {}
            cap.lookups["icon_match"] = visual.match(cap.icon, refs)
    if f_render is not None:
        cap.rendered = f_render.result()
        if cap.rendered and cap.rendered.get("use"):
            cap.pages[home.url] = cap.rendered["html"]   # the page as a visitor's browser builds it


def _kit_probe(cap, client, profile, url, safe):
    # kitphishr-style: walk up the path looking for open listings or zipped kits left on the server
    found = []
    path = urlparse(url).path
    parts = [x for x in path.split("/") if x]
    if parts and "." in parts[-1]:
        parts = parts[:-1]
    origin = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
    for depth in range(len(parts), 0, -1)[:2]:
        d = origin + "/" + "/".join(parts[:depth])
        r = safe("probe", client.get, d + "/", profile, ACCEPT_ANY, 60_000)
        if r is not None and r.status == 200 and re.search(r"<title>\s*Index of /", r.text, re.I):
            zips = re.findall(r'href="([^"]+\.(?:zip|rar|7z|tar\.gz))"', r.text, re.I)
            found.append(d + "/" + (zips[0] if zips else ""))
        r = safe("probe", client.get, d + ".zip", profile, ACCEPT_ANY, 4_000)
        if r is not None and r.status == 200 and "zip" in r.headers.get("content-type", ""):
            found.append(d + ".zip")
    cap.lookups["kit_probe"] = found


def _protocols(cap, client, profile, url, host, safe, pool):
    reg = host.registrable
    queries = (("mx", reg, "MX"), ("txt", reg, "TXT"), ("dmarc", f"_dmarc.{reg}", "TXT"),
               ("caa", reg, "CAA"), ("ds", reg, "DS"), ("ns", reg, "NS"),
               ("wildcard", f"wt-{secrets.token_hex(4)}.{reg}", "A"))
    # DNS and TLS run on their own small pool: the shared one may be busy with this function itself.
    with ThreadPoolExecutor(4) as local:
        f_dns = {key: local.submit(safe, f"dns {key}", client.dns, name, rtype) for key, name, rtype in queries}
        f_tls = None
        if cap.pages and (cap.final_url or url).startswith("https"):
            f_tls = local.submit(safe, "tls", client.tls, urlparse(cap.final_url or url).hostname)
        from .rdap import fetch as rdap_fetch
        raw = safe("rdap", rdap_fetch, reg, client, profile)
        cap.rdap = parse_rdap(raw) if raw else None
        if (cap.rdap is None or not cap.rdap.get("created")) and not getattr(client, "offline", False):
            from .whois import lookup as whois_lookup
            cap.rdap = safe("whois", whois_lookup, reg) or cap.rdap
        for key, f in f_dns.items():
            cap.dns[key] = f.result()
        if f_tls is not None:
            cap.tls = f_tls.result()
        elif cap.status == -1:
            cap.tls = {"error": "certificate failed verification"}
    # Companies often receive mail on a sibling domain (site on brand.ai, mail at brandai.com).
    # Look up MX for up to two other email domains the pages publish.
    if cap.dns.get("mx") == []:
        others = []
        for html in list(cap.pages.values()):
            for d in re.findall(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)", html):
                d = d.lower().rstrip(".")
                if parse_host(d).registrable not in (reg, "") and "." in d:
                    others.append(parse_host(d).registrable)
        cap.dns["mx_other"] = {d: safe(f"dns mx {d}", client.dns, d, "MX") for d in list(dict.fromkeys(others))[:2]}


def capture(url: str, client=None, profile: str = "desktop", max_pages: int = 4, max_scripts: int = 5,
            protocols: bool = True, lookups: bool = False, probes: bool = True, render: Optional[bool] = None) -> Capture:
    if render is None:
        render = os.environ.get("WEBTRUST_RENDER", "") not in ("", "0", "false")
    client = client or LiveClient()
    url = normalize_url(url)
    host = parse_host(urlparse(url).hostname or "")
    cap = Capture(url=url, profile=profile, host=host, captured_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))

    def safe(label, fn, *a, **k):
        try:
            return fn(*a, **k)
        except BlockedHost as exc:
            cap.errors.append(f"blocked: {exc}")
        except Exception as exc:  # a failing source never breaks a scan
            cap.errors.append(f"{label}: {exc.__class__.__name__}: {exc}")
        return None

    home = safe("homepage", client.get, url, profile)
    blocked = any(e.startswith("blocked") for e in cap.errors)
    # Everything after the landing page is fetched in parallel: pages, scripts, the site root, the
    # icon, robots/sitemap, the kit probe, registration, DNS and TLS. Sequential fetching made a scan
    # take ~90 s in December; each source is still wrapped in safe() so one failure is just a note.
    pool = ThreadPoolExecutor(int(os.environ.get("WEBTRUST_FETCH_THREADS", "6")))
    try:
        if home is not None:
            cap.status, cap.final_url, cap.headers, cap.redirects = home.status, home.url, home.headers, home.redirects
            if home.status == -1:
                cap.errors.append(home.headers.get("x-webtrust-error", "tls error"))
            elif home.ok and home.text.strip():
                cap.pages[home.url] = home.text
                _site_sources(cap, client, profile, home, host, max_pages, max_scripts, render, safe, pool)
            else:
                cap.errors.append(f"homepage returned HTTP {home.status}")
        elif not blocked:
            cap.errors.append("homepage did not load")

        jobs = []
        if probes and cap.pages and not blocked:
            jobs.append(pool.submit(_kit_probe, cap, client, profile, url, safe))
        if protocols and not blocked:
            jobs.append(pool.submit(_protocols, cap, client, profile, url, host, safe, pool))
        for j in jobs:
            j.result()
    finally:
        pool.shutdown(wait=True)

    if lookups and not blocked:
        reg = host.registrable
        r = safe("wayback", client.get, f"https://web.archive.org/cdx/search/cdx?url={reg}&output=json&limit=1&fl=timestamp,original",
                 profile, "application/json", 50_000)
        if r is not None and r.status == 200:
            try:
                rows = json.loads(r.text or "[]")
                cap.lookups["wayback_first"] = rows[1][0][:8] if len(rows) > 1 else ""
            except (json.JSONDecodeError, IndexError):
                pass
        r = safe("crt.sh", client.get, f"https://crt.sh/?q={reg}&output=json&exclude=expired", profile, "application/json", 3_000_000)
        if r is not None and r.status == 200:
            try:
                certs = json.loads(r.text or "[]")
                dates = sorted(c.get("not_before", "")[:10] for c in certs if c.get("not_before"))
                cap.lookups["crt_first"] = dates[0] if dates else ""
            except json.JSONDecodeError:
                pass
    return cap
