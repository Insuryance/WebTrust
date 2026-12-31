"""Build a fresh labelled set of live fake and genuine websites.

Fake (label 1), sampled from public feeds of confirmed phishing and scam sites:
  * OpenPhish community feed          https://openphish.com/feed.txt
  * Phishing.Database, active links   github.com/Phishing-Database/Phishing.Database
  * ScamSniffer, newest crypto scams  github.com/scamsniffer/scam-database
Genuine (label 0), sampled from the Tranco top sites list (tranco-list.eu) across three
popularity bands, so the set is not just famous brands.

These feeds are used only to label the evaluation set. The scanner itself never reads them.
Only sites that answer with a real HTML page right now are kept, because fakes go offline fast.

    python benchmarks/build_dataset.py --fake 250 --real 250 --out benchmarks/dataset.csv
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import random
import re
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from urllib.parse import urlparse

import requests

sys.path.insert(0, "src")
from webtrust.domains import brand_owning, parse_host  # noqa: E402

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}
DEAD = re.compile(r"account (?:has been )?suspended|this site has been (?:suspended|disabled|blocked)|suspected phishing|"
                  r"deceptive site|website (?:is )?(?:expired|unavailable)|domain (?:has )?expired|this domain is for sale|"
                  r"buy this domain|site not found|404 not found|page not found|no such app|there isn't a github pages site here|"
                  r"repository not found|has been taken down|reported for (?:abuse|phishing)|web page blocked", re.I)


def get(url, **kw):
    return requests.get(url, headers=UA, timeout=kw.pop("timeout", 60), **kw)


def openphish():
    try:
        return [l.strip() for l in get("https://openphish.com/feed.txt").text.splitlines() if l.startswith("http")]
    except Exception as exc:
        print("openphish unavailable:", exc, file=sys.stderr)
        return []


def phishing_database(sample=6000):
    """Phishing.Database: the data files moved to phish.co.za (the GitHub copies are now empty).
    Try the new home first, then the old GitHub paths."""
    sources = ["https://phish.co.za/latest/phishing-links-ACTIVE.txt",
               "https://raw.githubusercontent.com/Phishing-Database/Phishing.Database/master/phishing-links-NEW-today.txt",
               "https://raw.githubusercontent.com/Phishing-Database/Phishing.Database/master/phishing-links-ACTIVE.txt"]
    for src in sources:
        try:
            t = get(src, timeout=180).text
        except Exception as exc:
            print(f"phishing.database {src} unavailable:", exc, file=sys.stderr)
            continue
        urls = [line.strip() for line in t.splitlines() if line.startswith("http")]
        print(f"phishing.database {src}: {len(urls)} links", file=sys.stderr)
        if len(urls) >= 200:
            random.Random(len(urls)).shuffle(urls)
            return urls[:sample]
    return []


def scamsniffer(days=30):
    out = []
    for d in range(days):
        day = (date.today() - timedelta(days=d)).isoformat()
        try:
            r = get(f"https://raw.githubusercontent.com/scamsniffer/scam-database/main/blacklist/archive/{day}.json")
            if r.status_code == 200:
                out += ["https://" + x for x in r.json().get("domains", [])]
        except Exception:
            continue
    return out


def tranco():
    r = get("https://tranco-list.eu/top-1m.csv.zip", timeout=180)
    z = zipfile.ZipFile(io.BytesIO(r.content))
    rows = list(csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]), "utf-8")))
    return [(int(rank), dom) for rank, dom in rows]


def github_pages(limit=200):
    """Popular personal and project sites on github.io: genuine pages on a free platform.

    Without these, every genuine site in the set is a registered domain, and "hosted on a free
    platform" would look far more damning than it is in real life.
    """
    import os
    hdr = dict(UA, Accept="application/vnd.github+json")
    if os.environ.get("GITHUB_TOKEN"):
        hdr["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    out = []
    for page in range(1, 4):
        try:
            r = requests.get("https://api.github.com/search/repositories", headers=hdr, timeout=30,
                             params={"q": "github.io in:name stars:>150", "sort": "stars", "per_page": 100, "page": page})
            items = r.json().get("items", [])
        except Exception:
            break
        for it in items:
            owner = it["owner"]["login"].lower()
            if it["name"].lower() == f"{owner}.github.io":
                out.append(f"https://{owner}.github.io/")
        if len(out) >= limit or not items:
            break
    return out


def alive(url):
    try:
        r = requests.get(url, headers=UA, timeout=10, allow_redirects=True, stream=True)
        body = r.raw.read(300_000, decode_content=True).decode(r.encoding or "utf-8", "replace")
        r.close()
        ok = r.status_code == 200 and "html" in r.headers.get("content-type", "") and len(body) > 400 and not DEAD.search(body[:20000])
        return url if ok else None
    except Exception:
        return None


def pick_live(cands, n, seed, label):
    random.Random(seed).shuffle(cands)
    seen, keep = set(), []
    batch = 0
    while len(keep) < n and batch * 120 < len(cands):
        chunk = cands[batch * 120:(batch + 1) * 120]
        batch += 1
        chunk = [c for c in chunk if parse_host(urlparse(c[0]).hostname or "").site not in seen]
        with ThreadPoolExecutor(32) as ex:
            for (url, src), ok in zip(chunk, ex.map(lambda c: alive(c[0]), chunk)):
                site = parse_host(urlparse(url).hostname or "").site
                if ok and site not in seen and len(keep) < n:
                    seen.add(site)
                    keep.append((url, label, src))
        print(f"  {label=}: {len(keep)}/{n} live after {batch * 120} tried", file=sys.stderr)
    return keep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fake", type=int, default=250)
    ap.add_argument("--real", type=int, default=250)
    ap.add_argument("--seed", type=int, default=int(date.today().strftime("%Y%m%d")))
    ap.add_argument("--out", default="benchmarks/dataset.csv")
    ap.add_argument("--split", choices=["all", "calibration", "holdout"], default="all",
                    help="calibration and holdout draw from disjoint halves of every source (by a hash of the site)")
    ap.add_argument("--exclude", nargs="*", default=[], help="earlier dataset CSVs whose sites must not be reused (held-out runs)")
    a = ap.parse_args()
    used = set()
    for path in a.exclude:
        with open(path, newline="") as f:
            used |= {parse_host(urlparse(r["url"]).hostname or "").site for r in csv.DictReader(f)}
    if used:
        print(f"excluding {len(used)} sites already used for calibration", file=sys.stderr)

    feeds = {"openphish": openphish(), "phishing.database": phishing_database(), "scamsniffer": scamsniffer()}
    print({k: len(v) for k, v in feeds.items()}, file=sys.stderr)
    fake = []
    # Leave out pages hosted on a big brand's own domain (e.g. a Google Form): they test the platform, not the site.
    for src, urls in feeds.items():
        for u in urls:
            h = urlparse(u).hostname or ""
            if h and not (brand_owning(parse_host(h).registrable) and not parse_host(h).shared_platform):
                fake.append((u, src))
    # Balance the sources so no single feed dominates.
    by = {}
    for u, s in fake:
        by.setdefault(s, []).append((u, s))
    rng = random.Random(a.seed)
    fake = []
    for lst in by.values():
        rng.shuffle(lst)
        fake += lst[: a.fake * 3]

    tr = tranco()
    bands = [(1, 1_000, 0.18), (1_001, 50_000, 0.37), (50_001, 500_000, 0.37)]
    real = []
    for lo, hi, share in bands:
        pool = [d for r, d in tr if lo <= r <= hi]
        rng.shuffle(pool)
        real += [(f"https://{d}/", f"tranco {lo:,}-{hi:,}") for d in pool[: int(a.real * share * 4)]]
    pages = github_pages()
    rng.shuffle(pages)
    real += [(u, "github pages") for u in pages[: int(a.real * 0.08 * 4)]]

    def half(site):
        if a.split == "all":
            return True
        return (hashlib.sha256(site.encode()).digest()[0] % 2 == 0) == (a.split == "calibration")

    def fresh(cands):
        out = []
        for c in cands:
            site = parse_host(urlparse(c[0]).hostname or "").site
            if site not in used and half(site):
                out.append(c)
        return out

    # Fakes: an equal quota per feed, topped up from the others when a feed runs short. Without
    # quotas one big feed (ScamSniffer's 4,300 drainer domains on 2026-12-31) decides the result.
    fake_rows, quota = [], -(-a.fake // max(1, len(by)))
    leftovers = []
    for src in sorted(by):
        cands = fresh([c for c in fake if c[1] == src])
        got = pick_live(cands, quota, a.seed, 1)
        fake_rows += got
        taken = {u for u, _, _ in got}
        leftovers += [c for c in cands if c[0] not in taken]
    if len(fake_rows) < a.fake:
        have = {parse_host(urlparse(u).hostname or "").site for u, _, _ in fake_rows}
        leftovers = [c for c in leftovers if parse_host(urlparse(c[0]).hostname or "").site not in have]
        fake_rows += pick_live(leftovers, a.fake - len(fake_rows), a.seed + 7, 1)
    rows = fake_rows[: a.fake] + pick_live(fresh(real), a.real, a.seed + 1, 0)
    with open(a.out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["url", "label", "source"])
        w.writerows(rows)
    print(f"wrote {len(rows)} rows to {a.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
