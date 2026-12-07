import pytest

from webtrust import iok
from webtrust.checks.base import REGISTRY, catalog
from webtrust.domains import brand_tokens_in, lookalike_of, parse_host, zip_state
from webtrust.scoring import score, tick_band
from webtrust.checks.base import Result


def test_every_registered_check_is_in_the_catalog():
    assert set(REGISTRY) <= set(catalog())
    assert len(catalog()) == 217
    assert len(REGISTRY) >= 160


def test_dnstwist_lookalikes():
    assert lookalike_of("paypa1.com").startswith("PayPal")
    assert lookalike_of("coinbsae.com").startswith("Coinbase")
    assert lookalike_of("paypal.com") is None
    assert lookalike_of("example.com") is None


def test_brand_tokens_need_a_real_token():
    assert [b["name"] for b in brand_tokens_in("usps-redelivery.top")] == ["USPS"]
    assert brand_tokens_in("purchase-now.com") == []   # "chase" inside "purchase" is not Chase


def test_shared_platforms():
    assert parse_host("scam.github.io").shared_platform == "github.io"
    assert parse_host("sites.google.com").shared_platform


def test_zip_prefix_table():
    assert zip_state("94105") == "CA" and zip_state("10001") == "NY" and zip_state("73301") == "TX"


def test_iok_rules_load_and_match():
    rules = iok.rules()
    assert len(rules) > 200
    r = rules[0]
    needle = None
    for v in r.detection.values():
        if isinstance(v, dict):
            for k, val in v.items():
                if k.startswith("html|contains") and isinstance(val, str):
                    needle = val
    if needle:
        fields = iok.page_fields(f"<html><body>{needle}</body></html>", "https://x.example/", {}, {})
        assert r in iok.match(fields) or r.condition != list(r.detection)[0]


def _r(cid, group, pts, trig=True, signal="contradiction"):
    return Result(cid, trig, pts, "", [], group, cid, "HTML", signal)


def test_worst_per_group_and_green_cap():
    rs = [_r("a", "G1", 3), _r("b", "G1", 2), _r("c", "G2", 1)] + [_r(f"g{i}", f"H{i}", -3, signal="green") for i in range(5)]
    s = score(rs)
    assert s.score == 3 + 1 - 8
    assert [r.id for r in s.absorbed] == ["b"]


def test_gate_floor():
    s = score([_r("x", "G", "gate", signal="gate")])
    assert s.probability >= 0.95 and s.band == "Likely fake"


def test_tick_band_is_independent():
    assert tick_band([_r("x", "G", "gate", signal="gate")]) == "Likely fake"
    assert tick_band([_r("a", f"G{i}", 3) for i in range(5)]) == "High risk"
