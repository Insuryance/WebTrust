
from webtrust import iok
from webtrust.checks.base import REGISTRY, Result, catalog
from webtrust.domains import brand_tokens_in, lookalike_of, parse_host, zip_state
from webtrust.scoring import score, tick_band


def test_every_registered_check_is_in_the_catalog():
    assert set(REGISTRY) <= set(catalog())
    assert len(catalog()) >= 217   # the catalog only grows; ids are unique keys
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
    from webtrust.scoring import checker_thresholds
    low, high, fake = checker_thresholds()
    assert low < high < fake      # fitted with the points, but always in this order
    assert tick_band([_r("x", "G", "gate", signal="gate")]) == "Likely fake"
    assert tick_band([]) == "Low risk"
    n_high = int(high) + (high % 1 > 0)
    if n_high < fake:
        assert tick_band([_r("a", f"G{i}", 3) for i in range(n_high)]) == "High risk"
    assert tick_band([_r("a", f"G{i}", 3) for i in range(int(fake) + 1)]) == "Likely fake"


# ---- regressions from the first live benchmark (genuine sites that tripped gates)

def _page(html, url="https://shop.example-store.com/"):
    from datetime import date

    from webtrust.net import ReplayClient
    from webtrust.scanner import scan
    client = ReplayClient({url: {"profiles": {"desktop": {"status": 200, "text": html}}}})
    return {r.id: r for r in scan(url, client, date(2026, 12, 7), "desktop").results}


def test_minified_property_names_are_not_downloads():
    res = _page("<html><body><p>Shop</p><script>p.hashFragment=f.hash,p.scr=1;t.fetch=t.exe;location.href=u</script></body></html>")
    assert not res["U-B11"].is_gate


def test_meta_refresh_to_installer_is_a_gate():
    res = _page('<html><head><meta http-equiv="refresh" content="0;url=https://cdn.x.top/update.exe"></head><body>Update</body></html>')
    assert res["U-B11"].is_gate


def test_seal_words_need_word_boundaries():
    from webtrust.extract import SEAL_RX
    assert SEAL_RX.search("bbb accredited business")
    assert SEAL_RX.search("norton_secured_badge")
    assert not SEAL_RX.search("a8bbb3f2 hero")
    assert not SEAL_RX.search("trusted by teams")
    assert not SEAL_RX.search("trustpilot stars")


def test_gift_card_shop_is_not_a_payment_demand():
    res = _page("<html><body><p>Buy gift cards here. Pay with the gift card and save.</p></body></html>")
    assert not res["U-B06"].is_gate
    res = _page("<html><body><p>To release your package, pay the customs fee using Apple gift cards and send us the card codes.</p></body></html>")
    assert res["U-B06"].is_gate


def test_brand_on_its_own_country_domain():
    from webtrust.domains import brand_sibling
    assert brand_sibling("costco.co.jp")
    assert not brand_sibling("costco-jp.com")
    assert not brand_sibling("costco.top")


def test_iok_technique_rules_are_not_gates():
    from webtrust import iok
    by_title = {r.title: r for r in iok.rules()}
    assert not iok.is_fingerprint(by_title["reCAPTCHA"])
    assert not iok.is_fingerprint(by_title["HTTrack Website Copier"])
    assert sum(iok.is_fingerprint(r) for r in iok.rules()) > 200


def test_free_platform_names():
    from webtrust.domains import machine_made, parse_host, same_owner_name, site_name
    assert site_name(parse_host("csinva.github.io")) == "csinva"
    assert site_name(parse_host("acme.com")) == "acme"
    assert same_owner_name("fullstackopen-2019", "fullstackopen")
    assert not same_owner_name("solpumpp", "pump")
    assert machine_made("sorav-lenon-biz-helur-qevor-nd12kt12")
    assert machine_made("alanachampagne614336gw2bt4xa")
    assert not machine_made("karpathy")


def test_free_platform_page_is_judged_by_what_it_does():
    docs = _page("<html><head><title>Learning Rust</title></head><body><h1>Learning Rust</h1><p>Notes</p></body></html>",
                 url="https://learning-rust.github.io/")
    login = _page('<html><head><title>PayPal: Log in</title></head><body><form action="/x"><input name="email">'
                  '<input type="password" name="pw"></form></body></html>', url="https://paypa1-help.github.io/")
    assert docs["U-D10"].points == 1
    assert login["U-D10"].points == 3


def test_catalog_ids_are_unique_in_the_file():
    # catalog() is keyed by id, so a duplicate would silently replace another check (U-R01 nearly did).
    import json

    from webtrust.domains import data_file
    ids = [c["id"] for c in json.loads(data_file("catalog.json").read_text())]
    assert len(ids) == len(set(ids))
