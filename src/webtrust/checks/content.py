"""Content & claims and Behaviour & code checks."""
from __future__ import annotations

import re
from urllib.parse import urlparse

from ..domains import parse_host
from .base import GATE, Ctx, check, claims, clear, hit, quote, rx, unknown

URGENCY = rx(r"\bonly\s+\d+\s+(?:left|remaining|spots?|seats?|units?|items?)\b", r"\bhurry\b", r"\boffer\s+(?:ends|expires)\b",
             r"\bact\s+(?:now|fast)\b", r"\btoday\s+only\b", r"\blast\s+chance\b", r"\bexpires?\s+in\s+\d+\s+(?:minutes|hours)\b",
             r"\bimmediately\b.{0,40}\b(?:suspend|lock|clos|terminat)", r"\bwithin\s+(?:24|48)\s+hours\b.{0,60}\b(?:suspend|fee|penalt|lock|clos)")
CELEB = rx(r"\bas seen on (?:shark tank|dragons'? den|oprah|good morning america|dr\.? oz)\b", r"\bshark tank\b",
           r"\b(?:elon musk|oprah winfrey|jeff bezos|bill gates|warren buffett|mark cuban|kevin o'?leary|taylor swift|dolly parton)\b.{0,60}\b(?:invest|recommend|endorse|backed|reveals|secret|gummies|platform)")
GOV = rx(r"\bgovernment[- ]approved\b", r"\bIRS[- ](?:approved|partner|authorized)\b", r"\bofficial (?:government|federal|state) (?:program|website|portal)\b",
         r"\bfederally (?:approved|backed) program\b", r"\bapproved by the (?:IRS|federal government|treasury)\b")
PLACEHOLDER = rx(r"\blorem ipsum\b", r"\bsample page\b", r"\bjust another wordpress site\b", r"\bthis is an example page\b",
                 r"\bhello world!\b", r"\bproduct title here\b")
SENSITIVE_NAMES = re.compile(r"ssn|social.?security|seed|mnemonic|recovery.?phrase|secret.?phrase|private.?key|otp|one.?time|2fa|"
                             r"verification.?code|pin\b|atm.?pin|routing|account.?number|online.?banking", re.I)
CARD_NAMES = re.compile(r"card.?number|cc.?num|cardnumber|ccnumber|cc-number|cvv|cvc|csc|security.?code|exp(?:iry|iration)?.?date|cc-exp", re.I)


def _inputs(c: Ctx):
    for fm in c.f.forms:
        for i in fm["inputs"]:
            yield fm, i, " ".join((i["name"], i["id"], i["placeholder"], i["autocomplete"]))


# ---------------------------------------------------------------- Content & claims

@check("U-C01")
def placeholder(c: Ctx):
    h = claims(c.text, PLACEHOLDER, 1)
    return hit(2, quote(h)) if h else clear()


@check("U-C03")
def cross_page_contradictions(c: Ctx):
    since = sorted(set(c.f.since_years))
    if len(since) >= 2 and since[-1] - since[0] >= 3:
        return hit(3, f"different founding years: {', '.join(map(str, since))}")
    return clear()


@check("U-C04")
def low_specificity(c: Ctx):
    if c.f.word_count < 300:
        return None
    specifics = len(re.findall(r"\b\d{3,}\b|\b(?:19|20)\d{2}\b|\b[A-Z][a-z]+ [A-Z][a-z]+\b", c.text))
    rate = specifics / (c.f.word_count / 1000)
    return hit(1, f"{rate:.0f} specifics per 1,000 words") if rate < 8 else clear()


@check("U-C05")
def urgency(c: Ctx):
    h = claims(c.text, URGENCY)
    return hit(2, quote(h)) if h else clear()


@check("U-C07")
def random_counters(c: Ctx):
    js = c.f.all_js
    if re.search(r"Math\.random\(\)[^;]{0,120}(?:viewing|watching|people|visitors|online|in stock|left)", js, re.I) or \
       re.search(r"(?:viewing|watching|people|visitors)[^;]{0,120}Math\.random", js, re.I):
        return hit(3, "\"people viewing\" or stock numbers generated with Math.random")
    return clear()


