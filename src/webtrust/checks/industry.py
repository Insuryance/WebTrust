"""US industry packs. A pack runs only when the page text matches its vertical."""
from __future__ import annotations

import re
from typing import Set

from .base import GATE, Ctx, check, claims, clear, hit, quote, rx

VERTICALS = {
    "investing": r"\b(?:invest(?:ing|ment|or)s?|trading|portfolio|returns?|staking|forex|bitcoin|crypto(?:currency)?|stocks?|brokerage|wealth management)\b",
    "crypto": r"\b(?:bitcoin|ethereum|crypto(?:currency)?|usdt|wallet|defi|nft|airdrop|token|staking|blockchain)\b",
    "banking": r"\b(?:checking account|savings account|debit card|online banking|routing number|direct deposit|money transfer|remittance|send money|neobank)\b",
    "lending": r"\b(?:loans?|apr|credit score|credit repair|debt relief|debt settlement|mortgage|refinanc\w*|student loan|cash advance|payday)\b",
    "shop": r"\b(?:add to cart|checkout|free shipping|shop now|in stock|out of stock|sale price|compare at|our products|shopping cart)\b",
    "jobs": r"\b(?:job openings?|we(?:'re| are) hiring|apply now|careers|remote job|work from home|recruit(?:er|ing|ment)|salary)\b",
    "rentals": r"\b(?:for rent|rental|lease|landlord|tenant|bedroom|sq\.? ?ft|apartment|property management)\b",
    "techsupport": r"\b(?:tech(?:nical)? support|virus|malware|antivirus|computer (?:is )?(?:locked|infected)|remote (?:assistance|support)|help ?desk|printer support)\b",
    "charity": r"\b(?:donate|donation|501\(c\)\(3\)|charity|nonprofit|non-profit|relief fund|fundraiser)\b",
    "health": r"\b(?:pharmacy|prescription|rx|medication|pills?|supplement|weight loss|viagra|cialis|ozempic|semaglutide|tirzepatide)\b",
}


def detect_verticals(text: str) -> Set[str]:
    low = text.lower()
    out = set()
    for v, pat in VERTICALS.items():
        if len(re.findall(pat, low)) >= 3:
            out.add(v)
    return out


def _in(c: Ctx, *vs) -> bool:
    return any(v in c.verticals for v in vs)


def phrase(c: Ctx, pats, points, *verticals, n=2):
    if verticals and not _in(c, *verticals):
        return None
    h = claims(c.text, pats, n)
    return hit(points, quote(h)) if h else clear()


# ---------------------------------------------------------------- Investing & crypto
BROKER = re.compile(r"\b(?:broker-dealer|member\s+FINRA|member\s+SIPC|registered investment advis[eo]r|RIA)\b", re.I)


@check("INV-01")
def brokercheck(c: Ctx):
    if not BROKER.search(c.text):
        return None
    has = any("brokercheck.finra.org" in a["href"] for a in c.f.anchors)
    return clear() if has else hit(3, "says it is a FINRA member or broker-dealer, with no BrokerCheck link")


@check("INV-03")
def form_crs(c: Ctx):
    if not BROKER.search(c.text):
        return None
    return clear() if re.search(r"form crs|relationship summary", c.low) else hit(2, "no Form CRS / relationship summary")


@check("INV-04")
def sec_approved(c: Ctx):
    return phrase(c, rx(r"\bSEC[- ](?:approved|certified|endorsed|guaranteed)\b", r"\bapproved by the SEC\b",
                        r"\bgovernment[- ](?:backed|guaranteed) (?:returns|investment|profits)\b"), GATE, "investing", "crypto")


@check("INV-05")
def guaranteed_returns(c: Ctx):
    # Fixed periodic returns are the scam's signature; "guaranteed ROI" alone is common marketing talk.
    strong = phrase(c, rx(r"\bguaranteed\s+(?:daily|weekly|monthly|fixed)\s+(?:returns?|profits?|income|roi)\b",
                          r"\b\d{1,3}(?:\.\d+)?\s?%\s+(?:daily|per day|weekly|per week)\s+(?:returns?|profits?|roi|interest)\b",
                          r"\b(?:risk[- ]free|zero[- ]risk|no[- ]risk)\s+(?:investment|returns?|profits?|trading)\b",
                          r"\bdouble your (?:money|bitcoin|crypto|investment)\b"), GATE, "investing", "crypto")
    if strong is None or strong.triggered:
        return strong
    weak = phrase(c, rx(r"\bguaranteed\s+(?:returns?|profits?|income)\b"), 3, "investing", "crypto")
    return weak


