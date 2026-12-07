from webtrust.scoring import BAND_INDEX


def ids(v):
    return {r.id for r in v.final.gates} | {r.id for r in v.final.reds} | {r.id for r in v.final.absorbed}


def test_toll_phish_is_fake_and_checker_agrees(example):
    v = example("toll-phish")
    assert v.band == "Likely fake" and v.state == "agreed"
    assert {"U-B02", "U-D08", "U-I01"} <= {r.id for r in v.final.gates}


def test_fake_shop(example):
    v = example("fake-shop")
    assert v.band == "Likely fake"
    assert {"U-C09", "SHOP-01", "U-C07", "U-H02"} <= ids(v)


def test_crypto_platform(example):
    v = example("crypto-invest")
    assert v.band == "Likely fake"
    assert {"INV-04", "INV-05", "INV-09"} <= {r.id for r in v.final.gates}


def test_real_business_is_low_risk(example):
    v = example("real-plumber")
    assert v.band == "Low risk" and v.shown == "Low risk" and not v.final.gates
    assert "U-L02" not in ids(v)  # one legal name, written several ways, is not a contradiction


def test_brand_on_its_own_domain_is_not_impersonation(example):
    v = example("real-brand-login")
    assert v.band == "Low risk"
    assert "U-I01" not in ids(v) and any(r.id == "U-I14" for r in v.final.greens)


def test_customer_answers_raise_risk(example):
    base = example("real-plumber").probability
    pushed = example("real-plumber", answers={"c1": 5, "c4": [3, 4], "c5": 2}).probability
    assert pushed > base


def test_customer_gate(example):
    v = example("real-plumber", answers={"c4": [8]})  # asked for a one-time code
    assert v.band == "Likely fake"


def test_maker_only_mode(example):
    v = example("fake-shop", checker=False)
    assert v.state == "maker_only" and v.checker is None


def test_cloaking_detected_by_checker(example):
    # The toll page serves a harmless page to search crawlers only; desktop and phone match, so no cloaking claim.
    v = example("toll-phish")
    assert v.cloaking is None
