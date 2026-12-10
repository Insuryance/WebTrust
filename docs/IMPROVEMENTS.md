# How WebTrust gets better

Each day of work ends with a test on live websites that were **not** used to tune the rules: confirmed
phishing and scam pages from OpenPhish, Phishing.Database and ScamSniffer, against genuine sites from
Tranco and GitHub Pages. This page records each test and what changed before it.
How a day of work runs is in [DAILY.md](DAILY.md).

**Latest:** 83.6% accuracy on 476 live sites (2026-12-09 Holdout 1). **First run:** 65.7%.

![Accuracy, fakes caught and false alarms on every evaluation run](accuracy-history.svg)

## Every test on unseen sites

| Run | Sites | Accuracy | Precision | Fakes caught | Genuine sites wrongly flagged | Fakes given "Low risk" | Maker-checker agreed | Rules |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| [2026-12-09 Holdout 1](../benchmarks/runs/2026-12-09-holdout-1/latest.md) | 476 | 83.6% | 81.4% | 73.2% | 10.1% | 9 of 179 | 71.2% | `2.1.0+2361606a` |
| [2026-12-07 Weekly](../benchmarks/runs/2026-12-07-weekly/latest.md) | 437 | 79.9% | 85.3% | 64.6% | 8.5% | 21 of 189 | 78.7% | `2.0.0+1c7f896e` |
| [2026-12-07 Holdout 2](../benchmarks/runs/2026-12-07-holdout-2/latest.md) | 428 | 82.2% | 92.9% | 63.6% | 3.7% | 20 of 184 | 79.9% | `2.0.0+1c7f896e` |
| [2026-12-07 Holdout 1](../benchmarks/runs/2026-12-07-holdout-1/latest.md) | 459 | 80.0% | 81.4% | 72.9% | 14.1% | 2 of 210 | 51.9% | `2.0.0+1c7f896e` |
| [2026-12-07 First run](../benchmarks/runs/2026-12-07-baseline/latest.md) | 449 | 65.7% | 60.9% | 66.3% | 34.8% | 0 of 202 | 82.9% | `2.0.0+1c7f896e` |

Runs differ by a few points even with the same rules, because each draws different live sites. Read a single change of under ~4 points as noise.

Calibration runs, used only to fit weights: [2026-12-07 Calibration 1](../benchmarks/runs/2026-12-07-calibration/latest.md) (342 sites), [2026-12-07 Calibration 2](../benchmarks/runs/2026-12-07-calibration-2/latest.md) (340 sites), [2026-12-09 Calibration 1](../benchmarks/runs/2026-12-09-calibration/latest.md) (524 sites)

## What changed, day by day

### 2026-12-10 · Fix: a genuine young company read as risky

Found by scanning a real startup's own site (finlead.ai, registered 2026), not by a benchmark run. Before the fix the current rules put it at *Unverified* (17%); after, at *Low risk* (12%), with maker and checker agreeing.

- **Mail on a sibling domain.** The site has no MX record because the company receives mail at finleadai.com. When a site publishes an address on a domain with the same name and that domain receives mail, "no MX record" now clears.
- **"Apr" is a month, not APR.** Dates such as "Apr 2026" counted towards the lending industry pack. APR must now be written in capitals.

No benchmark run yet. The next holdout run will measure both changes.

### 2026-12-09 · Day 2: read the link, open the page in a real browser, find more domain ages

**Result (holdout 2026-12-09, 476 unseen live sites):** 83.6% accuracy, 73.2% of fakes caught, 10.1% false alarms. Compared with the two previous unseen-site runs (82.2% and 79.9% accuracy):
- **Fakes caught went up by about 9 points** (from 63.6% and 64.6%).
- **Fakes wrongly cleared as "Low risk" halved:** 9 of 179 (5.0%), down from about 11%.
- **False alarms went up** (10.1%, against 3.7% and 8.5%). 8 of the 30 are gambling, piracy and adult sites from Tranco's lower bands, and 5 are GitHub Pages sites (see *What to work on next*).

Why: the 121 fakes missed on 2026-12-07 fell into three groups, and each got its own fix.

