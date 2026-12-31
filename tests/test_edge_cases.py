"""Edge cases in links and landing pages (added 2026-12-09).

Each case is a small offline site served by ReplayClient, so the suite needs no network.
"""
import threading
from datetime import date
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest

from webtrust.capture import capture
from webtrust.makerchecker import assess
from webtrust.net import ReplayClient
from webtrust.scanner import scan

NOW = date(2026, 12, 9)
PLUMBER = ("<html><head><title>Ridgeway Plumbing | Columbus, OH</title></head><body><h1>Ridgeway Plumbing</h1>"
           "<p>Family plumbers serving Columbus since 1998. Water heaters, drains and repiping.</p>"
           "<a href='/contact'>Contact</a> <a href='/login'>Customer login</a></body></html>")
MS_LOGIN = ("<html><head><title>Sign in to your Microsoft account</title></head><body><h1>Microsoft</h1>"
            "<form action='next.php' method='post'><input name='loginfmt' type='email'>"
            "<input name='passwd' type='password'><button>Sign in</button></form></body></html>")
OWN_LOGIN = ("<html><head><title>Customer login | Ridgeway Plumbing</title></head><body><h1>Ridgeway Plumbing</h1>"
             "<form action='/session' method='post'><input name='email'><input name='pw' type='password'></form></body></html>")


def run(url, routes, **kw):
    client = ReplayClient(routes)
    return {r.id: r for r in scan(url, client, NOW, "desktop", **kw).results}


def site(**pages):
    return {u: {"text": h} for u, h in pages.items()}


# ---- the link

def test_text_before_at_hides_the_destination():
    res = run("https://www.chase.com@secure-login.example.top/", site(**{"https://secure-login.example.top/": "<p>hi</p>"}))
    assert res["U-U02"].is_gate


def test_bare_ip_and_odd_port():
    res = run("http://203.0.113.7:8443/x", site(**{"http://203.0.113.7:8443/x": "<p>hello there</p>"}))
    assert res["U-U01"].triggered and res["U-U03"].triggered


def test_email_in_link_plain_base64_and_placeholder():
    for url in ("https://a.example.com/r?email=jane.doe%40gmail.com",
                "https://a.example.com/r#amFuZS5kb2VAZ21haWwuY29t",          # base64 of the address
                "https://a.example.com/r?email=3mail@b.c"):                  # a kit's placeholder
        res = run(url, site(**{url.split("#")[0]: "<p>Loading your document</p>"}))
        assert res["U-U05"].triggered, url


def test_signin_words_in_host_only_off_brand():
    res = run("https://webmail-oauth.lygrunfeng.com/", site(**{"https://webmail-oauth.lygrunfeng.com/": "<p>x</p>"}))
    assert res["U-U06"].triggered
    res = run("https://secure.chase.com/", site(**{"https://secure.chase.com/": "<p>x</p>"}))
    assert not res["U-U06"].triggered
    res = run("https://loginwise.com/", site(**{"https://loginwise.com/": "<p>x</p>"}))   # a word inside a name is not a label
    assert not res["U-U06"].triggered


def test_uuid_is_not_a_one_off_token_but_a_random_slug_is():
    u1 = "https://a.example.com/orders/123e4567-e89b-12d3-a456-426614174000"
    u2 = "https://a.example.com/auth78503386/cpsesldyywnwcum8x2"
    assert not run(u1, site(**{u1: "<p>x</p>"}))["U-U09"].triggered
    assert run(u2, site(**{u2: "<p>x</p>"}))["U-U09"].triggered


def test_redirect_param_to_another_site():
    u = "https://news.example.com/out?url=https%3A%2F%2Fevil.example.net%2Flogin"
    assert run(u, site(**{u: "<p>x</p>"}))["U-U10"].triggered
    u = "https://news.example.com/out?next=/account"
    assert not run(u, site(**{u: "<p>x</p>"}))["U-U10"].triggered


# ---- deep pages

def test_brand_login_planted_in_an_upload_folder():
    url = "https://ridgewayplumbing.com/wp-content/uploads/2024/ms/index.html"
    res = run(url, site(**{"https://ridgewayplumbing.com/": PLUMBER, url: MS_LOGIN}))
    assert res["U-U07"].is_gate
    assert res["U-U04"].points == 3


