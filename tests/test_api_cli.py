import json

import pytest

from webtrust.cli import main
from webtrust.net import BlockedHost, LiveClient


def test_cli_example(capsys):
    assert main(["example", "fake-shop"]) == 0
    assert "Likely fake" in capsys.readouterr().out


def test_cli_catalog(capsys):
    main(["catalog", "--json"])
    rows = json.loads(capsys.readouterr().out)
    assert len(rows) >= 217 and len({r["id"] for r in rows}) == len(rows) and sum(r["implemented"] for r in rows) >= 160


def test_ssrf_guard():
    with pytest.raises(BlockedHost):
        LiveClient().get("http://127.0.0.1:9/")


def test_api():
    from fastapi.testclient import TestClient

    from webtrust.api import app
    c = TestClient(app)
    assert c.get("/api/health").json()["status"] == "ok"
    assert len(c.get("/api/questions").json()) == 8
    d = c.post("/api/example/toll-text").json()
    assert d["verdict"] == "Likely fake" and d["state"] == "agreed" and d["evidence"]["maker"]["evidence"]
    assert "WebTrust" in c.get("/").text
    assert c.post("/api/scan", json={"url": "http://127.0.0.1"}).json()["verdict"] in ("Not enough evidence", "Unverified", "Unverified: under review", "Low risk")
