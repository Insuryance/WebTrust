"""Network access behind one small interface, so every check is testable offline.

A client exposes:  get(url, profile) -> Response | None,  dns(name, rtype) -> list | None,
tls(host) -> dict | None.  ``LiveClient`` does it for real, ``ReplayClient`` replays a saved
snapshot, ``RecordingClient`` wraps a live client and saves what it saw.

``dns`` returns a list of answers, [] when the name has no such record, None when unknown.
"""
from __future__ import annotations

import base64
import ipaddress
import json
import socket
import ssl
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urljoin, urlparse

import requests

PROFILES = {
    # Maker capture: a normal desktop browser.
    "desktop": {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
    },
    # Checker capture: a phone, different language preference, arriving from social media.
    "mobile": {
        "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1",
        "Accept-Language": "en-US,en;q=0.8,es;q=0.5",
        "Referer": "https://m.facebook.com/",
    },
    # Third opinion used only to confirm suspected cloaking.
    "crawler": {
        "User-Agent": "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
        "Accept-Language": "en",
    },
}
ACCEPT = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
MAX_BYTES = 2_500_000
MAX_REDIRECTS = 8


@dataclass
class Response:
    url: str                      # final URL after redirects
    status: int
    text: str
    headers: Dict[str, str] = field(default_factory=dict)
    redirects: List[str] = field(default_factory=list)  # every URL visited, in order
    elapsed: float = 0.0
    body: bytes = b""             # raw bytes, kept only for images (accept="image/*")

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 400


class BlockedHost(Exception):
    """A URL resolves to a private or internal address (SSRF protection)."""


def check_public(host: Optional[str]) -> None:
    if not host:
        raise BlockedHost("no host")
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise ConnectionError(f"cannot resolve {host}") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            raise BlockedHost(f"{host} resolves to non-public address {ip}")


def _cert_date(s: Optional[str]) -> Optional[str]:
    if not s:
        return None
    try:
        return datetime.strptime(s, "%b %d %H:%M:%S %Y %Z").date().isoformat()
    except ValueError:
        return None


class LiveClient:
    offline = False

    def __init__(self, timeout: float = 12.0, allow_private: bool = False):
        self.timeout = timeout
        self.allow_private = allow_private
        self.session = requests.Session()
        adapter = requests.adapters.HTTPAdapter(pool_connections=32, pool_maxsize=32, max_retries=0)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)

    def get(self, url: str, profile: str = "desktop", accept: str = ACCEPT, max_bytes: int = MAX_BYTES) -> Optional[Response]:
        headers = {"Accept": accept, **PROFILES.get(profile, PROFILES["desktop"])}
        visited: List[str] = []
        start = time.time()
        for _ in range(MAX_REDIRECTS + 1):
            parsed = urlparse(url)
            if parsed.scheme not in ("http", "https"):
                return None
            if not self.allow_private:
                check_public(parsed.hostname)
            visited.append(url)
            try:
                r = self.session.get(url, timeout=self.timeout, allow_redirects=False, stream=True, headers=headers)
            except requests.exceptions.SSLError as exc:
                return Response(url=url, status=-1, text="", headers={"x-webtrust-error": f"tls: {exc.__class__.__name__}"}, redirects=visited)
            except requests.RequestException:
                return None
            if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                url = urljoin(url, r.headers["location"])
                r.close()
                continue
            # Read in chunks against a wall-clock deadline: a server that drips one byte at a time
            # resets the socket timeout forever (one benchmark shard hung for over an hour on 2026-12-31).
            chunks, size, deadline = [], 0, start + self.timeout * 3
            try:
                while size < max_bytes:
                    b = r.raw.read(min(65536, max_bytes - size), decode_content=True)
                    if not b:
                        break
                    chunks.append(b)
                    size += len(b)
                    if time.time() > deadline:
                        break
            except Exception:  # noqa: BLE001 - a broken stream still gives what arrived
                pass
            body = b"".join(chunks)
            r.close()
            image = accept.startswith("image")
            enc = None if image else (r.encoding if r.encoding and r.encoding.lower() != "iso-8859-1"
                                      else (r.apparent_encoding if len(body) < 400_000 else "utf-8"))
            text = "" if image else body.decode(enc or "utf-8", errors="replace")
            return Response(url=url, status=r.status_code, text=text, headers={k.lower(): v for k, v in r.headers.items()},
                            body=body if accept.startswith("image") else b"",
                            redirects=visited, elapsed=time.time() - start)
        return None

    def dns(self, name: str, rtype: str) -> Optional[List[str]]:
        try:
            import dns.resolver
        except ImportError:
            return None
        try:
            ans = dns.resolver.resolve(name, rtype, lifetime=min(self.timeout, 8))
            return sorted(a.to_text().strip('"') for a in ans)
        except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
            return []
        except Exception:
            return None

    def tls(self, host: str) -> Optional[dict]:
        """Certificate facts. {'error': ...} when the handshake fails verification."""
        ctx = ssl.create_default_context()
        try:
            with socket.create_connection((host, 443), timeout=min(self.timeout, 8)) as sock:
                with ctx.wrap_socket(sock, server_hostname=host) as ss:
                    cert = ss.getpeercert()
        except ssl.SSLCertVerificationError as exc:
            return {"error": exc.verify_message or "verification failed"}
        except (OSError, ssl.SSLError):
            return None
        subject = dict(x[0] for x in cert.get("subject", ()))
        issuer = dict(x[0] for x in cert.get("issuer", ()))
        return {
            "subject_o": subject.get("organizationName"),
            "issuer": issuer.get("organizationName") or issuer.get("commonName"),
            "not_before": _cert_date(cert.get("notBefore")),
            "not_after": _cert_date(cert.get("notAfter")),
            "san": [v for k, v in cert.get("subjectAltName", ()) if k == "DNS"],
        }


