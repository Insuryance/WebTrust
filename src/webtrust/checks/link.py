"""The link itself, and what the landing page does once a browser runs it.

Added 2026-12-09. The three holdout runs of 2026-12-07 missed 121 fakes. Two patterns stood out:

* pages planted deep inside old, real websites (`/wp-admin/user/hno/...`, `/ary.php`), where the
  domain's age made the page look trustworthy;
* pages built entirely in JavaScript, which a plain download sees as nearly empty.

The U-U checks read the link and compare the landing page with the site's own homepage. The U-J
checks need the rendered view (render.py) and are skipped when rendering is off.
"""
from __future__ import annotations

import base64
import ipaddress
import re
from typing import Optional
from urllib.parse import parse_qsl, unquote, urljoin, urlparse

from bs4 import BeautifulSoup

from ..domains import brand_owning, parse_host, site_name
from ..extract import similarity
from .base import GATE, Ctx, check, clear, hit
from .impersonation import _allowed, brand_intent, crp

SYSTEM_DIRS = re.compile(r"/(?:wp-admin|wp-includes|wp-content|vendor|cgi-bin|\.well-known|node_modules|uploads?|"
                         r"images?|img|tmp|temp|cache|plugins|themes|css|js)/", re.I)
ADMIN_LOGIN = re.compile(r"^/(?:wp-login\.php|wp-admin/?(?:index\.php)?)$", re.I)
SIGNIN_WORDS = ("login", "logon", "signin", "sign-in", "webmail", "oauth", "auth", "verify", "verification", "secure",
                "account", "wallet", "recover", "unlock", "billing", "update", "support", "helpdesk", "validate")
KIT_FILE = re.compile(r"/(?:auth|login|signin|logon|verify|verification|validate|update|confirm|next|post|process|secure|"
                      r"account|billing|payment|submit|index\d|mail|owa|office|onedrive|sharepoint|docusign|dhl|fedex|usps|"
                      r"[a-z]{2,4})\.(?:php|asp|aspx)$", re.I)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
REDIRECT_KEYS = {"url", "redirect", "redirect_uri", "redirect_url", "next", "return", "returnurl", "return_to", "goto",
                 "dest", "destination", "target", "continue", "r", "u", "link"}


def _link(c: Ctx):
    return urlparse(c.cap.url)


def _landing(c: Ctx):
    return urlparse(c.cap.final_url or c.cap.url)


def _b64_emails(s: str):
    out = []
    for tok in re.findall(r"[A-Za-z0-9+/_-]{12,}={0,2}", s):
        t = tok.replace("-", "+").replace("_", "/")
        try:
            dec = base64.b64decode(t + "=" * (-len(t) % 4), validate=False).decode("utf-8", "ignore")
        except (ValueError, UnicodeDecodeError):
            continue
        if EMAIL.search(dec):
            out.append(EMAIL.search(dec).group(0))
    return out


def planted(c: Ctx) -> Optional[dict]:
    """Compare a deep landing page with the site's own homepage. None when there is nothing to compare."""
    if not c.cap.root_html or not c.f.reachable:
        return None
    landing = _landing(c)
    first = landing.path.strip("/").split("/")[0].lower()
    soup = BeautifulSoup(c.cap.root_html, "html.parser")
    root_title = (soup.title.get_text(" ", strip=True) if soup.title else "")[:200]
    hrefs = [urlparse(urljoin(c.cap.root_url or "", a["href"])) for a in soup.find_all("a", href=True)]
    linked = not first or any(h.path.strip("/").split("/")[0].lower() == first for h in hrefs
                              if (h.hostname or "") in ("", landing.hostname))
    for t in soup(["script", "style", "noscript"]):
        t.decompose()
    sim = similarity(c.f.home_text, soup.get_text(" ", strip=True))
    return {"linked": linked, "similarity": sim, "root_title": root_title, "secrets": crp(c),
            "brand": None if _allowed(c) else brand_intent(c)}