def test_the_sites_own_login_page_is_not_planted():
    url = "https://ridgewayplumbing.com/login"
    res = run(url, site(**{"https://ridgewayplumbing.com/": PLUMBER, url: OWN_LOGIN}))
    assert not res["U-U07"].triggered
    assert not res["U-U04"].triggered


def test_wordpress_login_is_not_a_system_folder_page():
    url = "https://ridgewayplumbing.com/wp-login.php"
    res = run(url, site(**{"https://ridgewayplumbing.com/": PLUMBER, url: OWN_LOGIN}))
    assert not res["U-U04"].triggered


def test_old_domain_does_not_vouch_for_a_planted_page():
    from webtrust.checks.base import Ctx
    from webtrust.checks.domain import domain_age
    from webtrust.domains import parse_host
    from webtrust.extract import extract
    url = "https://ridgewayplumbing.com/wp-content/uploads/2024/ms/index.html"
    cap = capture(url, ReplayClient(site(**{"https://ridgewayplumbing.com/": PLUMBER, url: MS_LOGIN})), protocols=False, probes=False)
    cap.rdap = {"created": "2009-04-01"}
    ctx = Ctx(cap=cap, f=extract(cap), now=NOW, host=parse_host("ridgewayplumbing.com"), verticals=set())
    assert domain_age(ctx).points == 0


# ---- pages that don't behave

@pytest.mark.parametrize("status", [404, 500, 503])
def test_error_pages_give_a_cautious_verdict(status):
    url = "https://gone.example.com/"
    v = assess(url, ReplayClient({url: {"status": status, "text": "<h1>Error</h1>"}}), now=NOW, checker=False)
    assert v.shown not in ("Low risk",)


def test_empty_and_binary_bodies_do_not_crash():
    for body in ("   ", "%PDF-1.7\x00\x01binary", "<html><body></body></html>"):
        url = "https://odd.example.com/"
        v = assess(url, ReplayClient({url: {"text": body}}), now=NOW, checker=False)
        assert v.shown


def test_idn_uppercase_and_trailing_dot_hosts():
    for url in ("https://XN--PYPAL-4VE.COM/", "https://example.com./", "https://bücher.example/"):
        host = url.split("/")[2]
        res = run(url, site(**{url: "<p>hello</p>"}))
        assert "U-U01" in res, host


def test_anti_inspection_script():
    js = "<script>setInterval(function(){debugger;},100);document.onkeydown=function(e){if(e.keyCode==123){e.preventDefault()}}</script>"
    url = "https://x.example.com/"
    assert run(url, site(**{url: "<p>Claim your reward</p>" + js}))["U-B19"].triggered


# ---- what the browser sees

def _with_rendered(url, rendered, html="<div id=app></div>"):
    client = ReplayClient(site(**{url: html}))
    cap = capture(url, client, protocols=False, probes=False, render=False)
    cap.rendered = rendered
    return {r.id: r for r in scan(url, client, NOW, "desktop", cap=cap).results}


def test_runtime_requests_to_a_bot_are_a_gate():
    res = _with_rendered("https://claim.example.top/", {
        "static_words": 0, "rendered_words": 120, "use": True, "dialogs": [],
        "requests": [{"host": "api.telegram.org", "path": "/bot123/sendMessage", "method": "POST", "type": "fetch", "data": True},
                     {"host": "ipapi.co", "path": "/json", "method": "GET", "type": "fetch", "data": False}]})
    assert res["U-J02"].is_gate and res["U-J03"].triggered and res["U-J01"].triggered


def test_runtime_checks_are_skipped_without_a_browser():
    url = "https://plain.example.com/"
    res = run(url, site(**{url: "<p>hello</p>"}))
    assert "U-J02" not in res or res["U-J02"].triggered is None


def _chromium_available():
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            p.chromium.launch().close()
        return True
    except Exception:
        return False


