# WebTrust

**Paste a website. Find out whether it's real.**

WebTrust checks a website the way a fraud analyst would. It looks at the domain, the certificate, the business behind the site, the people named on it, what it claims, how its code behaves and how it asks for money. Then a second, independent scan has to agree before you see a verdict. It's built for the United States: US registries, regulators, payment methods and scam patterns.

![A toll-payment phishing page: 99%, likely fake, maker and checker agree](docs/verdict-fake.png)

- **235 checks**, 184 automated, every one documented with how it is computed ([the full list](#the-checks)).
- **Maker-checker.** Two captures, two scoring methods, one verdict only when they agree.
- **Your side of the story.** Eight questions about how the link reached you, because that often says more than the site does.
- **Open-source detection built in**: IOK phishing-kit rules, dnstwist look-alike domains, and techniques from Phishpedia, PhishIntention, Lookyloo and kitphishr.
- **Measured on live sites**, re-run every week. The numbers below are updated automatically, and [the improvement log](docs/IMPROVEMENTS.md) shows every run since the first.

## Accuracy

<!-- BENCH:START -->
Live run on **2026-12-31** (rules `2.2.0+aaf1d7da`): **467 websites** that were online at scan time, 230 confirmed fakes and 237 genuine sites (33 more went offline before they could be scanned). A site counts as flagged when its published band is High risk or Likely fake.

These sites come from the **holdout** half of every source. The calibrated points in [`data/weights.json`](src/webtrust/data/weights.json) were fitted on the other half, so no site here was used to tune the rules.

| | Accuracy | Precision | Recall (fakes caught) | False-positive rate | ROC AUC |
|---|---:|---:|---:|---:|---:|
| **Maker-checker (shipped rules)** | **83.5%** | 85.3% | 80.4% | 13.5% | 0.926 |
| Maker pass only | 85.4% | 91.3% | 77.8% | 7.2% | |
| Weights learned on this run (5-fold CV) | 88.4% | 89.3% | 87.0% | 10.1% | 0.948 |

Confusion matrix (shipped rules): 185 fakes flagged, 45 fakes missed, 32 genuine sites wrongly flagged, 205 genuine sites passed.

"Low risk" is the only verdict that tells someone to go ahead: 35 of 230 fakes (15.2%) received it. The other missed fakes were shown as Unverified.

Maker-checker: 72.8% agreed, 25.5% one band apart, 1.7% sent to human review; accuracy on the automatically decided sites was 83.4%. 6 gates failed to reproduce and were downgraded; 15 sites showed different content to different visitors.

| Source | Label | Sites | Flagged |
|---|---|---:|---:|
| github pages | genuine | 25 | 20.0% |
| openphish | fake | 63 | 95.2% |
| phishing.database | fake | 15 | 60.0% |
| scamsniffer | fake | 152 | 76.3% |
| tranco 1,001-50,000 | genuine | 82 | 15.9% |
| tranco 1-1,000 | genuine | 41 | 4.9% |
| tranco 50,001-500,000 | genuine | 89 | 13.5% |

![Score distribution](benchmarks/results/scores.svg)
<!-- BENCH:END -->

How it's measured: every run builds a fresh set of **live** websites. Fakes are confirmed phishing and scam pages from OpenPhish, Phishing.Database and ScamSniffer. Genuine sites come from the Tranco list across three popularity bands, plus popular personal and project sites on GitHub Pages, so a free host isn't mistaken for a red flag. Only sites that are online at scan time count, and each one goes through the full maker-checker scan in strict mode. The scripts are [`benchmarks/build_dataset.py`](benchmarks/build_dataset.py) and [`webtrust bench`](src/webtrust/bench.py), and every verdict is saved in [`benchmarks/results/results.jsonl`](benchmarks/results/).

**Calibration and holdout are kept apart.** Every source is split in two by a hash of the site name. The points each check carries were refitted on the calibration half ([`benchmarks/calibrate.py`](benchmarks/calibrate.py) → [`data/weights.json`](src/webtrust/data/weights.json)), within fixed limits: a red flag can be turned down but never made green, and every move is pulled back toward its published value. The numbers above come from the holdout half, which tuning never sees. The "weights learned" row is a cross-validated logistic model on the same checks, shown as a ceiling for what the checks could do with unconstrained weights.

One caveat about the labels: Tranco ranks sites by traffic, not honesty. Its lower bands include some new gambling, adware and link-farm domains that WebTrust flags, and they count as false positives here.

### How it has improved

![Accuracy, fakes caught and false alarms on every run on unseen sites](docs/accuracy-history.svg)

Every day of work ends with a test on live sites that tuning never saw. **[The improvement log](docs/IMPROVEMENTS.md)** lists every run, what changed before it and why, and [docs/DAILY.md](docs/DAILY.md) describes the routine. One caution when reading it: two runs with the same rules can differ by about 4 points, because each draws different live sites.

## Quick start

```bash
git clone https://github.com/Insuryance/WebTrust && cd WebTrust
pip install -e ".[web]"

webtrust scan example.com              # text report, maker and checker
webtrust scan example.com -f json      # for apps
webtrust example fake-shop             # an offline example, no network needed
webtrust serve                         # the web app at http://127.0.0.1:8000
```

Pages that build themselves with JavaScript (common in phishing kits and crypto drainers) need a real browser. Install the optional headless Chromium and add `--render`, or set `WEBTRUST_RENDER=1` for the web app:

```bash
pip install -e ".[web,render]" && python -m playwright install chromium
webtrust scan suspicious-site.com --render
```

Add what happened to you:

```bash
echo '{"c1": 5, "c4": [3, 4], "c5": 2}' > answers.json   # unexpected text, upfront fee, Zelle, pay-today pressure
webtrust scan suspicious-site.com --answers answers.json
```

Docker (headless browser included): `docker build -t webtrust . && docker run -p 8000:8000 webtrust`

**Chrome:** the [extension](extension/) adds a button that checks the tab you're on with the WebTrust running on your computer. Nothing leaves your machine.

<img src="docs/phone.png" alt="WebTrust on a phone: a crypto investing platform marked likely fake" width="300" align="right">

## How a verdict is made

**1. Capture.** WebTrust fetches the page and up to three key pages (about, contact, terms), the site's own scripts, robots.txt and sitemap. It also queries RDAP registration data, DNS (MX, SPF, DMARC, CAA, DNSSEC and a wildcard test) and the TLS certificate. Every item is hashed, so each reason can cite exactly what it saw.

**2. Check.** Every applicable check returns one of four results: not applicable, couldn't check, clear, or triggered with points.
- **Missing things** are weak, +1 to +2: no address, nobody named.
- **Contradictions** are strong, +3: "since 1998" on a domain registered last month, or a ZIP code from a different state than the address.
- **Proof of fabrication** is a **gate**: a trust seal that's only an image, a form that posts card numbers to a Telegram bot, a routing number that fails its check digit. One gate sets the floor at 95%.

**3. Score.** Only the worst result in each group counts, so overlapping signals can't stack. Good signals are capped at −8 in total, because real credentials can be borrowed. Then `p = 1 / (1 + e^(−0.4 × (score − 7)))`.

**4. Check the score.** The checker captures the site again as an iPhone arriving from Facebook. It re-runs every check on its own evidence and reaches its own verdict by a different method: counting independent red groups, without seeing the maker's score.
- **Gates must reproduce.** A gate the checker can't reproduce is downgraded to a +3 contradiction.
- **Cloaking.** If the two visitors see different sites, a third capture as a search crawler confirms cloaking.

| Maker vs checker | What happens | What you see |
|---|---|---|
| Same band | Published | The verdict |
| One band apart | The riskier band is published | The riskier verdict |
| Two or more apart | Held for a person | "Unverified: under review" |

WebTrust never shows "Low risk" while the two disagree. It also won't show "Low risk" when too little could be checked; that shows as "Not enough evidence".

<br clear="right">

## The checks

235 checks in twelve layers that apply to every website (including the link itself and what the page does once a browser runs it), plus nine US industry packs that switch on when the page text matches: investing and crypto, banking and payments, loans and credit, online stores, jobs, rentals, tech support, charities, health and pharmacy. Run `webtrust catalog` to see them all, with ● for automated and ○ for manual. The source of truth is [`src/webtrust/data/catalog.json`](src/webtrust/data/catalog.json).

| Layer | Examples |
|---|---|
| Domain & DNS | Domain age from RDAP, one-year registrations, brand names inside unrelated domains, abused TLDs, no MX/SPF/DMARC |
| TLS & HTTP | Broken certificates, certificate organisation vs legal name, certificates shared with many unrelated sites, redirect chains |
| History | Upload dates, sitemap dates, "since 2009" vs domain age, "50,000 customers" on a three-month-old domain |
| Legal identity | No Inc./LLC name on a site that takes money, template leftovers, canonical tags pointing elsewhere, invalid EIN prefixes |
| Address & phone | ZIP vs state, mailbox and bulk registered-agent addresses, fictional 555-01xx numbers, chat-app-only contact |
| Content & claims | Fake countdowns and "people viewing" counters made with Math.random, trust seals that don't verify, "government approved" |
| Behaviour & code | Forms posting to Telegram bots, raw card fields, seed-phrase fields, gift-card or crypto payment, browser lockers |
| Impersonation & kits | Brand shown vs domain, dnstwist permutations, 266 IOK kit rules, exposed kit archives, visitor screening scripts |
| Industry packs | No BrokerCheck link on a broker, "SEC approved", fixed daily returns, "FDIC insured" with no bank named, credit repair paid upfront, deposits before viewing a rental |

Strict mode uses only the site itself and standard internet protocols. `--lookups` adds the Internet Archive and crt.sh. `--history` remembers the sites you flagged, so a new site that shares their analytics ID, phone number, wallet or script files is caught as a sibling.

## Open-source components

| From | What WebTrust uses |
|---|---|
| [IOK](https://github.com/phish-report/IOK) (phish.report) | 266 Sigma-style phishing-kit rules, run by a native matcher (`src/webtrust/iok.py`) |
| [dnstwist](https://github.com/elceef/dnstwist) | Typo, homoglyph, bitsquat and other permutations of about 80 commonly impersonated US brands |
| [tldextract](https://github.com/john-kurkowski/tldextract) | Registrable domains and shared-hosting detection from the bundled Public Suffix List |
| [Phishpedia](https://github.com/lindsey98/Phishpedia), [PhishIntention](https://github.com/lindsey98/PhishIntention) | The brand-intent vs domain test, "pages built to collect credentials", and matching a page's icon against the brand's real one (perceptual hashes of icons fetched live from brands' own sites, instead of a stored logo set and a vision model) |
| [Lookyloo](https://github.com/Lookyloo/lookyloo) | Hashing and indexing every resource so one confirmed scam exposes its siblings; capturing in a real browser (Playwright) and recording every request the page makes |
| [kitphishr](https://github.com/cybercdh/kitphishr) | Probing for open directories and zipped kits left on the server |
| [eth-phishing-detect](https://github.com/MetaMask/eth-phishing-detect) | A verified allowlist that suppresses look-alike flags, and a public appeals route |

Licences and credits: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## How it compares

Checked against the best-known open-source projects in December 2026.

| | What it does | Where WebTrust differs |
|---|---|---|
| [Phishpedia](https://github.com/lindsey98/Phishpedia), [PhishIntention](https://github.com/lindsey98/PhishIntention), [PhishLLM](https://github.com/code-philia/PhishLLM) (USENIX Security 2021, 2022, 2024) | Find the brand a page shows (logo detection, an LLM in PhishLLM) and flag it when the domain isn't the brand's. | They need a GPU model and a curated brand list, and cover brand phishing only. WebTrust also covers sites that impersonate nobody (fake shops, investment platforms, loan and job scams) and explains each flag in words. It lacks their screenshot-level logo detection. |
| [PhishLang](https://github.com/UTA-SPRLab/phishlang) (NDSS 2026) | A small language model over page source, shipped as a fully client-side Chrome extension. | A learned model gives no per-signal reasons. WebTrust's extension calls your local scanner rather than running in the browser. |
| [Lookyloo](https://github.com/Lookyloo/lookyloo) (CIRCL) | Captures a page in a browser and maps every domain it calls, for analysts. | Lookyloo gives an analyst the evidence; WebTrust turns evidence into a verdict for a non-expert. |
| [phishing_catcher](https://github.com/x0rz/phishing_catcher) | Scores newly certified domain names by suspicious keywords, from the Certificate Transparency stream. | It reads names only and never opens the page. WebTrust's name checks (U-D09, U-U06) are a small part of 235. |
| Typical "phishing URL detection" repos | 20–30 URL features, a random forest, 95%+ on a fixed Kaggle dataset. | Accuracy on an old, fixed dataset says little about today's phishing. WebTrust is tested every week on live sites it has never seen, and every run is published. |

What no project above does that WebTrust does: maker-checker verdicts (two independent scans that must agree), questions about how the link reached you, US industry packs, and a weekly public benchmark on unseen live sites.

## API

```
POST /api/scan        {"url": "example.com", "answers": {"c1": 5}, "checker": true}
POST /api/example/{name}
GET  /api/questions   the eight customer questions
GET  /api/catalog     all 235 checks, with which are automated
GET  /api/benchmark   the latest accuracy run
```

The live scanner refuses private and internal addresses (SSRF protection) and rate-limits each IP. Put it behind a real rate limiter and a per-domain cache before hosting it publicly.

## Limits

- **It estimates; it doesn't prove.** A brand-new honest business can score high, and a careful scammer on an aged domain can score low. "High risk" means the site could not be verified as a real business.
- **Don't publish a score as an accusation.** Use it to decide what to verify and whether to pay.
- **51 of the 235 checks still need a person or a public registry**: Secretary of State filings, FINRA BrokerCheck, NMLS, FDIC BankFind, Street View. The web app lists them under each verdict as "Couldn't check".
- **No screenshot analysis.** The headless browser builds the page, but WebTrust reads its text, code, requests and icon, not its pixels. A kit that copies a brand's look with no brand name, no brand icon and no tell-tale code can still pass.
- **Calibrated on a few hundred sites.** Refit with `python benchmarks/calibrate.py <your results.jsonl>` on labelled sites from your own traffic.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Rule changes follow the same maker-checker principle as verdicts: whoever writes a change doesn't merge it, and every merge re-runs the live benchmark.

MIT licensed.