def is_planted(c: Ctx) -> bool:
    p = planted(c)
    return bool(p and not p["linked"] and p["similarity"] < 0.15 and (p["secrets"] or p["brand"]))


def borrows_age(c: Ctx) -> bool:
    """A deep page that collects secrets from a system folder, or that the homepage never links to."""
    if not c.f.reachable:
        return False
    path = _landing(c).path
    in_system = bool(SYSTEM_DIRS.search(path if path.endswith("/") else path + "/")) and not ADMIN_LOGIN.search(path)
    return is_planted(c) or (in_system and bool(crp(c)))


# ---------------------------------------------------------------- the link

@check("U-U01", "protocol")
def ip_host(c: Ctx):
    h = _link(c).hostname or ""
    try:
        ipaddress.ip_address(h.strip("[]"))
    except ValueError:
        return clear()
    return hit(3, f"the link goes to a bare IP address ({h}), not a name")


@check("U-U02", "protocol")
def userinfo(c: Ctx):
    p = _link(c)
    if p.username is None and "@" not in p.netloc:
        return clear()
    shown = p.netloc.split("@")[0]
    return hit(GATE, f"the link starts with '{shown}@', which hides the real destination {p.hostname}")


@check("U-U03", "protocol")
def odd_port(c: Ctx):
    p = _link(c)
    try:
        port = p.port
    except ValueError:
        return hit(2, "the link has a malformed port")
    if port in (None, 80, 443):
        return clear()
    return hit(2, f"the link uses port {port}")


@check("U-U04")
def system_folder(c: Ctx):
    path = _landing(c).path
    if ADMIN_LOGIN.search(path) or not SYSTEM_DIRS.search(path + ("/" if not path.endswith("/") else "")):
        return clear()
    if crp(c) or c.f.forms:
        return hit(3, f"a page with a form inside a system or upload folder: {path[:80]}")
    return hit(1, f"the page sits inside a system or upload folder: {path[:80]}")


@check("U-U05", "protocol")
def email_in_link(c: Ctx):
    p = _link(c)
    blob = unquote(p.query + " " + p.fragment + " " + p.path)
    found = EMAIL.findall(blob) or _b64_emails(p.query + " " + p.fragment + " " + p.path) or \
        [v for k, v in parse_qsl(p.query) if k.lower() in ("email", "e", "mail", "user", "login", "username", "u") and "@" in v]
    if not found:
        return clear()
    return hit(3, f"the link carries an email address ({found[0][:3]}…), so the page knows who clicked")


@check("U-U06", "protocol")
def signin_subdomain(c: Ctx):
    h = parse_host(_link(c).hostname or "")
    if brand_owning(h.registrable) or h.site in c.allowlist or h.registrable in c.allowlist:
        return clear()
    sub = h.host[: -len(h.registrable)].rstrip(".") if h.registrable and h.host.endswith(h.registrable) else ""
    if h.shared_platform:
        sub = site_name(h)
    words = [w for w in SIGNIN_WORDS if re.search(rf"(?:^|[.\-_0-9]){re.escape(w)}(?:$|[.\-_0-9])", sub.lower())]
    if not words:
        return clear()
    return hit(2, f"sign-in words in the host name: {', '.join(words[:3])} on {h.registrable}")


@check("U-U07")
def planted_page(c: Ctx):
    p = planted(c)
    if p is None:
        return None
    if p["linked"] or p["similarity"] >= 0.15:
        return clear()
    if p["brand"]:
        b = p["brand"][0]
        return hit(GATE, f"the page poses as {b['name']} but the site's own homepage (\"{p['root_title'][:60]}\") "
                         "doesn't link to it")
    if p["secrets"]:
        return hit(3, f"the page collects {', '.join(p['secrets'])} but the site's homepage doesn't link to it")
    return clear()


@check("U-U08")
def kit_filename(c: Ctx):
    path = _landing(c).path
    if not KIT_FILE.search(path) or ADMIN_LOGIN.search(path):
        return clear()
    return hit(1, f"script-style page name: {path.rsplit('/', 1)[-1][:40]}")