@check("U-C08")
def fake_popups(c: Ctx):
    js = c.f.all_js
    if re.search(r"(?:just|recently)\s+(?:purchased|bought|ordered|signed up|invested|withdrew)", js, re.I) and \
       re.search(r"\[[^\]]{0,400}(?:\"|')[A-Z][a-z]+(?: from| in)? [A-Z][a-z]+", js):
        return hit(3, "purchase pop-ups cycle a fixed list of names in the page script")
    if re.search(r"salespop|fomo\.com|provesource|useproof|notifyvisitors|recent-sales-pop", js + " ".join(c.f.script_hosts), re.I):
        return hit(2, "uses a fake-social-proof pop-up plugin")
    return clear()


@check("U-C09")
def fake_seals(c: Ctx):
    from ..extract import SEAL_ISSUERS
    if not c.f.seals:
        return None
    bad = [s for s in c.f.seals if not any(s["linked_to"].endswith(i) for i in SEAL_ISSUERS)]
    if not bad:
        return clear()
    b = bad[0]
    # A seal that links to a third site posing as the issuer is fabricated. A plain seal image is
    # common on real sites too (badges copied from an accreditation e-mail), so it only adds weight.
    to = b["linked_to"]
    if to and parse_host(to).site != c.host.site and any(k in to for k in ("bbb", "norton", "mcafee", "trust", "verif", "seal", "secure")):
        return hit(GATE, f"\"{b['label']}\" seal links to {to}, which is not the issuer")
    return hit(1, f"\"{b['label']}\" seal is a plain image" + (f" linking to {to}" if to else ""))


@check("U-C10")
def as_seen_on(c: Ctx):
    if not re.search(r"\bas (?:seen|featured) (?:on|in)\b", c.low):
        return None
    news = [a for a in c.f.links_external if re.search(r"forbes|nytimes|wsj|cnn|cnbc|bloomberg|reuters|techcrunch|usatoday|fox|nbc|abc|cbs|businessinsider|yahoo", a)]
    return clear() if news else hit(1, "\"as seen on\" with no link to any article")


@check("U-C11")
def hard_coded_ratings(c: Ctx):
    html = "\n".join(c.cap.pages.values())
    agg = re.search(r'"aggregateRating"\s*:\s*\{[^}]*"ratingValue"\s*:\s*"?([\d.]+)', html)
    widgets = re.search(r"trustpilot|yotpo|judge\.me|stamped\.io|reviews\.io|okendo|loox|bazaarvoice|google.com/maps|birdeye|podium", html, re.I)
    if agg and not widgets and not re.search(r'"review"\s*:\s*\[', html):
        return hit(2, f"schema.org rating {agg.group(1)} with no reviews behind it")
    m = re.search(r"\b(4\.[89]|5\.0)\s*(?:/\s*5|out of 5|stars?)\b.{0,40}\b(\d{1,3}(?:,\d{3})+|\d{3,})\s+(?:reviews|ratings)", c.text, re.I)
    if m and not widgets:
        return hit(2, f"\"{m.group(0)[:60]}\" written into the page, no review platform loaded")
    return clear()


@check("U-C12")
def non_us_locale(c: Ctx):
    lang_bad = bool(c.f.lang) and not c.f.lang.startswith("en")
    cur = len(re.findall(r"[£€₹₦₱]|\bRs\.?\s?\d", c.text))
    if lang_bad or cur >= 3:
        return hit(1, f"lang={c.f.lang or 'unset'}" + (f", {cur} non-dollar prices" if cur >= 3 else ""))
    return clear()


@check("U-C13")
def hidden_text(c: Ctx):
    html = "\n".join(c.cap.pages.values())
    blocks = re.findall(r"<(?:div|p|span)[^>]+style=\"[^\"]*(?:display\s*:\s*none|font-size\s*:\s*0|left\s*:\s*-\d{4,}px)[^\"]*\"[^>]*>([^<]{300,})", html, re.I)
    return hit(1, f"{len(blocks)} hidden text blocks") if blocks else clear()


@check("U-C14")
def dead_social(c: Ctx):
    dead = [a for a in c.f.anchors if a["host"].replace("www.", "") in ("facebook.com", "instagram.com", "twitter.com", "x.com", "linkedin.com", "youtube.com", "tiktok.com")
            and urlparse(a["href"]).path.strip("/") in ("", "home")]
    html = c.cap.home_html.lower()
    hash_social = len(re.findall(r"<a[^>]+href=\"#\"[^>]*>\s*<i[^>]+(?:facebook|instagram|twitter|linkedin|youtube)", html))
    if dead or hash_social >= 2:
        return hit(2, f"{len(dead) + hash_social} social icons go nowhere")
    return clear()


