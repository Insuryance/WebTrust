"""Registration data over RDAP, straight from each registry.

The first benchmark showed that routing every lookup through the rdap.org redirector fails under
load (it rate-limits), which silently removed domain age, the strongest classic signal. Now:

* the registry for a TLD comes from IANA's RDAP bootstrap file (the protocol's own directory),
  fetched once per process and kept for a week in ~/.webtrust;
* each registry gets at most a few concurrent queries, and a 429 is retried with back-off;
* one answer per domain per process, so the maker and the checker see the same registration;
* rdap.org stays as the fallback for TLDs the bootstrap doesn't list, and for saved snapshots.
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional

BOOTSTRAP_URL = "https://data.iana.org/rdap/dns.json"
FALLBACK = "https://rdap.org/domain/{}"
ACCEPT = "application/rdap+json, application/json"
CACHE_FILE = Path(os.environ.get("WEBTRUST_HOME", Path.home() / ".webtrust")) / "rdap-bootstrap.json"

_lock = threading.Lock()
_bootstrap: Optional[Dict[str, List[str]]] = None
_answers: Dict[str, Optional[str]] = {}
_gates: Dict[str, threading.Semaphore] = {}


def _load_bootstrap(client, profile: str) -> Dict[str, List[str]]:
    global _bootstrap
    with _lock:
        if _bootstrap is not None:
            return _bootstrap
        data = None
        try:
            if CACHE_FILE.exists() and time.time() - CACHE_FILE.stat().st_mtime < 7 * 86400:
                data = json.loads(CACHE_FILE.read_text())
        except (OSError, ValueError):
            data = None
        if data is None and not getattr(client, "offline", False):
            r = client.get(BOOTSTRAP_URL, profile, "application/json", 2_000_000)
            if r is not None and r.status == 200:
                try:
                    data = json.loads(r.text)
                    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
                    CACHE_FILE.write_text(r.text)
                except (ValueError, OSError):
                    pass
        table: Dict[str, List[str]] = {}
        for tlds, urls in (data or {}).get("services", []):
            for t in tlds:
                table[t.lower()] = [u if u.endswith("/") else u + "/" for u in urls if u.startswith("https")]
        _bootstrap = table
        return table


def servers_for(registrable: str, client, profile: str = "desktop") -> List[str]:
    labels = registrable.lower().split(".")
    table = _load_bootstrap(client, profile)
    for i in range(1, len(labels)):          # longest suffix first: co.uk before uk
        hit = table.get(".".join(labels[i:]))
        if hit:
            return hit
    return []


def _gate(base: str) -> threading.Semaphore:
    with _lock:
        return _gates.setdefault(base, threading.Semaphore(2))


def fetch(registrable: str, client, profile: str = "desktop") -> Optional[str]:
    """The raw RDAP JSON for a domain, or None if no registry answered."""
    offline = getattr(client, "offline", False)
    if not offline and registrable in _answers:
        return _answers[registrable]
    if offline:   # a saved snapshot: use whichever registry URL was recorded
        urls = [u for u in getattr(client, "routes", {}) if u.endswith("/domain/" + registrable)]
    else:
        urls = [b + "domain/" + registrable for b in servers_for(registrable, client, profile)]
    urls.append(FALLBACK.format(registrable))
    text = None
    for url in urls:
        base = url.split("/domain/")[0]
        for attempt in range(5):
            with _gate(base):
                r = client.get(url, profile, ACCEPT, 400_000)
            if r is not None and r.status in (429, 503) and attempt < 4:
                wait = r.headers.get("retry-after", "")
                time.sleep(min(10.0, float(wait)) if wait.isdigit() else 1.5 * (attempt + 1))
                continue
            break
        if r is not None and r.status == 200 and r.text.strip().startswith("{"):
            text = r.text
            break
    if not offline:
        _answers[registrable] = text
    return text
