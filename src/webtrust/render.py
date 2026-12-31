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
SLOTS = int(os.environ.get("WEBTRUST_RENDER_SLOTS", "6"))
# Render only where it can change the answer: thin pages, or pages about signing in, wallets or claims.
WORTH_IT = re.compile(r"wallet|connect|claim|airdrop|verify|sign.?in|log.?in|password|seed|recovery|"
                      r"invoice|document|payment|account|suspend|unlock|reward|vote|proposal", re.I)


def words(html: str) -> int:
    soup = BeautifulSoup(html or "", "html.parser")
    for t in soup(["script", "style", "noscript", "template"]):
        t.decompose()
    return len(soup.get_text(" ", strip=True).split())


def worth_rendering(static_html: str) -> bool:
    return words(static_html) < 150 or bool(WORTH_IT.search(static_html[:300_000]))


@lru_cache(maxsize=4096)
def _public(host: str) -> bool:
    if os.environ.get("WEBTRUST_RENDER_ALLOW_PRIVATE") == "1":   # tests only: lets the suite render a local page
        return True
    try:
        check_public(host)
        return True
    except (BlockedHost, ConnectionError, OSError):
        return False


class _Service:
    """One Chromium for the whole process, driven from one asyncio thread; any thread can submit."""

    def __init__(self):
        import asyncio
        self.loop = asyncio.new_event_loop()
        self.ready = threading.Event()
        self.error = None
        threading.Thread(target=self._run, daemon=True, name="webtrust-render").start()
        self.ready.wait(60)
        if self.error:
            raise self.error

    def _run(self):
        import asyncio
        asyncio.set_event_loop(self.loop)
        try:
            from playwright.async_api import async_playwright
            self.pw = self.loop.run_until_complete(async_playwright().start())
            self.browser = self.loop.run_until_complete(
                self.pw.chromium.launch(args=["--disable-dev-shm-usage", "--no-sandbox", "--disable-gpu"]))
            self.sem = asyncio.Semaphore(SLOTS)
        except Exception as exc:  # noqa: BLE001
            self.error = exc
            self.ready.set()
            return
        self.ready.set()
        self.loop.run_forever()

    def render(self, url, profile, timeout):
        import asyncio
        fut = asyncio.run_coroutine_threadsafe(self._render(url, profile), self.loop)
        try:
            return fut.result(timeout=timeout)
        except BaseException:
            fut.cancel()        # frees the browser slot; the coroutine's finally closes its context
            raise

    async def _render(self, url, profile):
        hdr = PROFILES.get(profile, PROFILES["desktop"])
        mobile = profile == "mobile"
        requests, blocked, dialogs = [], [], []
        async with self.sem:
            ctx = await self.browser.new_context(
                user_agent=hdr["User-Agent"], locale="en-US", accept_downloads=False,
                viewport={"width": 390, "height": 844} if mobile else {"width": 1366, "height": 900},
                is_mobile=mobile, has_touch=mobile,
                extra_http_headers={k: v for k, v in hdr.items() if k in ("Accept-Language", "Referer")})
            try:
                async def route(r):
                    req = r.request
                    if req.url.startswith(("data:", "blob:")):
                        return await r.continue_()
                    host = urlparse(req.url).hostname or ""
                    if req.resource_type in ("media", "font") or not _public(host):
                        blocked.append(host)
                        return await r.abort()
                    return await r.continue_()

                def on_request(q):
                    if len(requests) < 400:
                        u = urlparse(q.url)
                        requests.append({"host": u.hostname or "", "path": u.path[:120], "method": q.method,
                                         "type": q.resource_type, "data": bool(q.post_data)})

                async def on_dialog(d):
                    dialogs.append(d.type)
                    await d.dismiss()

                page = await ctx.new_page()
                await page.route("**/*", route)
                page.on("request", on_request)
                page.on("dialog", on_dialog)
                try:
                    await page.goto(url, wait_until="domcontentloaded", timeout=TIMEOUT_MS)
                    await page.wait_for_timeout(SETTLE_MS)
                except Exception as exc:  # a slow page still gives us what loaded so far
                    if not requests:
                        return {"error": f"{exc.__class__.__name__}: {str(exc)[:160]}", "use": False}
                html = await page.content()
                final = page.url
            finally:
                await ctx.close()
        return {"html": html, "final_url": final, "requests": requests, "blocked": sorted(set(blocked))[:20],
                "dialogs": dialogs[:10]}


_service = None
_service_lock = threading.Lock()


def _get_service():
    global _service
    with _service_lock:
        if _service is None:
            _service = _Service()
        return _service


def render_page(url: str, profile: str = "desktop", static_html: str = "", force: bool = False) -> Optional[dict]:
    """Open the page in headless Chromium. None when Playwright isn't installed or the page isn't worth it."""
    try:
        import playwright  # noqa: F401
    except ImportError:
        return None
    if not force and not worth_rendering(static_html):
        return None
    out = _get_service().render(url, profile, timeout=TIMEOUT_MS / 1000 + SETTLE_MS / 1000 + 30)
    if "html" not in out:
        return out
    sw, rw = words(static_html), words(out["html"])
    out.update({"static_words": sw, "rendered_words": rw,
                # Use the rendered page when scripts added real content the download didn't have.
                "use": rw >= max(40, 2 * sw) and urlparse(out["final_url"]).hostname == urlparse(url).hostname})
    return out


RUNTIME_EXFIL = re.compile(r"(^|\.)(api\.telegram\.org|discord(app)?\.com|hooks\.slack\.com|webhook\.site|"
                           r"requestcatcher\.com|pipedream\.net|ngrok(-free)?\.(io|app)|ntfy\.sh)$", re.I)
IP_LOOKUP = re.compile(r"(^|\.)(ipapi\.co|ip-api\.com|ipinfo\.io|api\.ipify\.org|ipwho\.is|geojs\.io|ipgeolocation\.io|"
                       r"freeipapi\.com|extreme-ip-lookup\.com|db-ip\.com|ip\.sb|ipapi\.is|ipregistry\.co)$", re.I)
WALLET_INFRA = re.compile(r"(^|\.)(walletconnect\.(com|org)|web3modal\.(com|org)|reown\.com|infura\.io|alchemy\.com|"
                          r"rpc\.ankr\.com|cloudflare-eth\.com|mainnet\.helius-rpc\.com|api\.mainnet-beta\.solana\.com|"
                          r"trongrid\.io)$", re.I)