@check("U-C16")
def tiny_site(c: Ctx):
    internal = {urlparse(u)._replace(query="", fragment="").geturl().rstrip("/") for u in c.f.links_internal}
    if len(internal) <= 5 and re.search(r"\b(?:nationwide|across the (?:us|country|united states)|all 50 states|leading|largest)\b", c.low):
        return hit(1, f"{len(internal)} internal pages for a firm claiming national scale")
    return clear()


@check("U-C17")
def celebrity(c: Ctx):
    h = claims(c.text, CELEB, 2)
    return hit(3, quote(h)) if h else clear()


@check("U-C18")
def gov_claims(c: Ctx):
    h = [x for x in claims(c.text, GOV, 2) if not re.search(r"\b(?:not|no|believing|disclaimer|affiliated|neither)\b", x, re.I)]
    gov_link = any(urlparse(u).hostname and urlparse(u).hostname.endswith(".gov") for u in c.f.links_external)
    if h and not gov_link and not c.host.registrable.endswith(".gov"):
        return hit(GATE, quote(h))
    return clear()


# ---------------------------------------------------------------- Behaviour & code

@check("U-B01")
def sensitive_fields(c: Ctx):
    for fm, i, blob in _inputs(c):
        if re.search(r"seed|mnemonic|recovery.?phrase|secret.?phrase|private.?key", blob, re.I) or \
           (i["type"] == "textarea" and re.search(r"12|24 words|phrase", fm["text"])):
            return hit(GATE, f"asks for a crypto seed phrase or private key ({i['name'] or i['placeholder']})")
    for fm in c.f.forms:
        blobs = [" ".join((i["name"], i["id"], i["placeholder"], i["autocomplete"])) for i in fm["inputs"]]
        ssn = any(re.search(r"ssn|social.?security", b, re.I) for b in blobs)
        card = any(CARD_NAMES.search(b) for b in blobs)
        bank = any(re.search(r"online.?banking|bank.?(?:user|login|password)|routing", b, re.I) for b in blobs)
        otp = any(re.search(r"\botp\b|one.?time|verification.?code|2fa|sms.?code", b, re.I) for b in blobs)
        pin = any(re.search(r"\b(?:atm.?)?pin\b", b, re.I) for b in blobs)
        if sum([ssn, card, bank, pin]) >= 2 or (card and pin) or (bank and otp):
            return hit(GATE, "one form asks for " + ", ".join(n for n, v in (("SSN", ssn), ("card", card), ("bank login", bank), ("PIN", pin), ("one-time code", otp)) if v))
    return clear()


@check("U-B02")
def form_destination(c: Ctx):
    for fm in c.f.forms:
        sensitive = any(i["type"] == "password" or CARD_NAMES.search(i["name"] + i["autocomplete"]) or SENSITIVE_NAMES.search(i["name"]) for i in fm["inputs"])
        ah = fm["action_host"]
        if re.search(r"api\.telegram\.org|discord(?:app)?\.com/api/webhooks", fm["action"]):
            return hit(GATE, f"form sends data to {fm['action'][:60]}")
        if sensitive and ah and parse_host(ah).site != c.host.site and not re.search(r"stripe|paypal|shopify|braintree|adyen|square|auth0|okta|google|microsoft|apple|amazon", ah):
            return hit(GATE, f"login or payment form posts to {ah}")
    if re.search(r"api\.telegram\.org/bot|discord(?:app)?\.com/api/webhooks", c.f.all_js):
        return hit(GATE, "page script sends data to a Telegram bot or Discord webhook")
    return clear() if c.f.forms else None


@check("U-B03")
def raw_card_fields(c: Ctx):
    raw = [i for fm, i, b in _inputs(c) if re.search(r"card.?number|cc.?num|cardnumber|ccnumber|cc-number", b, re.I)]
    if not raw:
        return None
    return hit(3, "card number typed straight into the page, not a processor's secure frame") if not c.f.processors else hit(1, "card fields alongside " + ", ".join(c.f.processors))


