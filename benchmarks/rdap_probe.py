"""Show what each RDAP registry returns for some domains: python benchmarks/rdap_probe.py example.xyz ..."""
import sys

from webtrust import rdap
from webtrust.net import LiveClient

c = LiveClient(timeout=15)
for d in sys.argv[1:]:
    servers = rdap.servers_for(d, c)
    print(f"## {d}  servers={servers}")
    for base in servers + ["https://rdap.org/"]:
        url = base + "domain/" + d
        try:
            r = c.get(url, "desktop", rdap.ACCEPT, 400_000)
            print(f"   {url} -> {r.status} redirects={r.redirects} ct={r.headers.get('content-type')} body={r.text[:160]!r}")
        except Exception as exc:  # noqa: BLE001
            print(f"   {url} -> {exc.__class__.__name__}: {exc}")