@check("U-U09", "protocol")
def random_token(c: Ctx):
    p = _link(c)
    parts = re.split(r"[/?&=#]", p.path + "?" + p.query + "#" + p.fragment)
    tok = [x for x in parts if len(x) >= 16 and re.fullmatch(r"[A-Za-z0-9_-]+", x) and re.search(r"\d", x) and re.search(r"[a-z]", x, re.I)
           and not re.fullmatch(r"[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}", x, re.I)]
    if not tok:
        return clear()
    return hit(1, f"the link carries a one-off token ({tok[0][:10]}…)")


@check("U-U10", "protocol")
def redirect_param(c: Ctx):
    p = _link(c)
    for k, v in parse_qsl(p.query, keep_blank_values=True):
        if k.lower() in REDIRECT_KEYS and v.lower().startswith(("http://", "https://", "//")):
            th = urlparse(v if "://" in v else "https:" + v).hostname or ""
            if th and parse_host(th).registrable != parse_host(p.hostname or "").registrable:
                return hit(1, f"the link forwards to another site: {th}")
    return clear()


# ---------------------------------------------------------------- what the page does in a browser

def _rendered(c: Ctx):
    r = c.cap.rendered
    return r if r and "requests" in r else None


@check("U-J01")
def script_built(c: Ctx):
    r = _rendered(c)
    if r is None:
        return None
    if r["static_words"] < 40 and r["rendered_words"] >= max(40, 3 * r["static_words"]):
        return hit(1, f"the page is built by script: {r['static_words']} words in the download, {r['rendered_words']} in a browser")
    return clear()


@check("U-J02")
def runtime_exfil(c: Ctx):
    from ..render import RUNTIME_EXFIL
    r = _rendered(c)
    if r is None:
        return None
    hits = sorted({q["host"] for q in r["requests"] if RUNTIME_EXFIL.search(q["host"])})
    if hits:
        return hit(GATE, f"while loading, the page contacts {', '.join(hits[:2])}, a channel kits use to send stolen data")
    return clear()


@check("U-J03")
def ip_lookup(c: Ctx):
    from ..render import IP_LOOKUP
    r = _rendered(c)
    if r is None:
        return None
    hits = sorted({q["host"] for q in r["requests"] if IP_LOOKUP.search(q["host"])})
    if hits:
        return hit(2, f"the page looks up the visitor's IP location ({hits[0]})")
    return clear()


@check("U-J04")
def wallet_infra(c: Ctx):
    from ..render import WALLET_INFRA
    r = _rendered(c)
    if r is None:
        return None
    hits = sorted({q["host"] for q in r["requests"] if WALLET_INFRA.search(q["host"])})
    if not hits:
        return clear()
    if c.young() or c.host.shared_platform or c.f.page_count <= 1:
        return hit(3, f"a new or single-page site that connects to crypto-wallet services on load ({hits[0]})")
    return hit(1, f"connects to crypto-wallet services on load ({hits[0]})")


@check("U-J05")
def popups(c: Ctx):
    r = _rendered(c)
    if r is None:
        return None
    d = r.get("dialogs") or []
    if d:
        return hit(2, f"the page opens {len(d)} pop-up dialog(s) as soon as it loads")
    return clear()


@check("U-B19")
def anti_devtools(c: Ctx):
    js = c.f.all_js
    signs = []
    if re.search(r"disable-devtool|devtools-detect|devtoolsDetector|isDevToolsOpen", js, re.I):
        signs.append("a devtools-detection library")
    if re.search(r"set(?:Interval|Timeout)\s*\(\s*(?:function\s*\(\)\s*\{|\(\)\s*=>\s*\{?)\s*debugger", js):
        signs.append("a debugger trap")
    if re.search(r"keyCode\s*==+\s*123|key\s*===?\s*['\"]F12['\"]", js) and re.search(r"preventDefault", js):
        signs.append("F12 blocked")
    if signs:
        return hit(2, "the page tries to stop inspection: " + ", ".join(signs))
    return clear()