@check("INV-06")
def deposit_tiers(c: Ctx):
    return phrase(c, rx(r"\bVIP\s*(?:level|tier)\s*\d", r"\breferral (?:commission|bonus) (?:of )?\d{1,2}\s?% (?:of|on) (?:their|your referrals?'?) deposits?\b",
                        r"\b(?:bronze|silver|gold|platinum|diamond) plan\b.{0,80}\bminimum deposit\b"), 3, "investing", "crypto")


@check("INV-07")
def withdrawal_fee(c: Ctx):
    return phrase(c, rx(r"\b(?:withdrawal|withdraw)\b.{0,60}\b(?:pay|deposit)\b.{0,40}\b(?:tax|fee|commission|clearance|unlock)\b.{0,30}\b(?:first|before)\b",
                        r"\b(?:pay|deposit) (?:the )?(?:tax|clearance fee|unlock fee) (?:to|before you can) withdraw"), GATE, "investing", "crypto")


@check("INV-08")
def pasted_wallet(c: Ctx):
    if not _in(c, "investing", "crypto"):
        return None
    if c.f.crypto_addresses and re.search(r"\bdeposit\b", c.low) and not re.search(r"\bcustod(?:y|ian)\b", c.low):
        return hit(3, f"deposit address {c.f.crypto_addresses[0][:14]}… with no custodian named")
    return clear()


@check("INV-09")
def fake_profits(c: Ctx):
    if not _in(c, "investing", "crypto"):
        return None
    if re.search(r"(?:profit|balance|earning|withdraw|payout)[^;]{0,120}Math\.random|Math\.random[^;]{0,120}(?:profit|balance|earning|payout|withdraw)", c.f.all_js, re.I):
        return hit(GATE, "profit or payout numbers are produced by Math.random in the page")
    return clear()


@check("INV-10")
def offshore_only(c: Ctx):
    if not _in(c, "investing", "crypto"):
        return None
    off = re.search(r"\b(?:FSA (?:of )?Seychelles|Seychelles Financial Services|VFSC|Vanuatu Financial|SVG ?FSA|St\.? Vincent|IFSC Belize|FSC Mauritius|Comoros|Anjouan|Labuan FSA|Marshall Islands)\b", c.text)
    us = re.search(r"\b(?:SEC|FINRA|CFTC|NFA|FinCEN)\b", c.text)
    if off and not us:
        return hit(3, f"regulated only by {off.group(0)}")
    return clear()


@check("INV-11")
def no_kyc(c: Ctx):
    return phrase(c, rx(r"\bno\s+KYC\b", r"\bno\s+(?:ID|identity|verification)\s+(?:needed|required)\b", r"\banonymous (?:trading|accounts?)\b"), 3, "investing", "crypto")


@check("INV-14")
def clearing_firm(c: Ctx):
    if not BROKER.search(c.text) or "investing" not in c.verticals:
        return None
    return clear() if re.search(r"clearing (?:firm|broker|services)|cleared through|custodian", c.low) else hit(1, "broker with no clearing firm named")


@check("INV-15")
def bot_profits(c: Ctx):
    return phrase(c, rx(r"\b(?:AI|quantum|automated|smart)[- ](?:trading )?(?:bot|robot|system|algorithm)\b.{0,80}\b(?:profit|returns?|earn|\d+\s?%)",
                        r"\bcopy (?:our|my) (?:signals|trades)\b.{0,60}\b(?:profit|\d+\s?%)"), 3, "investing", "crypto")