@check("U-B04")
def processor(c: Ctx):
    return hit(-1, ", ".join(c.f.processors)) if c.f.processors else clear()


@check("U-B06")
def irreversible_payment(c: Ctx):
    # Being told to pay a fee, fine or bill in gift cards, or to send the card codes: not a shop that sells them.
    gift = claims(c.text, rx(r"\b(?:fee|fine|bill|tax|taxes|bail|balance|penalty|deposit|invoice)\b.{0,60}\b(?:in|with|using|via|by)\s+(?:\w+\s+){0,2}gift ?cards?\b",
                              r"\b(?:itunes|google play|steam|apple|amazon|target|walmart|ebay)\s+(?:gift )?cards?\b.{0,80}\b(?:send|share|text|email|provide|read)\b.{0,30}\b(?:codes?|numbers?|pins?|photos?|pictures?)\b",
                              r"\b(?:send|share|text|email)\s+(?:us\s+)?(?:the\s+)?(?:gift ?card)\s+(?:codes?|numbers?|pins?)\b",
                              r"\bgift ?cards? (?:as|for) (?:payment|the fee|the fine)\b"), 1)
    if gift:
        return hit(GATE, quote(gift))
    if c.f.crypto_addresses and re.search(r"\b(?:send|deposit|pay|transfer)\b", c.low):
        return hit(GATE, f"payment to crypto address {c.f.crypto_addresses[0][:14]}…")
    p2p = claims(c.text, rx(r"\b(?:pay|payment|send|deposit)\b.{0,50}\b(?:zelle|cash ?app|venmo|wire transfer|western union|moneygram)\b",
                             r"\b(?:zelle|cash ?app|venmo)\b.{0,30}\b(?:only|accepted|payments?)\b"), 1)
    if p2p or c.f.cashtags:
        return hit(3, quote(p2p) if p2p else f"Cash App tag {c.f.cashtags[0]}")
    return clear()


@check("U-B07")
def aba_checksum(c: Ctx):
    if not c.f.routing_numbers:
        return None
    for r in c.f.routing_numbers:
        d = list(map(int, r))
        if (3 * (d[0] + d[3] + d[6]) + 7 * (d[1] + d[4] + d[7]) + (d[2] + d[5] + d[8])) % 10:
            return hit(GATE, f"routing number {r} fails its check digit")
    return clear(c.f.routing_numbers[0])


@check("U-B08")
def anti_inspection(c: Ctx):
    js = c.f.all_js + c.cap.home_html[:200000]
    hits = []
    if re.search(r"contextmenu[^;]{0,80}(?:preventDefault|return false)|oncontextmenu\s*=\s*[\"']?return false", js, re.I):
        hits.append("right-click blocked")
    if re.search(r"keyCode\s*==+\s*123|key\s*==+\s*['\"]F12|devtools|debugger;\s*}|setInterval\([^)]*debugger", js):
        hits.append("developer tools detected or blocked")
    if re.search(r"onselectstart\s*=\s*[\"']?return false|user-select\s*:\s*none[^}]{0,40}body", js, re.I):
        hits.append("text selection blocked")
    return hit(2, ", ".join(hits)) if hits else clear()


@check("U-B09")
def obfuscation(c: Ctx):
    js = c.f.inline_js
    if re.search(r"eval\(function\(p,a,c,k,e,[rd]\)", js) or re.search(r"(?:atob|unescape)\(\s*['\"][A-Za-z0-9+/=%]{800,}", js) \
       or re.search(r"\\x[0-9a-f]{2}(?:\\x[0-9a-f]{2}){200,}", js, re.I):
        return hit(1 if c.f.word_count > 500 else 2, "heavily obfuscated inline script")
    return clear()


