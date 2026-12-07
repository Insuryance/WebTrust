# Third-party components

| Component | Used for | Licence |
|---|---|---|
| [IOK (Indicator of Kit)](https://github.com/phish-report/IOK) by phish.report, commit `142f762aa129` | Phishing-kit fingerprint rules in `src/webtrust/data/iok/` (check U-I07) | ODbL-1.0. Credit: https://phish.report/IOK |
| [dnstwist](https://github.com/elceef/dnstwist) | Look-alike domain permutations (U-I03) | Apache-2.0 |
| [tldextract](https://github.com/john-kurkowski/tldextract) | Registrable domains from the Public Suffix List | BSD-3-Clause |
| [py-tlsh](https://github.com/trendmicro/tlsh) (optional) | HTML similarity to genuine brand pages (U-I04) | Apache-2.0 / BSD |
| [Public Sans](https://github.com/uswds/public-sans) | Web UI typeface | SIL OFL 1.1 |
| [Courier Prime](https://github.com/quoteunquoteapps/CourierPrime) | Web UI typeface | SIL OFL 1.1 |

Ideas adapted, not code: reference-based brand detection from Phishpedia and PhishIntention (USENIX Security 2021, 2022)
and KnowPhish; resource-hash indexing from Lookyloo (CIRCL); kit-archive hunting from kitphishr; the verified allowlist and
public appeals process from MetaMask's eth-phishing-detect.

The benchmark labels fakes with public feeds (OpenPhish, Phishing.Database, ScamSniffer) and genuine sites with the Tranco list.
They are used only to build the evaluation set; the scanner never reads them.