def _key(url: str) -> str:
    return url.rstrip("/")


class ReplayClient:
    """Serves a saved snapshot. Unknown URLs are 404s; unknown DNS/TLS are None (unchecked)."""

    offline = True

    def __init__(self, routes: Dict[str, dict], dns: Optional[Dict[str, list]] = None, tls: Optional[Dict[str, dict]] = None):
        self.routes = {_key(k): v for k, v in routes.items()}
        self._dns = dns or {}
        self._tls = tls or {}

    def get(self, url: str, profile: str = "desktop", accept: str = ACCEPT, max_bytes: int = MAX_BYTES) -> Optional[Response]:
        visited = [url]
        for _ in range(MAX_REDIRECTS + 1):
            r = self.routes.get(_key(url))
            if r is None:
                return Response(url=url, status=404, text="", redirects=visited)
            body = r.get("profiles", {}).get(profile, r) if isinstance(r, dict) else {"text": r}
            if "redirect" in body:
                url = urljoin(url, body["redirect"])
                visited.append(url)
                continue
            raw = base64.b64decode(body["b64"]) if body.get("b64") else b""
            return Response(url=url, status=body.get("status", 200), text=body.get("text", ""),
                            headers={k.lower(): v for k, v in body.get("headers", {}).items()}, redirects=visited, body=raw)
        return None

    def dns(self, name: str, rtype: str) -> Optional[List[str]]:
        return self._dns.get(f"{name} {rtype}")

    def tls(self, host: str) -> Optional[dict]:
        return self._tls.get(host)


class RecordingClient:
    """Wraps a live client and keeps everything it returned, for `webtrust snapshot`."""

    def __init__(self, inner: LiveClient):
        self.inner, self.offline = inner, inner.offline
        self.routes: Dict[str, dict] = {}
        self._dns: Dict[str, list] = {}
        self._tls: Dict[str, dict] = {}

    def get(self, url, profile="desktop", accept=ACCEPT, max_bytes=MAX_BYTES):
        r = self.inner.get(url, profile, accept, max_bytes)
        if r is not None:
            for a, b in zip(r.redirects, r.redirects[1:]):
                self.routes.setdefault(a, {"profiles": {}})["profiles"][profile] = {"redirect": b}
            entry = self.routes.setdefault(r.url, {"profiles": {}})
            entry["profiles"][profile] = {"status": r.status, "text": r.text, "headers": r.headers}
            if r.body:
                entry["profiles"][profile]["b64"] = base64.b64encode(r.body).decode()
        return r

    def dns(self, name, rtype):
        v = self.inner.dns(name, rtype)
        if v is not None:
            self._dns[f"{name} {rtype}"] = v
        return v

    def tls(self, host):
        v = self.inner.tls(host)
        if v is not None:
            self._tls[host] = v
        return v

    def save(self, path: str, url: str, now: str, note: str = "") -> Path:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"url": url, "now": now, "note": note, "routes": self.routes,
                                   "dns": self._dns, "tls": self._tls}, indent=1), encoding="utf-8")
        return out


def load_snapshot(path: str):
    """Returns (url, ReplayClient, now) from a snapshot JSON file."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return data["url"], ReplayClient(data.get("routes", {}), data.get("dns"), data.get("tls")), data.get("now")
