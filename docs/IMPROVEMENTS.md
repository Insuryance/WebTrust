# How WebTrust gets better

Each day of work ends with a test on live websites that were **not** used to tune the rules: confirmed
phishing and scam pages from OpenPhish, Phishing.Database and ScamSniffer, against genuine sites from
Tranco and GitHub Pages. This page records each test and what changed before it.
How a day of work runs is in [DAILY.md](DAILY.md).

**Latest:** 79.9% accuracy on 437 live sites (2026-12-07 Weekly). **First run:** 65.7%.

![Accuracy, fakes caught and false alarms on every evaluation run](accuracy-history.svg)

## Every test on unseen sites

| Run | Sites | Accuracy | Precision | Fakes caught | Genuine sites wrongly flagged | Fakes given "Low risk" | Maker-checker agreed | Rules |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| [2026-12-07 Weekly](../benchmarks/runs/2026-12-07-weekly/latest.md) | 437 | 79.9% | 85.3% | 64.6% | 8.5% | 21 of 189 | 78.7% | `2.0.0+1c7f896e` |
| [2026-12-07 Holdout 2](../benchmarks/runs/2026-12-07-holdout-2/latest.md) | 428 | 82.2% | 92.9% | 63.6% | 3.7% | 20 of 184 | 79.9% | `2.0.0+1c7f896e` |
| [2026-12-07 Holdout 1](../benchmarks/runs/2026-12-07-holdout-1/latest.md) | 459 | 80.0% | 81.4% | 72.9% | 14.1% | 2 of 210 | 51.9% | `2.0.0+1c7f896e` |
| [2026-12-07 First run](../benchmarks/runs/2026-12-07-baseline/latest.md) | 449 | 65.7% | 60.9% | 66.3% | 34.8% | 0 of 202 | 82.9% | `2.0.0+1c7f896e` |

Runs differ by a few points even with the same rules, because each draws different live sites. Read a single change of under ~4 points as noise.

Calibration runs, used only to fit weights: [2026-12-07 Calibration 1](../benchmarks/runs/2026-12-07-calibration/latest.md) (342 sites), [2026-12-07 Calibration 2](../benchmarks/runs/2026-12-07-calibration-2/latest.md) (340 sites)

## What changed, day by day

### 2026-12-07 · Day 1: fix what the first live run exposed

**Result:** 65.7% → 82.2% accuracy; false alarms 34.8% → 3.7% (holdout 2). The weekly run the same evening, on a fresh draw, scored 79.9% with 8.5% false alarms.

- **Domain age never fired.** The rdap.org redirector rate-limited every lookup. Registries are now found through IANA's RDAP bootstrap file and queried directly.
- **47 genuine sites hit a "proof" rule.** Minified code (`p.scr`, `t.exe`) read as installers, "bbb" inside image hashes read as a BBB seal, reCAPTCHA read as a phishing kit. Seals are now word-bounded, only kit, target and drainer IOK rules are gates, and canonical tags, FDIC claims, return promises and cloaking need context before they count as proof.
- **Free-host pages were judged by the host.** github.io's DNS and registration said nothing about the page. Those checks no longer run there; the page is judged by what it does.
- **Points were refitted** on a calibration half of the sources ([`calibrate.py`](../benchmarks/calibrate.py)). Holdout runs use the other half.
- **The checker counted uncalibrated points**, disagreed with the maker on half of all sites and pushed false alarms from 9% to 14% (holdout 1). It now reads calibrated strengths.

## What to work on next

Ranked by how many misses or false alarms each would remove, from the review of 2026-12-09.

1. **Keep every capture, replay new checks on all of them.** Each calibration run only has ~100–200 fakes, and a new check can only be fitted on runs made after it exists. Saving the raw captures of calibration-half sites (as workflow artifacts, not in the repo) would let every new check be replayed offline on every past site, and make weights far less noisy.
2. **Pages that look like a brand without naming it.** Free-host phishing and wallet drainers often copy a brand's look with no brand name in the text. Comparing the page's favicon and logo with the brand's own (fetched live from the brand's domain, Phishpedia-style) needs no stored dataset.
3. **Hijacked homepages on old domains** (15 of 121 misses on 2026-12-07). The optional Wayback lookup could compare today's homepage with the site's past.
4. **Domains with no age.** .de and some other registries publish no creation date over RDAP or WHOIS. The first certificate date from certificate-transparency logs is the next-best proxy.
5. **Measure the industry packs.** Phishing feeds rarely contain fake shops, loan scams or investment platforms, so the 87 industry checks are barely tested. The benchmark needs labelled sources for those (regulator warning lists can label the benchmark without becoming a check).
6. **Cleaner genuine labels.** Tranco's lower bands include spam and gambling domains that count as false alarms. A second genuine source (for example, sites of registered US businesses) would make the false-alarm rate more honest.
7. **Speed.** A scan takes ~40 s, mostly sequential fetches. Fetching key pages, scripts and DNS in parallel would roughly halve it.
