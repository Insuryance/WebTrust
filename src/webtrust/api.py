"""HTTP API and web app.  Run:  webtrust serve   (or uvicorn webtrust.api:app)

The live scanner refuses private and internal addresses (SSRF protection). Before hosting it
publicly, put it behind a real rate limiter and cache verdicts per domain.
"""
from __future__ import annotations

import json
import threading
import time
from collections import defaultdict, deque
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional, Union

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__
from .checks import base
from .customer import questions
from .domains import data_file
from .makerchecker import assess
from .net import load_snapshot

WEB = Path(__file__).parent / "web"
EXAMPLES = {
    "toll-text": ("toll-phish.json", "Unpaid-toll text message"),
    "fake-shop": ("fake-shop.json", "Closing-down sale store"),
    "crypto-platform": ("crypto-invest.json", "AI crypto investing platform"),
    "local-plumber": ("real-plumber.json", "Established local plumber"),
    "brand-login": ("real-brand-login.json", "A bank-grade login on its own domain"),
}
EXAMPLE_ANSWERS = {"toll-text": {"c1": 5, "c2": 4, "c3": 2, "c4": [1, 2], "c5": 2}}

app = FastAPI(title="WebTrust", version=__version__)
RATE = 12
_hits: Dict[str, deque] = defaultdict(deque)
_lock = threading.Lock()


def _limit(ip: str):
    now = time.time()
    with _lock:
        q = _hits[ip]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= RATE:
            raise HTTPException(429, "Too many checks from this address. Wait a minute and try again.")
        q.append(now)


class ScanIn(BaseModel):
    url: str = Field(..., min_length=3, max_length=2048)
    answers: Dict[str, Union[int, List[int]]] = Field(default_factory=dict)
    checker: bool = True


def run_example(name: str, answers: Optional[dict] = None):
    file, _ = EXAMPLES[name]
    url, client, now = load_snapshot(str(data_file("examples").joinpath(file)))
    return assess(url, client, date.fromisoformat(now), answers if answers is not None else EXAMPLE_ANSWERS.get(name))


@app.get("/api/health")
def health():
    return {"status": "ok", "version": __version__}


@app.post("/api/scan")
def api_scan(body: ScanIn, request: Request):
    _limit(request.client.host if request.client else "?")
    try:
        v = assess(body.url, answers=body.answers or None, checker=body.checker)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return v.to_dict(evidence=True)


@app.get("/api/examples")
def api_examples():
    return [{"name": k, "label": v[1]} for k, v in EXAMPLES.items()]


@app.post("/api/example/{name}")
def api_example(name: str, body: Optional[Dict[str, Union[int, List[int]]]] = None):
    if name not in EXAMPLES:
        raise HTTPException(404, "No example with that name.")
    return run_example(name, body if body else None).to_dict(evidence=True)


@app.get("/api/questions")
def api_questions():
    return questions()


@lru_cache(maxsize=1)
def _catalog():
    from .scoring import calibrated_points
    impl = set(base.REGISTRY) | {"U-T07"}
    cal = calibrated_points()
    out = []
    for r in base.catalog().values():
        moved = {k.split("@", 1)[1]: v for k, v in cal.items() if k.split("@", 1)[0] == r["id"]}
        out.append(dict(r, implemented=r["id"] in impl, calibrated=moved))
    return out


@app.get("/api/catalog")
def api_catalog():
    return _catalog()


@app.get("/api/benchmark")
def api_benchmark():
    for root in (Path.cwd() / "benchmarks", Path(__file__).parents[2] / "benchmarks"):
        p = root / "results" / "latest.json"
        if p.exists():
            d = json.loads(p.read_text())
            base_run = root / "runs" / "2026-12-07-baseline" / "latest.json"
            if base_run.exists():   # the first live run, before the gates were fixed and the points calibrated
                b = json.loads(base_run.read_text())
                d["baseline"] = {"date": b["date"], "n_scanned": b["n_scanned"], "metrics": b["metrics"]}
            return JSONResponse(d)
    return JSONResponse({"available": False})


app.mount("/static", StaticFiles(directory=WEB), name="static")


@app.get("/")
def index():
    return FileResponse(WEB / "index.html")
