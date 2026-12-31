"""Does the page wear a watched brand's icon?

Phishpedia and PhishIntention (USENIX Security 2021, 2022) showed that a page's *look* names the
brand it impersonates more reliably than its text, but they need a curated logo database and a
GPU model. Kits copy the real site's favicon byte for byte, or close to it, so a lighter version
of the idea works without stored data:

* each watched brand's icon is fetched live from the brand's own domain (cached for 30 days in
  ~/.webtrust/brand-icons.json, or $WEBTRUST_HOME/brand-icons.json, refetched when stale);
* the page's favicon is reduced to two 64-bit perceptual hashes (difference hash and average hash);
* a match needs both hashes within a few bits, on an icon with real detail (flat or one-colour
  icons are ignored, they match too much).

Hashes are computed with Pillow only.
"""
from __future__ import annotations

import io
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urljoin

from bs4 import BeautifulSoup


def cache_file() -> Path:
    return Path(os.environ.get("WEBTRUST_HOME", Path.home() / ".webtrust")) / "brand-icons.json"


MAX_AGE = 30 * 86400
ICON_BYTES = 300_000
# Bits that may differ (of 64 per hash). Kits copy icons outright (0-4 bits apart); at 6 and 8 bits,
# simple shapes such as a bullseye or a letter V matched unrelated icons in the 2026-12-31 run.
D_BITS, A_BITS = 3, 4
MIN_DETAIL = 22.0             # grey-level standard deviation below which an icon is too plain to compare
_lock = threading.Lock()
_refs: Optional[Dict[str, List[dict]]] = None


def hashes(data: bytes) -> Optional[dict]:
    """dHash, aHash and detail of an image, or None when it can't be decoded (SVG, broken)."""
    try:
        from PIL import Image, ImageStat
        im = Image.open(io.BytesIO(data))
        if getattr(im, "n_frames", 1) > 1:        # .ico files hold several sizes; take the largest
            sizes = getattr(im, "ico", None)
            if sizes is not None:
                im = sizes.getimage(max(sizes.sizes()))
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))   # transparent pixels read as white
        grey = Image.alpha_composite(bg, im).convert("L")
    except Exception:  # noqa: BLE001 - any undecodable icon is simply not compared
        return None
    detail = ImageStat.Stat(grey.resize((32, 32))).stddev[0]
    d = grey.resize((9, 8)).tobytes()
    dhash = sum(1 << i for i in range(64) if d[(i // 8) * 9 + i % 8] > d[(i // 8) * 9 + i % 8 + 1])
    a = grey.resize((8, 8)).tobytes()
    mean = sum(a) / 64
    ahash = sum(1 << i for i in range(64) if a[i] > mean)
    return {"d": dhash, "a": ahash, "detail": round(detail, 1)}


def distance(x: dict, y: dict):
    return bin(x["d"] ^ y["d"]).count("1"), bin(x["a"] ^ y["a"]).count("1")


def icon_urls(html: str, base: str) -> List[str]:
    """Icon links a page declares, largest first, then /favicon.ico."""
    soup = BeautifulSoup(html or "", "html.parser")
    found = []
    for link in soup.find_all("link", href=True):
        rel = " ".join(link.get("rel") or []).lower()
        if "icon" in rel:
            size = 0
            m = re.match(r"(\d+)x\d+", link.get("sizes") or "")
            if m:
                size = int(m.group(1))
            elif "apple-touch" in rel:
                size = 180
            found.append((size, urljoin(base, link["href"])))
    out = [u for _, u in sorted(found, key=lambda t: -t[0]) if not u.lower().split("?")[0].endswith(".svg")]
    out.append(urljoin(base, "/favicon.ico"))
    return list(dict.fromkeys(u for u in out if u.startswith("http")))[:3]


def fetch_icon(client, html: str, base: str, profile: str = "desktop") -> Optional[dict]:
    for u in icon_urls(html, base):
        r = client.get(u, profile, "image/avif,image/webp,image/png,image/*;q=0.8,*/*;q=0.5", ICON_BYTES)
        if r is not None and r.ok and r.body:
            h = hashes(r.body)
            if h:
                return dict(h, url=r.url)
    return None


def _brand_icons(client, brand: dict) -> List[dict]:
    out = []
    for dom in brand["domains"][:2]:
        for root in (f"https://www.{dom}/", f"https://{dom}/"):
            r = client.get(root, "desktop")
            if r is None or not r.ok:
                continue
            for u in icon_urls(r.text, r.url):
                ir = client.get(u, "desktop", "image/*", ICON_BYTES)
                if ir is not None and ir.ok and ir.body:
                    h = hashes(ir.body)
                    if h and h["detail"] >= MIN_DETAIL:
                        out.append(dict(h, url=ir.url))
            if out:
                return out[:3]
    return out[:3]


_ready = threading.Event()
_fetching = False
FETCH_DEADLINE = 120     # seconds for the whole brand-icon fetch; brands not done by then are skipped


def references(client) -> Dict[str, List[dict]]:
    """Every watched brand's icon hashes, from the cache or fetched live.

    One thread fetches; the others wait at most FETCH_DEADLINE and carry on without icons rather
    than block (a stuck fetch while holding a lock froze a benchmark shard on 2026-12-31).
    """
    global _refs, _fetching
    with _lock:
        if _refs is not None:
            return _refs
        try:
            data = json.loads(cache_file().read_text())
            if time.time() - data.get("fetched", 0) < MAX_AGE:
                _refs = data["brands"]
                _ready.set()
                return _refs
        except (OSError, ValueError, KeyError):
            pass
        if getattr(client, "offline", False):
            return {}
        leader = not _fetching
        _fetching = True
    if not leader:
        _ready.wait(FETCH_DEADLINE + 10)
        return _refs or {}
    from concurrent.futures import TimeoutError as FuturesTimeout
    from concurrent.futures import as_completed

    from .domains import brands
    got = {}
    ex = ThreadPoolExecutor(12)
    futs = {ex.submit(_brand_icons, client, b): b["name"] for b in brands()}
    try:
        for f in as_completed(futs, timeout=FETCH_DEADLINE):
            try:
                icons = f.result()
            except Exception:  # noqa: BLE001
                continue
            if icons:
                got[futs[f]] = icons
    except FuturesTimeout:
        pass
    ex.shutdown(wait=False, cancel_futures=True)
    with _lock:
        _refs = got
        _ready.set()
    if got:
        try:
            cache_file().parent.mkdir(parents=True, exist_ok=True)
            cache_file().write_text(json.dumps({"fetched": time.time(), "brands": got}))
        except OSError:
            pass
    return got


def match(icon: dict, refs: Dict[str, List[dict]]) -> Optional[dict]:
    """The closest watched brand whose icon this is, or None."""
    if not icon or icon["detail"] < MIN_DETAIL:
        return None
    best = None
    for name, icons in refs.items():
        for ref in icons:
            dd, da = distance(icon, ref)
            if dd <= D_BITS and da <= A_BITS and (best is None or dd + da < best["bits"]):
                best = {"brand": name, "bits": dd + da, "ref": ref.get("url", "")}
    return best