@check("INV-17")
def drainer(c: Ctx):
    if re.search(r"setApprovalForAll|increaseAllowance|\bpermit2?\b\s*\(|signTypedData_v4[^;]{0,200}(?:Permit|spender)|seaport.{0,40}fulfill", c.f.all_js):
        if _in(c, "crypto", "investing") or re.search(r"claim|airdrop|mint", c.low):
            return hit(GATE, "requests token approval or permit signatures (wallet-drainer pattern)")
    return None if not _in(c, "crypto") else clear()


@check("INV-19")
def app_off_store(c: Ctx):
    if not _in(c, "investing", "crypto"):
        return None
    links = [a["href"] for a in c.f.anchors if re.search(r"\.apk(?:\?|$)|testflight\.apple\.com|\.mobileconfig|itms-services", a["href"], re.I)]
    return hit(3, f"trading app offered as {links[0][-40:]}") if links else clear()


@check("INV-20")
def recovery(c: Ctx):
    h = claims(c.text, rx(r"\b(?:recover|retrieve|get back)\b.{0,40}\b(?:lost|stolen|scammed)\b.{0,30}\b(?:funds|crypto|bitcoin|money)\b",
                          r"\b(?:crypto|fund|scam|asset) recovery (?:service|experts?|specialists?|agency)\b"), 2)
    return hit(GATE, quote(h)) if h else None


# ---------------------------------------------------------------- Banking & payments

@check("BANK-02")
def fdic_no_partner(c: Ctx):
    if not re.search(r"\bFDIC[- ]insured\b|\binsured by the FDIC\b", c.text):
        return None
    if re.search(r"\bMember FDIC\b|\bBank,? N\.A\.|banking services (?:are )?provided by|issued by [A-Z][A-Za-z ]+ Bank|in partnership with [A-Z][A-Za-z ]+ Bank|pass-through", c.text):
        return clear()
    why = "claims FDIC insurance but names no bank and isn't marked Member FDIC"
    return hit(GATE if (c.young() or c.takes_secrets() or c.host.shared_platform) else 3, why)


@check("BANK-04")
def mt_licences(c: Ctx):
    if not re.search(r"\b(?:send money|money transfer|remittance|wire money|digital wallet|p2p payments?)\b", c.low):
        return None
    return clear() if re.search(r"\bNMLS\b|money transmitter licen[cs]e|licensed as a money transmitter|state licen[cs]es", c.text, re.I) else hit(2, "moves money but lists no NMLS ID or state licences")


@check("BANK-06")
def disclosures(c: Ctx):
    if "banking" not in c.verticals:
        return None
    return clear() if re.search(r"fee schedule|account agreement|deposit agreement|terms of service|truth in savings|error resolution", c.low) else hit(1, "no fee schedule or account agreement")


@check("BANK-07")
def card_issuer(c: Ctx):
    m = re.search(r"issued by ([A-Z][A-Za-z&.,' ]{2,40}(?:Bank|N\.A\.)),?.{0,60}(?:Visa|Mastercard)", c.text)
    return hit(-1, m.group(0)[:100]) if m else None


@check("BANK-08")
def overreaching_login(c: Ctx):
    for fm in c.f.forms:
        b = " ".join(i["name"] + " " + i["placeholder"] for i in fm["inputs"]).lower()
        if re.search(r"ssn|social", b) and re.search(r"card", b) and re.search(r"\bpin\b", b):
            return hit(GATE, "one form asks for SSN, card number and PIN")
    return None if "banking" not in c.verticals else clear()


@check("BANK-09")
def raw_bank_login(c: Ctx):
    if "banking" not in c.verticals and "lending" not in c.verticals:
        return None
    if re.search(r"cdn\.plaid\.com|link\.plaid|mx\.com/connect|finicity|teller\.io|yodlee", c.f.all_js + " ".join(c.f.script_hosts)):
        return hit(-1, "links bank accounts through an aggregator")
    for fm in c.f.forms:
        t = fm["text"] + " " + " ".join(i["name"] + i["placeholder"] for i in fm["inputs"])
        if re.search(r"online banking|bank (?:user ?name|login|password)|your bank'?s? (?:login|password)", t, re.I) and any(i["type"] == "password" for i in fm["inputs"]):
            return hit(3, "asks for your online-banking username and password directly")
    return clear()


