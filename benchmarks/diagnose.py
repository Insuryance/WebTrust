"""Print what fired on each URL and why: python benchmarks/diagnose.py URL [URL ...]"""
import sys
from concurrent.futures import ThreadPoolExecutor

from webtrust.makerchecker import assess
from webtrust.net import LiveClient


def one(url):
    try:
        v = assess(url, LiveClient(timeout=10), checker=True, max_pages=3)
    except Exception as exc:  # noqa: BLE001
        return f"### {url}\n  error {exc}"
    out = [f"### {url}  ->  {v.shown} ({v.probability:.2f}); maker {v.maker.score.band}, checker {v.checker_band}"]
    f = v.maker.facts
    out.append(f"  seals={f.seals[:4]} canonical={f.meta.get('canonical', '')[:80]} og:url={f.meta.get('og:url', '')[:80]}")
    from webtrust.scoring import points_of
    s = v.maker.score
    out.append(f"  score={s.score:.1f} gates={s.gates} insufficient={s.insufficient} verticals={sorted(v.maker.verticals)}")
    out.append(f"  rdap={v.maker.cap.rdap} rendered={bool((v.maker.cap.rendered or {}).get('use'))} final={v.maker.cap.final_url}")
    for r in sorted(v.maker.results, key=lambda r: r.id):
        if r.triggered:
            out.append(f"  {r.id:8} {str(r.points):5} counted={points_of(r)!s:5} {r.evidence[:220]}")
    return "\n".join(out)


with ThreadPoolExecutor(8) as ex:
    for block in ex.map(one, sys.argv[1:]):
        print(block, flush=True)