@pytest.mark.skipif(not _chromium_available(), reason="Chromium for Playwright is not installed")
def test_render_sees_a_page_built_by_script(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text(
        "<html><head><title>Loading</title></head><body><div id=app></div><script>"
        "document.getElementById('app').innerHTML = '<h1>Wallet sync</h1><p>' + 'Enter your recovery phrase to restore access. '.repeat(12) + "
        "'</p><form><input name=seed_phrase><button>Restore</button></form>';"
        "fetch('https://api.telegram.org/bot1/sendMessage').catch(()=>{});</script></body></html>")
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(tmp_path)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("WEBTRUST_RENDER_ALLOW_PRIVATE", "1")
    from webtrust import render
    render._public.cache_clear()
    try:
        out = render.render_page(f"http://127.0.0.1:{server.server_port}/", "desktop", "<div id=app></div>")
        again = render.render_page(f"http://127.0.0.1:{server.server_port}/", "mobile", "<div id=app></div>")   # same browser, second context
    finally:
        server.shutdown()
    assert out["use"] and out["rendered_words"] > 60
    assert "seed_phrase" in out["html"]
    assert any(q["host"] == "api.telegram.org" for q in out["requests"])
    assert again["use"]
    assert render.render_page("http://127.0.0.1:1/", "desktop", "<p>" + "word " * 400 + "</p>") is None   # a full static page is not re-rendered


# ---- registration records over WHOIS

@pytest.mark.parametrize("text,created", [
    ("Domain Name: GOOGLE.ME\nCreation Date: 2008-06-13T17:17:40Z\nRegistry Expiry Date: 2027-06-13T17:17:40Z\n", "2008-06-13"),
    ("Domain:             google.it\nStatus:             ok\nCreated:            1999-12-10 00:00:00\n", "1999-12-10"),
    ("domain:        YANDEX.RU\ncreated:       1997-09-23T09:45:07Z\npaid-till:     2027-09-30T21:00:00Z\n", "1997-09-23"),
    ("Domain name:\n  example.co.uk\n    Registered on: 26-Nov-1996\n    Expiry date:  26-Nov-2027\n", "1996-11-26"),
    ("[Domain Name]  EXAMPLE.JP\n[Registered Date]  2001/02/03\n", "2001-02-03"),
])
def test_whois_creation_dates(text, created):
    from webtrust.whois import parse
    assert parse(text)["created"] == created


def test_whois_without_a_date_is_unknown():
    from webtrust.whois import parse
    assert parse("Domain: google.de\nStatus: connect\nChanged: 2018-03-12T21:44:25+01:00\n") is None


# ---- genuine young companies (regressions from a founder checking their own site, 2026-12-10)

def test_mail_on_a_sibling_domain_counts():
    url = "https://finlead.ai/"
    client = ReplayClient({url: {"text": "<p>Write to surya@finleadai.com</p>"}},
                          dns={"finlead.ai MX": [], "finleadai.com MX": ["10 mx.zoho.in"]})
    cap = capture(url, client, probes=False)
    res = {r.id: r for r in scan(url, client, NOW, "desktop", cap=cap).results}
    assert res["U-D12"].triggered is False and "finleadai.com" in res["U-D12"].evidence


def test_month_abbreviation_is_not_lending():
    from webtrust.checks.industry import detect_verticals
    assert "lending" not in detect_verticals("Updated Apr 3. Launched Apr 2026. Webinar Apr 20. Commission payouts for carriers.")
    assert "lending" in detect_verticals("Personal loans from 6.9% APR. Check your rate. Loans up to $50k. Low APR.")


# ---- personal and project sites (December's GitHub Pages false alarms)

PROJECT = ("<html><head><title>tinygrad notes</title></head><body><h1>Notes on autograd</h1>"
           "<p>Small experiments with automatic differentiation, written up as I go. Each post builds a tiny "
           "tensor library from scratch, adds one operation at a time, and checks the gradients against finite "
           "differences. The code is short on purpose so that every line can be read in one sitting. Topics so far "
           "include broadcasting rules, reverse-mode accumulation, memory reuse, and why some gradients vanish.</p>"
           '<form action="https://formspree.io/f/abc" method="post"><input name=\'email\'><textarea name=\'msg\'></textarea></form>'
           "<script>location.href='https://tinygradnotes.dev/'</script></body></html>")


def test_a_project_page_is_not_asked_for_a_business_identity():
    url = "https://tinygradnotes.github.io/"
    res = run(url, site(**{url: PROJECT}))
    for cid in ("U-L01", "U-A01", "U-A10", "U-P01"):
        assert res[cid].triggered is False, cid


def test_the_same_page_selling_something_is():
    url = "https://tinygradnotes.github.io/"
    res = run(url, site(**{url: PROJECT.replace("Notes on autograd", "Course: $49. Buy now")}))
    assert res["U-L01"].triggered and res["U-A10"].triggered


def test_formspree_contact_form_is_not_exfiltration_proof():
    url = "https://tinygradnotes.github.io/"
    assert not run(url, site(**{url: PROJECT}))["U-I07"].is_gate


def test_redirect_to_the_owners_own_domain():
    url = "https://tinygradnotes.github.io/"
    assert not run(url, site(**{url: PROJECT}))["U-T08"].triggered


# ---- a brand's icon on someone else's page (visual.py)

def _icon(seed, size=64):
    import base64 as b64
    import io as _io
    import random as _r

    from PIL import Image, ImageDraw
    rnd = _r.Random(seed)
    im = Image.new("RGB", (size, size), "white")
    d = ImageDraw.Draw(im)
    for _ in range(9):
        x, y = rnd.randrange(size), rnd.randrange(size)
        d.ellipse([x, y, x + rnd.randrange(8, size // 2), y + rnd.randrange(8, size // 2)],
                  fill=(rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)))
    buf = _io.BytesIO()
    im.save(buf, "PNG")
    return b64.b64encode(buf.getvalue()).decode(), buf.getvalue()


def _with_brand_cache(tmp_path, monkeypatch, brand_png):
    import json as _json
    import time as _time

    from webtrust import visual
    monkeypatch.setenv("WEBTRUST_HOME", str(tmp_path))
    ref = visual.hashes(brand_png)
    (tmp_path / "brand-icons.json").write_text(_json.dumps({"fetched": _time.time(), "brands": {"PayPal": [ref]}}))
    monkeypatch.setattr(visual, "_refs", None)


def test_a_copied_brand_icon_on_a_login_page_is_a_gate(tmp_path, monkeypatch):
    import base64 as b64
    import io as _io

    from PIL import Image
    b64png, raw = _icon(1)
    _with_brand_cache(tmp_path, monkeypatch, raw)
    # the kit's copy is resized and re-encoded, as kits often do
    im = Image.open(_io.BytesIO(raw)).resize((48, 48))
    buf = _io.BytesIO()
    im.save(buf, "PNG")
    url = "https://secure-account-help.example.top/"
    routes = {url: {"text": '<html><head><link rel="icon" href="/i.png"></head><body><form><input name=email>'
                            '<input type=password name=pw></form></body></html>'},
              "https://secure-account-help.example.top/i.png": {"b64": b64.b64encode(buf.getvalue()).decode()}}
    res = run(url, routes)
    assert res["U-I15"].is_gate, res["U-I15"].evidence


def test_an_unrelated_icon_does_not_match(tmp_path, monkeypatch):
    _, brand = _icon(1)
    other, _ = _icon(2)
    _with_brand_cache(tmp_path, monkeypatch, brand)
    url = "https://ridgewayplumbing.com/"
    routes = {url: {"text": PLUMBER.replace("<head>", '<head><link rel="icon" href="/i.png">')},
              "https://ridgewayplumbing.com/i.png": {"b64": other}}
    assert run(url, routes)["U-I15"].triggered is False


def test_flat_icons_are_never_compared(tmp_path, monkeypatch):
    import base64 as b64
    import io as _io

    from PIL import Image
    buf = _io.BytesIO()
    Image.new("RGB", (32, 32), (20, 90, 200)).save(buf, "PNG")
    _with_brand_cache(tmp_path, monkeypatch, buf.getvalue())
    url = "https://bluesquare.example.com/"
    routes = {url: {"text": '<html><head><link rel="icon" href="/i.png"></head><body>hi</body></html>'},
              "https://bluesquare.example.com/i.png": {"b64": b64.b64encode(buf.getvalue()).decode()}}
    assert run(url, routes)["U-I15"].triggered is False


def test_a_blank_page_still_needs_an_identity():
    url = "https://xsbx1dyj.yachts/"
    res = run(url, site(**{url: "<html><head><title>Loading</title></head><body><div id=root></div></body></html>"}))
    assert res["U-A10"].triggered


@pytest.mark.parametrize("label,generated", [
    ("xsbx1dyj", True), ("a48tqthd", True), ("2y7ey485", True), ("kcdcmdlt", True), ("vhnbcxen", True), ("mufttu6a", True),
    ("google", False), ("wikipedia", False), ("1password", False), ("nytimes", False), ("tcgplayer", False), ("web3auth", False),
    ("a16z", False), ("ridgewayplumbing", False),
])
def test_generated_domain_names(label, generated):
    from webtrust.checks.domain import random_label
    assert random_label(label) is generated