@check("U-B10")
def browser_locker(c: Ctx):
    js = c.f.all_js
    signs = [s for s, p in (("full-screen takeover", r"requestFullscreen|webkitRequestFullScreen"),
                            ("back button trapped", r"history\.pushState[^;]{0,80};[^}]{0,200}(?:onpopstate|popstate)"),
                            ("leave-page blocking", r"onbeforeunload\s*="),
                            ("alarm audio", r"new Audio\([^)]*\)[^;]{0,60}\.(?:loop|play)"),
                            ("repeated alerts", r"(?:while\s*\(\s*true|setInterval)[^}]{0,120}alert\("))
             if re.search(p, js, re.I)]
    # Video players and editors legitimately go full screen and warn before leaving; a locker also
    # sounds an alarm or loops alerts. Only page-owned script counts for the gate.
    loud = {"alarm audio", "repeated alerts"} & set(signs)
    if len(signs) >= 2 and loud and re.search(r"requestFullscreen|alert\(|new Audio", c.f.inline_js):
        return hit(GATE, ", ".join(signs))
    if len(signs) >= 2:
        return hit(1, ", ".join(signs))
    return clear()


@check("U-B11")
def auto_download(c: Ctx):
    exe = r"([^'\" >;]+\.(?:exe|msi|apk|dmg|mobileconfig|scr|bat|vbs))(?:[?#'\" ;]|$)"
    # A meta refresh, or a page-level script line that sends the visitor straight to an installer.
    refresh = re.findall(r"url=\s*['\"]?" + exe, c.f.meta.get("refresh", ""), re.I)
    top = re.findall(r"^\s*(?:window\.|document\.|top\.)?location(?:\.href)?\s*=\s*['\"]" + exe, c.f.inline_js, re.I | re.M)
    if refresh or top:
        target = (refresh or top)[0]
        th = urlparse(target).hostname if target.startswith("http") else None
        foreign = th and parse_host(th).registrable != c.host.registrable
        # A software vendor starting its own installer is normal; an installer pushed from elsewhere,
        # or by a young or free-hosted site, is the drive-by pattern.
        if foreign or c.young() or c.host.shared_platform:
            return hit(GATE, f"starts downloading {target[-50:]}")
        return hit(2, f"starts downloading its own installer {target[-40:]}")
    # Download buttons in a site's bundled code are common; on their own they are a weak sign.
    bundled = re.findall(r"location(?:\.href)?\s*=\s*['\"]" + exe, c.f.all_js, re.I)
    if bundled and not any(parse_host(urlparse(t).hostname or "").site == c.host.site for t in bundled if t.startswith("http")):
        return hit(1, f"script can redirect to {bundled[0][-40:]}")
    return clear()


@check("U-B12")
def off_store_apps(c: Ctx):
    links = [a["href"] for a in c.f.anchors if re.search(r"\.(?:apk|mobileconfig|ipa)(?:\?|$)|testflight\.apple\.com|itms-services://", a["href"], re.I)]
    return hit(3, f"app offered as {links[0][-50:]}") if links else clear()


@check("U-B13")
def notif_prompt(c: Ctx):
    if re.search(r"Notification\.requestPermission|pushManager\.subscribe|OneSignal|pushengage|izooto|webpushr", c.f.all_js + " ".join(c.f.script_hosts), re.I):
        return hit(1, "asks for push-notification permission")
    return clear()


@check("U-B14")
def raw_ip_scripts(c: Ctx):
    ips = [h for h in c.f.script_hosts if re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", h)]
    return hit(2, f"script loaded from {ips[0]}") if ips else clear()


@check("U-B15")
def tracking_ids(c: Ctx):
    return hit(0, ", ".join(c.f.tracking_ids[:5])) if c.f.tracking_ids else clear()


@check("U-B16")
def shared_fingerprint(c: Ctx):
    store = c.history
    if store is None:
        return None
    keys = [f"track:{t}" for t in c.f.tracking_ids] + [f"phone:{p}" for p in c.f.phones] + [f"crypto:{a}" for a in c.f.crypto_addresses]
    m = store.flagged_match(keys, exclude_site=c.host.site)
    return hit(GATE, f"{m['key']} also appears on flagged site {m['site']}") if m else clear()


@check("U-B18")
def wallet_prompt(c: Ctx):
    js = c.f.all_js
    if re.search(r"eth_requestAccounts|ethereum\.enable\(\)|wallet_requestPermissions|web3modal|walletconnect", js, re.I):
        if re.search(r"(?:window\.onload|DOMContentLoaded|addEventListener\(['\"]load)[^}]{0,300}(?:eth_requestAccounts|connect)", js, re.I):
            return hit(3, "asks to connect a wallet as soon as the page loads")
        return hit(1, "wallet connection code present")
    return None if "crypto" not in c.verticals and "investing" not in c.verticals else clear()