- **Pages built entirely in JavaScript** (35 free-host misses plus most crypto drainers). Landing pages are now opened in headless Chromium when the download is thin or talks about sign-in, wallets, claims or payments. Five new runtime checks (U-J01–U-J05) watch what the page does while it loads. Contacting crypto-wallet services on load (U-J04) fired on 32 fakes and no genuine sites in calibration, and now carries +3.5.
- **Phishing pages on old, real domains** (26 misses), often planted deep inside the site. The link itself is now read: ten new checks (U-U01–U-U10) cover bare IPs, `bank.com@evil.site`, the recipient's email hidden in the link (plain or base64), sign-in words in host names, pages inside upload or system folders, and redirect parameters. For a deep link, the site's own homepage is fetched too. A brand login that the homepage never links to is a gate (U-U07), and the domain's age no longer vouches for it.
- **Domains with no age** (36 misses). Many country-code registries have no RDAP service, and rdap.org now refuses automated clients. WHOIS (port 43) fills the gap: it supplied the age for 77 of 476 sites in this run.
- **Also:** U-B19 catches pages that block inspection (debugger traps, F12 blocked). The calibrator now starts from the previous day's points and fixes the share of fakes at 25%, so probabilities mean the same thing whatever a run's mix. The test suite went from 30 to 56 tests, with 26 new edge cases including a real Chromium render.
- **Fixed along the way:**
  - The first rendering run started a browser per worker thread and crashed the GitHub runner. One shared browser now serves all threads.
  - A commit shipped unchanged weights because the calibration script was cut off before writing. Caught before the holdout run finished; the run was cancelled and restarted.

### 2026-12-07 · Day 1: fix what the first live run exposed

**Result:** 65.7% → 82.2% accuracy; false alarms 34.8% → 3.7% (holdout 2). The weekly run the same evening, on a fresh draw, scored 79.9% with 8.5% false alarms.

- **Domain age never fired.** The rdap.org redirector rate-limited every lookup. Registries are now found through IANA's RDAP bootstrap file and queried directly.
- **47 genuine sites hit a "proof" rule.** Minified code (`p.scr`, `t.exe`) read as installers, "bbb" inside image hashes read as a BBB seal, reCAPTCHA read as a phishing kit. Seals are now word-bounded, only kit, target and drainer IOK rules are gates, and canonical tags, FDIC claims, return promises and cloaking need context before they count as proof.
- **Free-host pages were judged by the host.** github.io's DNS and registration said nothing about the page. Those checks no longer run there; the page is judged by what it does.
- **Points were refitted** on a calibration half of the sources ([`calibrate.py`](../benchmarks/calibrate.py)). Holdout runs use the other half.
- **The checker counted uncalibrated points**, disagreed with the maker on half of all sites and pushed false alarms from 9% to 14% (holdout 1). It now reads calibrated strengths.

## What to work on next

Ranked by how many misses or false alarms each would remove. Updated 2026-12-09.

1. **False alarms on GitHub Pages** (5 of 30 in the 2026-12-09 holdout). Personal and project sites with little text and a contact form score like a free-host phish. The free-host rule should give more weight to what the page *asks for* and less to what it lacks.
2. **Keep every capture and replay new checks on all of them.** Each calibration run has only ~100–230 fakes, and a new check can only be fitted on runs made after it exists. Saving raw captures of calibration-half sites (as workflow artifacts, not in the repo) would let every new check be replayed offline on every past site.
3. **Cleaner genuine labels.** Gambling, piracy and adult sites from Tranco's lower bands make up about a quarter of false alarms. A second genuine source, such as sites of registered US businesses, would make the false-alarm rate more honest.
4. **Pages that look like a brand without naming it.** Copy the Phishpedia idea without a dataset: compare the page's favicon and logo with the brand's own, fetched live from the brand's domain.
5. **Hijacked homepages on old domains.** The optional Wayback lookup could compare today's homepage with the site's past.
6. **Domains still without an age** (35 of 476). .de and a few others publish no creation date at all. The first certificate in certificate-transparency logs is the next-best proxy.
7. **Measure the industry packs.** Phishing feeds rarely contain fake shops, loan scams or investment platforms, so most of the 87 industry checks are barely tested.
8. **Speed.** Median scan time went from ~40 s to ~110 s with the browser and the extra fetches. Fetching key pages, scripts and DNS in parallel would win most of that back.