@check("BANK-10")
def safe_account(c: Ctx):
    h = claims(c.text, rx(r"\b(?:move|transfer)\b.{0,40}\b(?:to a )?(?:safe|secure|protected)\s+account\b", r"\bsafe account\b",
                          r"\bverify your account by (?:sending|transferring|depositing)\b"), 2)
    return hit(GATE, quote(h)) if h else None


# ---------------------------------------------------------------- Loans & credit

@check("LEND-01")
def apr(c: Ctx):
    if "lending" not in c.verticals:
        return None
    rate = re.search(r"\b(?:rates?|interest)\b.{0,30}\b\d{1,2}(?:\.\d{1,3})?\s?%", c.text, re.I)
    if not rate:
        return None
    return clear() if re.search(r"\bAPR\b|annual percentage rate", c.text, re.I) else hit(2, f"\"{rate.group(0)}\" with no APR")


@check("LEND-02")
def guaranteed_approval(c: Ctx):
    return phrase(c, rx(r"\bguaranteed (?:loan )?approval\b", r"\b(?:100\s?%|instant) approval\b.{0,40}\b(?:bad credit|no credit)\b",
                        r"\bno credit check\b.{0,40}\bguaranteed\b"), 3, "lending")


@check("LEND-03")
def upfront_loan_fee(c: Ctx):
    return phrase(c, rx(r"\b(?:insurance|processing|activation|origination|transfer|first payment)\s+fee\b.{0,60}\bbefore\b.{0,30}\b(?:loan|funds?|disburse)",
                        r"\bpay (?:the )?(?:fee|deposit)\b.{0,40}\b(?:gift ?cards?|zelle|cash ?app|wire)\b.{0,40}\bloan\b"), GATE, "lending")


@check("LEND-04")
def nmls_mortgage(c: Ctx):
    if not re.search(r"\bmortgage (?:lender|broker|loans?|rates)\b|\bhome loans?\b|\brefinanc", c.low):
        return None
    return clear() if re.search(r"\bNMLS\s*(?:ID|#|No\.?)?\s*:?\s*\d{3,}", c.text, re.I) else hit(3, "mortgage lender with no NMLS ID")


@check("LEND-06")
def credit_repair_upfront(c: Ctx):
    if not re.search(r"\bcredit repair\b", c.low):
        return None
    h = claims(c.text, rx(r"\b(?:setup|set-up|first work|enrollment|audit|initial)\s+fee\b", r"\bpay (?:upfront|in advance|before we start)\b",
                          r"\$\d+\s+(?:upfront|up front|to get started)\b"), 2)
    return hit(GATE, quote(h)) if h else clear()


@check("LEND-07")
def credit_repair_terms(c: Ctx):
    if not re.search(r"\bcredit repair\b", c.low):
        return None
    return clear() if re.search(r"three.?day|3.?day|right to cancel|cancel (?:this|the) contract", c.low) else hit(2, "credit repair with no 3-day cancellation right mentioned")


@check("LEND-08")
def cpn(c: Ctx):
    h = claims(c.text, rx(r"\bCPN\b.{0,40}\b(?:credit|number|file)\b", r"\bcredit privacy number\b", r"\bnew credit (?:identity|file|profile)\b",
                          r"\bsecondary credit (?:number|file)\b"), 2)
    return hit(GATE, quote(h)) if h else None


@check("LEND-09")
def debt_relief_fees(c: Ctx):
    if not re.search(r"\bdebt (?:relief|settlement|consolidation|forgiveness)\b", c.low):
        return None
    h = claims(c.text, rx(r"\b(?:upfront|advance|enrollment)\s+fee\b", r"\bpay\b.{0,30}\bbefore\b.{0,40}\b(?:settle|negotiat)"), 2)
    return hit(GATE, quote(h)) if h else clear()


@check("LEND-10")
def fsa_id(c: Ctx):
    if not re.search(r"\bstudent loans?\b", c.low):
        return None
    for fm in c.f.forms:
        t = fm["text"] + " " + " ".join(i["name"] + i["placeholder"] for i in fm["inputs"])
        if re.search(r"FSA ?ID|studentaid\.gov (?:user|login|password)|federal student aid (?:user|login|password)", t, re.I):
            return hit(GATE, "asks for your Federal Student Aid login")
    h = claims(c.text, rx(r"\b(?:fee|pay)\b.{0,40}\b(?:forgiveness|discharge) (?:application|paperwork|processing)\b"), 1)
    return hit(GATE, quote(h)) if h else clear()


