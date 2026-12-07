# WebTrust

**Paste a website. Find out whether it's real.**

WebTrust checks a website the way a fraud analyst would. It looks at the domain, the certificate, the business behind the site, the people named on it, what it claims, how its code behaves and how it asks for money. Then a second, independent scan has to agree before you see a verdict. It's built for the United States: US registries, regulators, payment methods and scam patterns.

![A toll-payment phishing page: 99%, likely fake, maker and checker agree](docs/verdict-fake.png)

- **217 checks**, 166 automated, every one documented with how it is computed ([the full list](#the-checks)).
- **Maker-checker.** Two captures, two scoring methods, one verdict only when they agree.
- **Your side of the story.** Eight questions about how the link reached you, because that often says more than the site does.
- **Open-source detection built in**: IOK phishing-kit rules, dnstwist look-alike domains, and techniques from Phishpedia, PhishIntention, Lookyloo and kitphishr.
- **Measured on live sites**, re-run every week. The numbers below are updated automatically.

## Accuracy

<!-- BENCH:START -->
Live run on **2026-12-07** (rules `2.0.0+1c7f896e`): **449 websites** that were online at scan time, 202 confirmed fakes and 247 genuine sites (21 more went offline before they could be scanned). A site counts as flagged when its published band is High risk or Likely fake.

| | Accuracy | Precision | Recall (fakes caught) | False-positive rate | ROC AUC |
|---|---:|---:|---:|---:|---:|
| **Maker-checker (shipped rules)** | **65.7%** | 60.9% | 66.3% | 34.8% | 0.736 |
| Maker pass only | 64.8% | 60.6% | 62.4% | 33.2% | |
| Weights learned on this run (5-fold CV) | 89.3% | 87.0% | 89.6% | 10.9% | 0.960 |

Confusion matrix (shipped rules): 134 fakes flagged, 68 fakes missed, 86 genuine sites wrongly flagged, 161 genuine sites passed.

Maker-checker: 82.9% agreed, 15.6% one band apart, 1.6% sent to human review; accuracy on the automatically decided sites was 65.2%. 4 gates failed to reproduce and were downgraded; 3 sites showed different content to different visitors.

| Source | Label | Sites | Flagged |
|---|---|---:|---:|
| openphish | fake | 126 | 64.3% |
| scamsniffer | fake | 76 | 69.7% |
| tranco 1,001-50,000 | genuine | 106 | 35.8% |
| tranco 1-1,000 | genuine | 34 | 32.4% |
| tranco 50,001-500,000 | genuine | 107 | 34.6% |

![Score distribution](benchmarks/results/scores.svg)
<!-- BENCH:END -->

How it's measured: every run builds a fresh set of **live** websites. Fakes are confirmed phishing and scam sites from OpenPhish, Phishing.Database and ScamSniffer. Genuine sites are drawn from the Tranco list across three popularity bands, so they aren't just famous brands. Only sites that are online at scan time count. Each site goes through the full maker-checker scan in strict mode, which uses no outside data. The script is [`benchmarks/build_dataset.py`](benchmarks/build_dataset.py), and every verdict is saved in [`benchmarks/results/results.jsonl`](benchmarks/results/). The "weights learned" row shows what the same checks reach once their weights are tuned on labelled data; it is cross-validated, so it isn't graded on the sites it learned from.

## Quick start

```bash
git clone https://github.com/Insuryance/WebTrust && cd WebTrust
pip install -e ".[web]"

webtrust scan example.com              # text report, maker and checker
webtrust scan example.com -f json      # for apps
webtrust example fake-shop             # an offline example, no network needed
webtrust serve                         # the web app at http://127.0.0.1:8000
```

Add what happened to you:

```bash
echo '{"c1": 5, "c4": [3, 4], "c5": 2}' > answers.json   # unexpected text, upfront fee, Zelle, pay-today pressure
webtrust scan suspicious-site.com --answers answers.json
```

Docker: `docker build -t webtrust . && docker run -p 8000:8000 webtrust`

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

217 checks in ten layers that apply to every website, plus nine US industry packs that switch on when the page text matches: investing and crypto, banking and payments, loans and credit, online stores, jobs, rentals, tech support, charities, health and pharmacy. Run `webtrust catalog` to see them all, with ● for automated and ○ for manual. The source of truth is [`src/webtrust/data/catalog.json`](src/webtrust/data/catalog.json).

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
| [Phishpedia](https://github.com/lindsey98/Phishpedia), [PhishIntention](https://github.com/lindsey98/PhishIntention) | The brand-intent vs domain test and "pages built to collect credentials" (text and logo based here; plug in their vision models for screenshots) |
| [Lookyloo](https://github.com/Lookyloo/lookyloo) | Hashing and indexing every resource so one confirmed scam exposes its siblings |
| [kitphishr](https://github.com/cybercdh/kitphishr) | Probing for open directories and zipped kits left on the server |
| [eth-phishing-detect](https://github.com/MetaMask/eth-phishing-detect) | A verified allowlist that suppresses look-alike flags, and a public appeals route |

Licences and credits: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## API

```
POST /api/scan        {"url": "example.com", "answers": {"c1": 5}, "checker": true}
POST /api/example/{name}
GET  /api/questions   the eight customer questions
GET  /api/catalog     all 217 checks, with which are automated
GET  /api/benchmark   the latest accuracy run
```

The live scanner refuses private and internal addresses (SSRF protection) and rate-limits each IP. Put it behind a real rate limiter and a per-domain cache before hosting it publicly.

## Limits

- **It estimates; it doesn't prove.** A brand-new honest business can score high, and a careful scammer on an aged domain can score low. "High risk" means the site could not be verified as a real business.
- **Don't publish a score as an accusation.** Use it to decide what to verify and whether to pay.
- **51 of the 217 checks still need a person or a public registry**: Secretary of State filings, FINRA BrokerCheck, NMLS, FDIC BankFind, Street View. The web app lists them under each verdict as "Couldn't check".
- **The default weights are a starting point.** The benchmark's learned-weights row shows how much tuning on your own labelled data could add.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Rule changes follow the same maker-checker principle as verdicts: whoever writes a change doesn't merge it, and every merge re-runs the live benchmark.

MIT licensed.
