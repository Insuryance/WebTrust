"""WHOIS (port 43) for domains whose registry has no RDAP service.

The 2026-12-09 probe showed that IANA's RDAP bootstrap lists no server for many country-code
domains (.io, .me, .it, .de, .ru ...) and that the rdap.org fallback refuses automated clients.
Across two holdout runs a third of registered domains had no age at all. WHOIS is the older
protocol every registry still runs: whois.iana.org names the registry's server for a TLD, and the
registry answers in plain text. No third-party service is involved.
"""
from __future__ import annotations

import re
import socket
import threading
from datetime import datetime
from typing import Dict, Optional

TIMEOUT = 8
_servers: Dict[str, Optional[str]] = {}
_answers: Dict[str, Optional[dict]] = {}
_lock = threading.Lock()
_gates: Dict[str, threading.Semaphore] = {}

CREATED = re.compile(r"^\s*\[?(?:creation date|created(?: on)?|registered(?: on)?|registration (?:date|time)|domain registration date|"
                     r"record created|domain record activated|registered date|created date|activated)\s*[:\]]\s*(.+)$", re.I | re.M)
EXPIRES = re.compile(r"^\s*(?:registry expiry date|expir(?:y|ation) date|expires(?: on)?|paid-till|expire date|renewal date)\s*[:\]]\s*(.+)$",
                     re.I | re.M)
REGISTRAR = re.compile(r"^\s*(?:registrar|sponsoring registrar|registrar name)\s*:\s*(.+)$", re.I | re.M)
FORMATS = ("%Y-%m-%d", "%Y.%m.%d", "%d.%m.%Y", "%d-%b-%Y", "%d/%m/%Y", "%Y/%m/%d", "%Y%m%d", "%d %b %Y", "%b %d %Y")


def parse_date(raw: str) -> Optional[str]:
    raw = raw.strip().split("T")[0].split(" (")[0].strip()
    m = re.match(r"(\d{4}-\d{2}-\d{2})", raw)
    if m:
        return m.group(1)
    token = re.split(r"\s+\d{1,2}:\d{2}", raw)[0].strip().rstrip(".")
    for fmt in FORMATS:
        try:
            return datetime.strptime(token, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def parse(text: str) -> Optional[dict]:
    """A registration record in the same shape as parse_rdap, or None if no creation date is given."""
    if not text:
        return None
    m = CREATED.search(text)
    created = parse_date(m.group(1)) if m else None
    if not created:
        return None
    e = EXPIRES.search(text)
    r = REGISTRAR.search(text)
    low = text.lower()
    return {"created": created, "expires": parse_date(e.group(1)) if e else None, "changed": None, "transferred": None,
            "registrar": r.group(1).strip()[:120] if r else None, "registrant": None,
            "privacy": any(w in low for w in ("redacted", "privacy", "proxy", "not disclosed", "gdpr")),
            "status": [], "source": "whois"}


def _ask(server: str, query: str) -> str:
    with socket.create_connection((server, 43), timeout=TIMEOUT) as s:
        s.sendall((query + "\r\n").encode("idna" if not query.isascii() else "ascii", "ignore"))
        chunks, size = [], 0
        while size < 200_000:
            b = s.recv(8192)
            if not b:
                break
            chunks.append(b)
            size += len(b)
    return b"".join(chunks).decode("utf-8", "replace")


def server_for(tld: str) -> Optional[str]:
    tld = tld.lower().rsplit(".", 1)[-1]
    with _lock:
        if tld in _servers:
            return _servers[tld]
    try:
        m = re.search(r"^whois:\s*(\S+)", _ask("whois.iana.org", tld), re.M)
        srv = m.group(1) if m else None
    except OSError:
        srv = None
    with _lock:
        _servers[tld] = srv
    return srv


def lookup(registrable: str) -> Optional[dict]:
    """Registration record over WHOIS, cached per process; None when the registry gives no date."""
    with _lock:
        if registrable in _answers:
            return _answers[registrable]
    rec = None
    srv = server_for(registrable)
    if srv:
        with _lock:
            gate = _gates.setdefault(srv, threading.Semaphore(2))
        with gate:
            try:
                text = _ask(srv, registrable)
                # Thin registries (.com/.net style) refer to the registrar's server for the details.
                ref = re.search(r"^\s*registrar whois server:\s*(\S+)", text, re.I | re.M)
                rec = parse(text)
                if rec is None and ref and ref.group(1) != srv:
                    rec = parse(_ask(ref.group(1), registrable))
            except OSError:
                rec = None
    with _lock:
        _answers[registrable] = rec
    return rec
