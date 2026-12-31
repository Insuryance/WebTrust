"""Command line: webtrust scan | example | snapshot | catalog | bench | serve."""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path

from . import __version__


def _allowlist(path):
    if not path:
        return set()
    return {l.strip().lower() for l in Path(path).read_text().splitlines() if l.strip() and not l.startswith("#")}


def cmd_scan(a) -> int:
    from .makerchecker import assess
    from .net import load_snapshot
    from .report import to_json, to_markdown, to_text
    from .store import History
    client, now, url = None, None, a.url
    if getattr(a, "render", False):
        os.environ["WEBTRUST_RENDER"] = "1"
    if a.snapshot:
        url, client, n = load_snapshot(a.snapshot)
        now = date.fromisoformat(n) if n else None
    if not url:
        print("give a URL or --snapshot FILE", file=sys.stderr)
        return 2
    answers = json.loads(Path(a.answers).read_text()) if a.answers else None
    v = assess(url, client, now, answers, checker=not a.no_checker, delay=a.delay, lookups=a.lookups,
               allowlist=_allowlist(a.allowlist), history=History() if a.history else None)
    print({"text": to_text, "md": to_markdown}.get(a.format, lambda x: to_json(x, a.evidence))(v))
    return 1 if a.fail_above is not None and v.probability * 100 >= a.fail_above else 0


def cmd_example(a) -> int:
    from .api import EXAMPLES, run_example
    from .report import to_text
    if a.name not in EXAMPLES:
        print("examples: " + ", ".join(EXAMPLES), file=sys.stderr)
        return 2
    print(to_text(run_example(a.name)))
    return 0


def cmd_snapshot(a) -> int:
    from .makerchecker import assess
    from .net import LiveClient, RecordingClient
    rec = RecordingClient(LiveClient())
    v = assess(a.url, rec)
    out = rec.save(a.out, v.url, date.today().isoformat(), a.note or "")
    print(f"saved to {out} ({round(v.probability * 100)}%, {v.shown})")
    return 0


def cmd_catalog(a) -> int:
    from .checks import base
    rows = list(base.catalog().values())
    impl = set(base.REGISTRY) | {"U-T07"}
    if a.json:
        print(json.dumps([dict(r, implemented=r["id"] in impl) for r in rows], indent=1))
        return 0
    for r in rows:
        print(f"{'●' if r['id'] in impl else '○'} {r['id']:<8} {r['method']:<8} {r['signal']:<13} {r['check']}")
    print(f"\n{len([r for r in rows if r['id'] in impl])} of {len(rows)} checks automated")
    return 0


def cmd_bench(a) -> int:
    from .bench import merge, run
    if a.merge:
        return merge(a.out, readme=not a.no_readme)
    return run(a.csv, a.out, workers=a.workers, limit=a.limit, checker=not a.no_checker, max_pages=a.max_pages,
               readme=not a.no_readme, shard=a.shard)


def cmd_serve(a) -> int:
    import uvicorn
    uvicorn.run("webtrust.api:app", host=a.host, port=a.port)
    return 0


def build() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="webtrust", description="Find the red flags on a website and estimate whether it is a fraud.")
    ap.add_argument("--version", action="version", version=f"webtrust {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("scan", help="Check a website (maker-checker by default)")
    p.add_argument("url", nargs="?")
    p.add_argument("-f", "--format", choices=["text", "json", "md"], default="text")
    p.add_argument("--answers", help="JSON file of customer answers, e.g. {\"c1\": 5, \"c4\": [3, 4]}")
    p.add_argument("--snapshot", help="Replay a saved snapshot instead of the live site")
    p.add_argument("--no-checker", action="store_true", help="Skip the independent second pass")
    p.add_argument("--delay", type=float, default=0, help="Seconds between maker and checker captures")
    p.add_argument("--lookups", action="store_true", help="Also query the Internet Archive and crt.sh")
    p.add_argument("--render", action="store_true",
                   help='Also open the page in headless Chromium (pip install "webtrust[render]" && playwright install chromium)')
    p.add_argument("--allowlist", help="File of domains you have verified, one per line")
    p.add_argument("--history", action="store_true", help="Record fingerprints and match against sites you flagged before")
    p.add_argument("--evidence", action="store_true", help="Include the evidence bundle in JSON output")
    p.add_argument("--fail-above", type=int, help="Exit 1 if the risk score is at least this")
    p.set_defaults(fn=cmd_scan)
    p = sub.add_parser("example", help="Run a bundled offline example")
    p.add_argument("name")
    p.set_defaults(fn=cmd_example)
    p = sub.add_parser("snapshot", help="Save a live site's responses for offline replay")
    p.add_argument("url")
    p.add_argument("out")
    p.add_argument("--note")
    p.set_defaults(fn=cmd_snapshot)
    p = sub.add_parser("catalog", help="List all checks and which are automated")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_catalog)
    p = sub.add_parser("bench", help="Measure accuracy on a labelled CSV (url,label)")
    p.add_argument("csv")
    p.add_argument("--out", default="benchmarks/results")
    p.add_argument("--workers", type=int, default=16)
    p.add_argument("--limit", type=int)
    p.add_argument("--max-pages", type=int, default=3)
    p.add_argument("--no-checker", action="store_true")
    p.add_argument("--no-readme", action="store_true", help="don't refresh the accuracy block in README.md")
    p.add_argument("--shard", help="i/n: scan only this slice and write results-<i>.jsonl (combine with --merge)")
    p.add_argument("--merge", action="store_true", help="combine results-*.jsonl in --out and summarise; csv is ignored")
    p.set_defaults(fn=cmd_bench)
    p = sub.add_parser("serve", help="Run the web app")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.set_defaults(fn=cmd_serve)
    return ap


def main(argv=None) -> int:
    a = build().parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    raise SystemExit(main())