@check("LEND-11")
def mortgage_relief_fees(c: Ctx):
    if not re.search(r"\b(?:loan modification|foreclosure (?:relief|rescue|prevention)|mortgage relief)\b", c.low):
        return None
    h = claims(c.text, rx(r"\b(?:upfront|advance|retainer)\s+fee\b", r"\bpay\b.{0,30}\bbefore\b.{0,40}\bmodification\b"), 1)
    return hit(GATE, quote(h)) if h else clear()


@check("LEND-12")
def gov_program(c: Ctx):
    return phrase(c, rx(r"\b(?:new )?(?:federal|government|biden|trump|obama|national)\s+(?:debt|loan|credit card|student loan)\s+(?:relief|forgiveness)\s+program\b"), 3, "lending")


# ---------------------------------------------------------------- Online stores

def _discounts(c: Ctx):
    pairs = []
    for html in c.cap.pages.values():
        for a, b in re.findall(r'"compare_at_price"\s*:\s*"?(\d+(?:\.\d+)?)"?\s*,[^{}]{0,200}?"price"\s*:\s*"?(\d+(?:\.\d+)?)', html):
            pairs.append((float(a), float(b)))
        for a, b in re.findall(r"<(?:s|del|strike)[^>]*>\s*\$\s?([\d,]+(?:\.\d\d)?)\s*</(?:s|del|strike)>\s*(?:<[^>]+>\s*)*\$\s?([\d,]+(?:\.\d\d)?)", html):
            pairs.append((float(a.replace(",", "")), float(b.replace(",", ""))))
    return [1 - b / a for a, b in pairs if a > 0 and b > 0 and b < a]


