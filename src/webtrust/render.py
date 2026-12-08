"""See the landing page the way a visitor's browser builds it.

Many phishing kits and wallet drainers ship an almost empty HTML file and build the page in
JavaScript, so a plain download sees nothing to judge. When rendering is on (WEBTRUST_RENDER=1,
`webtrust scan --render`, or `pip install "webtrust[render]"` plus the flag), the landing page is
opened in headless Chromium with the same profile as the capture (desktop for the maker, a phone
for the checker), and we keep:

* the HTML after scripts ran (used in place of the download when it shows more of the page);
* every request the page made while loading: host, method, type, and whether it carried data.

Safety: every request is checked against the same public-address rule as the plain client, so a
scan can't be pointed at a private network; downloads, media and fonts are refused; pages get a
hard time limit. Each worker thread keeps its own browser (Playwright's sync API is per-thread).
"""
from __future__ import annotations

import os
import re
import threading
from functools import lru_cache
from typing import Optional
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from .net import PROFILES, BlockedHost, check_public

TIMEOUT_MS = int(os.environ.get("WEBTRUST_RENDER_TIMEOUT_MS", "15000"))
SETTLE_MS = 2500
_local = threading.local()
_slots = threading.Semaphore(int(os.environ.get("WEBTRUST_RENDER_SLOTS", "6")))


def words(html: str) -> int:
    soup = BeautifulSoup(html or "", "html.parser")
    for t in soup(["script", "style", "noscript", "template"]):
        t.decompose()
    return len(soup.get_text(" ", strip=True).split())


@lru_cache(maxsize=4096)
def _public(host: str) -> bool:
    if os.environ.get("WEBTRUST_RENDER_ALLOW_PRIVATE") == "1":   # tests only: lets the suite render a local page
        return True
    try:
        check_public(host)
        return True
    except (BlockedHost, ConnectionError, OSError):
        return False


def _browser():
    b = getattr(_local, "browser", None)
    if b is None or not b.is_connected():
        from playwright.sync_api import sync_playwright
        _local.pw = sync_playwright().start()
        _local.browser = _local.pw.chromium.launch(args=["--disable-dev-shm-usage", "--no-sandbox"])
    return _local.browser


def render_page(url: str, profile: str = "desktop", static_html: str = "") -> Optional[dict]:
    """Open the page in headless Chromium. Returns None when Playwright isn't installed."""
    try:
        import playwright  # noqa: F401
    except ImportError:
        return None
    hdr = PROFILES.get(profile, PROFILES["desktop"])
    mobile = profile == "mobile"
    requests, blocked = [], []
    with _slots:
        browser = _browser()
        ctx = browser.new_context(
            user_agent=hdr["User-Agent"], locale="en-US", accept_downloads=False, java_script_enabled=True,
            viewport={"width": 390, "height": 844} if mobile else {"width": 1366, "height": 900},
            is_mobile=mobile, has_touch=mobile, ignore_https_errors=False,
            extra_http_headers={k: v for k, v in hdr.items() if k in ("Accept-Language", "Referer")})
        try:
            def route(r):
                req = r.request
                host = urlparse(req.url).hostname or ""
                if req.url.startswith(("data:", "blob:")):
                    return r.continue_()
                if req.resource_type in ("media", "font") or not _public(host):
                    blocked.append(host)
                    return r.abort()
                return r.continue_()

            page = ctx.new_page()
            page.route("**/*", route)
            page.on("request", lambda q: requests.append({
                "host": urlparse(q.url).hostname or "", "path": urlparse(q.url).path[:120], "method": q.method,
                "type": q.resource_type, "data": bool(q.post_data)}) if len(requests) < 400 else None)
            dialogs = []
            page.on("dialog", lambda d: (dialogs.append(d.type), d.dismiss()))
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=TIMEOUT_MS)
                page.wait_for_timeout(SETTLE_MS)
            except Exception as exc:  # a slow page still gives us what loaded so far
                if not requests:
                    return {"error": f"{exc.__class__.__name__}: {str(exc)[:160]}", "use": False}
            html = page.content()
            final = page.url
        finally:
            ctx.close()
    sw, rw = words(static_html), words(html)
    return {
        "html": html, "final_url": final, "static_words": sw, "rendered_words": rw,
        # Use the rendered page when scripts added real content the download didn't have.
        "use": rw >= max(40, 2 * sw) and urlparse(final).hostname == urlparse(url).hostname,
        "requests": requests, "blocked": sorted(set(blocked))[:20], "dialogs": dialogs[:10],
    }


RUNTIME_EXFIL = re.compile(r"(^|\.)(api\.telegram\.org|discord(app)?\.com|hooks\.slack\.com|webhook\.site|"
                           r"requestcatcher\.com|pipedream\.net|ngrok(-free)?\.(io|app)|ntfy\.sh)$", re.I)
IP_LOOKUP = re.compile(r"(^|\.)(ipapi\.co|ip-api\.com|ipinfo\.io|api\.ipify\.org|ipwho\.is|geojs\.io|ipgeolocation\.io|"
                       r"freeipapi\.com|extreme-ip-lookup\.com|db-ip\.com|ip\.sb|ipapi\.is|ipregistry\.co)$", re.I)
WALLET_INFRA = re.compile(r"(^|\.)(walletconnect\.(com|org)|web3modal\.(com|org)|reown\.com|infura\.io|alchemy\.com|"
                          r"rpc\.ankr\.com|cloudflare-eth\.com|mainnet\.helius-rpc\.com|api\.mainnet-beta\.solana\.com|"
                          r"trongrid\.io)$", re.I)