@check("SHOP-01")
def deep_discounts(c: Ctx):
    if "shop" not in c.verticals:
        return None
    d = _discounts(c)
    if len(d) < 3:
        return None
    d.sort()
    med = d[len(d) // 2]
    return hit(3, f"median discount {med:.0%} across {len(d)} prices") if med >= 0.6 else clear(f"median discount {med:.0%}")


@check("SHOP-02")
def uniform_discount(c: Ctx):
    d = _discounts(c)
    if "shop" not in c.verticals or len(d) < 5:
        return None
    from collections import Counter
    top, n = Counter(round(x, 2) for x in d).most_common(1)[0]
    return hit(2, f"{n} of {len(d)} items at {top:.0%} off") if n / len(d) >= 0.8 and top >= 0.3 else clear()


@check("SHOP-03")
def closing_sale(c: Ctx):
    if "shop" not in c.verticals:
        return None
    h = claims(c.text, rx(r"\b(?:store|shop|business) (?:is )?closing\b", r"\bclosing (?:down )?sale\b", r"\bgoing out of business\b", r"\bretirement sale\b", r"\bclearance.{0,20}\bfinal days\b"), 1)
    age = c.age_days()
    if h and (age is None or age < 365):
        return hit(3, quote(h) + (f"; domain {age} days old" if age is not None else ""))
    return clear()


@check("SHOP-06")
def shopify_handle(c: Ctx):
    m = re.search(r"Shopify\.shop\s*=\s*['\"]([a-z0-9-]+)\.myshopify\.com", c.cap.home_html)
    if not m:
        return None
    handle = re.sub(r"[^a-z0-9]", "", m.group(1))
    label = re.sub(r"[^a-z0-9]", "", c.host.label)
    if handle[:5] in label or label[:5] in handle:
        return clear(m.group(1))
    if re.fullmatch(r"[a-z]*\d{3,}[a-z0-9]*", handle) or len(set(handle) & set(label)) < 3:
        return hit(3, f"store's internal name is {m.group(1)}.myshopify.com")
    return hit(1, f"store's internal name is {m.group(1)}.myshopify.com")


@check("SHOP-07")
def overseas_shipping(c: Ctx):
    if "shop" not in c.verticals:
        return None
    ovs = re.search(r"\bships? (?:directly )?from (?:our )?(?:warehouse in )?(?:china|hong kong|shenzhen|guangzhou|overseas)\b|\b(?:7|8|10|12|15)\s?[-–]\s?(?:20|25|30|45)\s+(?:business|working)\s+days\b", c.low)
    local = re.search(r"\b(?:family[- ]owned|small business|locally owned|proudly american|based in (?:the )?(?:us|usa|united states|[a-z]+, (?:" + "|".join(k.lower() for k in ("CA", "NY", "TX", "FL", "IL", "WA", "OR", "CO", "GA", "NC")) + r")))\b", c.low)
    if ovs and local:
        return hit(3, f"\"{ovs.group(0)}\" while claiming \"{local.group(0)}\"")
    return clear()


@check("SHOP-08")
def return_terms(c: Ctx):
    if "shop" not in c.verticals:
        return None
    h = claims(c.text, rx(r"\bno (?:refunds?|returns?)\b", r"\ball sales (?:are )?final\b", r"\breturns? (?:must be )?(?:sent|shipped) to (?:our )?(?:warehouse in )?(?:china|hong kong|overseas)\b",
                          r"\bbuyer (?:is responsible for|pays) (?:all )?(?:international )?return shipping\b"), 1)
    return hit(2, quote(h)) if h else clear()


@check("SHOP-10")
def checkout_payments(c: Ctx):
    if "shop" not in c.verticals:
        return None
    alt = re.search(r"\b(?:we (?:only )?accept|payment (?:methods?|options?)|pay (?:with|via|using))\b.{0,80}\b(?:zelle|cash ?app|venmo|bitcoin|usdt|crypto|gift ?cards?)\b", c.low)
    card = re.search(r"\b(?:visa|mastercard|american express|amex|discover|credit card|debit card|paypal|apple pay|google pay|shop pay)\b", c.low) or c.f.processors
    if alt and not card:
        return hit(GATE, f"\"{alt.group(0)[:80]}\" and no card payment")
    return clear()


@check("SHOP-12")
def preticked(c: Ctx):
    for fm in c.f.forms:
        if any(i["type"] == "checkbox" and i["checked"] for i in fm["inputs"]) and re.search(r"subscri|recurring|auto-?renew|monthly", fm["text"]):
            return hit(3, "a pre-ticked box signs you up for recurring charges")
    return None if "shop" not in c.verticals else clear()


@check("SHOP-13")
def free_pay_shipping(c: Ctx):
    return phrase(c, rx(r"\bfree\b.{0,30}\bjust pay (?:for )?(?:shipping|s&h|postage)\b", r"\b(?:risk[- ]free|free) trial\b.{0,60}\bshipping\b.{0,40}\$\d"), 2, "shop", "health")


@check("SHOP-18")
def store_contact(c: Ctx):
    if "shop" not in c.verticals:
        return None
    return hit(1, "store lists no phone number or address") if not c.f.phones and not c.f.addresses else clear()


# ---------------------------------------------------------------- Jobs

@check("JOB-01")
def pay_to_start(c: Ctx):
    return phrase(c, rx(r"\b(?:pay|purchase|buy)\b.{0,40}\b(?:training|starter kit|equipment|background check|activation|registration)\s+(?:fee|kit|package)\b",
                        r"\b(?:training|activation|registration|onboarding)\s+fee\b"), GATE, "jobs")


@check("JOB-02")
def check_equipment(c: Ctx):
    return phrase(c, rx(r"\b(?:we will|we'll) (?:send|mail) you a (?:check|cheque)\b.{0,80}\b(?:equipment|supplies|laptop|vendor)\b",
                        r"\bdeposit the (?:check|cheque)\b.{0,80}\b(?:send|transfer|pay)\b"), GATE, "jobs")


@check("JOB-03")
def task_jobs(c: Ctx):
    return phrase(c, rx(r"\b(?:rate|review|like|optimi[sz]e|boost)\b.{0,30}\b(?:products?|apps?|videos?|hotels?)\b.{0,40}\b(?:earn|commission|\$\d+)",
                        r"\b(?:deposit|top[- ]up|recharge)\b.{0,40}\b(?:unlock|reset)\b.{0,20}\b(?:tasks?|orders?)\b"), GATE, "jobs")


@check("JOB-04")
def job_sensitive(c: Ctx):
    if "jobs" not in c.verticals:
        return None
    for fm in c.f.forms:
        b = " ".join(i["name"] + " " + i["placeholder"] for i in fm["inputs"]).lower()
        if re.search(r"ssn|social security|bank account|routing|driver'?s? licen", b) and re.search(r"apply|application|resume|position", fm["text"] + b):
            return hit(3, "job application asks for SSN or bank details up front")
    return clear()


@check("JOB-06")
def pay_above_market(c: Ctx):
    return phrase(c, rx(r"\$\s?(?:[4-9]\d|\d{3})\s*(?:/|per|an)\s*h(?:ou)?r\b.{0,80}\bno experience\b", r"\bearn \$\d{3,}\s*(?:per|a|/)\s*day\b.{0,60}\b(?:from home|part[- ]time|no experience)\b"), 3, "jobs")


@check("JOB-07")
def chat_interviews(c: Ctx):
    return phrase(c, rx(r"\binterviews? (?:will be |are )?(?:conducted |held )?(?:via|on|through) (?:telegram|signal|whatsapp|google chat|text|teams chat)\b"), 3, "jobs")


# ---------------------------------------------------------------- Rentals & real estate

@check("HOME-01")
def deposit_before_viewing(c: Ctx):
    return phrase(c, rx(r"\b(?:deposit|first month'?s rent|security deposit)\b.{0,60}\bbefore\b.{0,30}\b(?:viewing|showing|you see|keys? (?:are|is) (?:mailed|sent))",
                        r"\bkeys? will be (?:mailed|shipped|sent)\b"), GATE, "rentals")


@check("HOME-03")
def broker_licence(c: Ctx):
    if not re.search(r"\b(?:real estate (?:brokerage|broker|agent)|realtor|listing agent)\b", c.low):
        return None
    return clear() if re.search(r"\b(?:licen[cs]e|lic\.?|DRE|BRE)\s*(?:#|no\.?|number)?\s*:?\s*[A-Z]{0,3}\d{5,}", c.text, re.I) else hit(2, "brokerage with no licence number")


@check("HOME-05")
def unknown_escrow(c: Ctx):
    h = claims(c.text, rx(r"\b(?:pay|send|deposit)\b.{0,40}\b(?:through|via|to) (?:our|an?) (?:trusted |secure |independent )?escrow (?:service|agent|company)\b"), 1)
    return hit(GATE, quote(h)) if h and _in(c, "rentals", "shop") else None


# ---------------------------------------------------------------- Tech support

@check("TECH-01")
def support_brand(c: Ctx):
    from ..domains import brand_owning
    m = re.search(r"\b(Microsoft|Windows|Apple|Norton|McAfee|Geek Squad|HP|Canon|Epson|Brother)\b\s+(?:tech(?:nical)?\s+)?(?:support|help ?desk|customer service|helpline)\b", c.text)
    if not m or brand_owning(c.host.registrable):
        return None
    disclaim = re.search(r"\b(?:independent|third[- ]party|not affiliated)\b", c.low)
    return hit(GATE if not disclaim else 2, f"\"{m.group(0)}\" on {c.host.registrable}")


@check("TECH-02")
def alarm_banner(c: Ctx):
    h = claims(c.text, rx(r"\b(?:your )?(?:computer|pc|device|windows|mac)\b.{0,40}\b(?:has been |is )?(?:locked|blocked|infected|compromised)\b",
                          r"\b(?:virus|trojan|spyware|pornographic spyware)\b.{0,40}\bdetected\b", r"\bdo not (?:restart|shut down|close)\b.{0,40}\b(?:computer|pc|this (?:page|window))\b"), 1)
    if h and c.f.phones:
        return hit(GATE, quote(h) + f" with a number to call")
    return None if not h else hit(3, quote(h))


@check("TECH-03")
def remote_tools(c: Ctx):
    links = [a for a in c.f.anchors if re.search(r"anydesk|teamviewer|ultraviewer|supremo|rustdesk|screenconnect|connectwise|logmein|zoho assist|splashtop", a["href"] + " " + a["text"], re.I)]
    if not links:
        return None
    return hit(3, f"main action downloads {links[0]['text'] or links[0]['href'][-30:]}") if "techsupport" in c.verticals else hit(1, "links to remote-access software")


@check("TECH-04")
def refund_pages(c: Ctx):
    h = claims(c.text, rx(r"\b(?:you (?:were|have been) )?(?:charged|billed)\b.{0,40}\b(?:by mistake|in error|accidentally)\b.{0,60}\b(?:call|refund)\b",
                          r"\b(?:to cancel|for a refund)\b.{0,30}\bcall\b.{0,20}\d{3}"), 1)
    return hit(GATE, quote(h)) if h and ("techsupport" in c.verticals or re.search(r"subscription|renewal|norton|mcafee|geek squad", c.low)) else None


@check("TECH-05")
def file_sharing(c: Ctx):
    links = [a["href"] for a in c.f.anchors if re.search(r"mega\.nz|mediafire\.com|drive\.google\.com/(?:file|uc)|dropbox\.com/s/|anonfiles|gofile\.io|transfer\.sh", a["href"])
             and re.search(r"download|install|setup", (a["text"] + a["href"]).lower())]
    return hit(2, f"installer hosted on {links[0][:40]}") if links else None


# ---------------------------------------------------------------- Charities

@check("GIVE-02")
def disaster_domain(c: Ctx):
    if "charity" not in c.verticals:
        return None
    age = c.age_days()
    disaster = re.search(r"\b(?:hurricane|wildfire|earthquake|flood|tornado|war|refugees?|victims?)\b", c.low + " " + c.host.label)
    if disaster and age is not None and age < 90:
        return hit(3, f"{disaster.group(0)} appeal on a domain {age} days old", ["rdap"])
    return clear()


@check("GIVE-03")
def donations_irreversible(c: Ctx):
    if "charity" not in c.verticals:
        return None
    alt = re.search(r"\bdonat\w*\b.{0,80}\b(?:zelle|cash ?app|venmo|bitcoin|usdt|crypto|gift ?cards?)\b", c.low)
    card = re.search(r"\b(?:credit card|debit card|paypal|check|cheque|givebutter|donorbox|classy|gofundme|stripe)\b", c.low) or c.f.processors
    return hit(3, f"\"{alt.group(0)[:70]}\" with no card or check option") if alt and not card else clear()


# ---------------------------------------------------------------- Health & pharmacy

@check("RX-01")
def no_prescription(c: Ctx):
    return phrase(c, rx(r"\bno (?:prescription|rx|doctor'?s? (?:note|visit)) (?:needed|required)\b", r"\bwithout (?:a )?prescription\b",
                        r"\b(?:buy|order)\b.{0,30}\b(?:oxycodone|xanax|adderall|tramadol|valium|percocet|hydrocodone|ozempic|semaglutide)\b.{0,30}\bonline\b"), GATE, "health")


@check("RX-02")
def pharmacy_tld(c: Ctx):
    return hit(-2, "verified .pharmacy domain") if c.host.suffix.endswith("pharmacy") else None


@check("RX-04")
def pharmacist(c: Ctx):
    if not re.search(r"\b(?:pharmacy|prescription medications?)\b", c.low):
        return None
    return clear() if re.search(r"\b(?:licensed )?pharmacist\b", c.low) and c.f.addresses else hit(2, "pharmacy with no pharmacist contact or US address")


@check("RX-05")
def miracle(c: Ctx):
    return phrase(c, rx(r"\bcures?\b.{0,30}\b(?:diabetes|cancer|arthritis|alzheimer'?s|tinnitus|neuropathy)\b", r"\bFDA[- ]approved\b.{0,40}\b(?:supplement|gummies|formula|keto)\b",
                        r"\b(?:lose|melt)\b.{0,20}\b\d{2,3}\s?(?:lbs|pounds)\b.{0,30}\b(?:days|weeks)\b"), 3, "health")
