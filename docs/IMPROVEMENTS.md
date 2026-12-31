# How WebTrust gets better

Each day of work ends with a test on live websites that were **not** used to tune the rules: confirmed
phishing and scam pages from OpenPhish, Phishing.Database and ScamSniffer, against genuine sites from
Tranco and GitHub Pages. This page records each test and what changed before it.
How a day of work runs is in [DAILY.md](DAILY.md).

**Latest:** 90.9% accuracy on 450 live sites (2026-12-31 Holdout 2). **First run:** 65.7%.

![Accuracy, fakes caught and false alarms on every evaluation run](accuracy-history.svg)

## Every test on unseen sites

| Run | Sites | Accuracy | Precision | Fakes caught | Genuine sites wrongly flagged | Fakes given "Low risk" | Maker-checker agreed | Rules |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| [2026-12-31 Holdout 2](../benchmarks/runs/2026-12-31-holdout-2/latest.md) | 450 | 90.9% | 90.3% | 90.7% | 9.0% | 9 of 216 | 69.1% | `2.2.0+09d676c5` |
| [2026-12-31 Holdout 1](../benchmarks/runs/2026-12-31-holdout-1/latest.md) | 467 | 83.5% | 85.3% | 80.4% | 13.5% | 35 of 230 | 72.8% | `2.2.0+aaf1d7da` |
| [2026-12-21 Weekly](../benchmarks/runs/2026-12-21-weekly/latest.md) | 495 | 89.3% | 89.5% | 89.1% | 10.5% | 8 of 248 | 53.7% | `2.1.0+ce383e22` |
| [2026-12-14 Weekly](../benchmarks/runs/2026-12-14-weekly/latest.md) | 414 | 87.9% | 85.7% | 83.6% | 9.2% | 8 of 165 | 66.4% | `2.1.0+ce383e22` |
| [2026-12-09 Holdout 1](../benchmarks/runs/2026-12-09-holdout-1/latest.md) | 476 | 83.6% | 81.4% | 73.2% | 10.1% | 9 of 179 | 71.2% | `2.1.0+2361606a` |
| [2026-12-07 Weekly](../benchmarks/runs/2026-12-07-weekly/latest.md) | 437 | 79.9% | 85.3% | 64.6% | 8.5% | 21 of 189 | 78.7% | `2.0.0+1c7f896e` |
| [2026-12-07 Holdout 2](../benchmarks/runs/2026-12-07-holdout-2/latest.md) | 428 | 82.2% | 92.9% | 63.6% | 3.7% | 20 of 184 | 79.9% | `2.0.0+1c7f896e` |
| [2026-12-07 Holdout 1](../benchmarks/runs/2026-12-07-holdout-1/latest.md) | 459 | 80.0% | 81.4% | 72.9% | 14.1% | 2 of 210 | 51.9% | `2.0.0+1c7f896e` |
| [2026-12-07 First run](../benchmarks/runs/2026-12-07-baseline/latest.md) | 449 | 65.7% | 60.9% | 66.3% | 34.8% | 0 of 202 | 82.9% | `2.0.0+1c7f896e` |

Runs differ by a few points even with the same rules, because each draws different live sites. Read a single change of under ~4 points as noise.

Calibration runs, used only to fit weights: [2026-12-07 Calibration 1](../benchmarks/runs/2026-12-07-calibration/latest.md) (342 sites), [2026-12-07 Calibration 2](../benchmarks/runs/2026-12-07-calibration-2/latest.md) (340 sites), [2026-12-09 Calibration 1](../benchmarks/runs/2026-12-09-calibration/latest.md) (524 sites), [2026-12-31 Calibration 1](../benchmarks/runs/2026-12-31-calibration/latest.md) (675 sites), [2026-12-31 Calibration 2](../benchmarks/runs/2026-12-31-calibration-2/latest.md) (529 sites)

## What changed, day by day

### 2026-12-31 · Day 3: compare with other projects, judge personal sites fairly, match brand icons, fix the benchmark

**Result (holdout 2, 450 unseen live sites):**

| | Accuracy | Fakes caught | False alarms | Fakes given "Low risk" |
|---|---:|---:|---:|---:|
| Holdout 2 | 90.9% | 90.7% | 9.0% | 9 of 216 |
| Previous best (weekly run, 2026-12-21) | 89.3% | 89.1% | 10.5% | 8 of 248 |

GitHub Pages sites wrongly flagged fell to 8% (3 of 36), from 20–22% in December.

**Holdout 1 the same day scored only 83.5%, with 13.5% false alarms.** The checker thresholds fitted that morning counted two red groups as "High risk". Because a one-band disagreement shows the riskier band, 15 genuine sites the maker called "Unverified" were published as "High risk". The calibration run had already shown the cost (false alarms 4.5% → 7.7%). The thresholds are now fitted under a rule that they may not raise calibration false alarms by more than a point. Holdout 2 used a new sampling seed; 19 of its 234 genuine sites were also in holdout 1.

**Compared with other open-source projects** (now in the README): Phishpedia, PhishIntention and PhishLLM (logo and brand matching from USENIX Security papers), PhishLang (a client-side Chrome extension, NDSS 2026), Lookyloo (browser capture for analysts), phishing_catcher (domain-name scoring), and the many "URL features + random forest" repos. WebTrust was the only one with plain-language reasons, two independent scans and a public weekly test on unseen live sites. It lacked visual brand matching, a browser extension and basic repo hygiene.

What changed:
- **Personal and project sites.** Business-identity checks (legal name, address, contact details, named people) no longer run on pages that have real content, sell nothing, collect nothing and aren't on a brand-new domain.
  - The first version skipped them for *every* non-selling page. That let through a campaign of blank drainer pages on random domains (280 of 389 calibration fakes), so it was narrowed the same day.
  - A project page redirecting to its owner's domain no longer counts as a redirect away.
  - A formspree contact form is proof of nothing unless the page asks for secrets.
- **U-I15, brand icons.** The page's favicon is compared with each watched brand's own icon, fetched live from the brand's site, by two perceptual hashes. The first threshold matched simple shapes (Target's bullseye, Venmo's V) at 13 bits, so it was tightened to copies within 3–4 bits.
- **U-D21, generated names.** Registered names like `a48tqthd` or `kcdcmdlt` (digits between letter scraps, or almost no vowels).
- **Speed.** Everything after the landing page is fetched in parallel, and every request has a wall-clock read deadline. The median scan in the benchmark went from 92 s (12-21 weekly) to 56–58 s.
- **Benchmark.**
  - It runs on four machines and merges their results; the 2026-12-28 weekly run had died mid-scan on one machine.
  - Each site has a 5-minute limit.
  - The brand-icon fetch can no longer stall a run.
  - Phishing.Database is read from its new home (phish.co.za).
  - Every fake feed gets an equal quota.
  - A full run now takes about 20 minutes instead of 40–70.
- **Calibration.** `calibrate.py` fits the checker's thresholds together with the points. Refitting the points alone had left maker and checker agreeing on 53% of sites.
- **Repo.**
  - A Chrome extension that checks the current tab with your local WebTrust.
  - CI now lints, runs the browser tests with Chromium, and builds and health-checks the Docker image, which now includes the browser.
  - SECURITY.md, issue forms and Dependabot.
  - The weekly runs of 12-14 and 12-21 are archived.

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

Ranked by how many misses or false alarms each would remove. Updated 2026-12-31.

1. **Rethink "publish the riskier band".** When maker and checker are one band apart, the riskier one is shown. In most runs that costs little. Whenever the checker runs hot, though, it turns genuine "Unverified" sites into "High risk": on the first 2026-12-31 holdout, half of the false alarms came from it. Options are to show the maker's band with a "second scan saw more risk" note, or to publish the riskier band only when the checker's extra risk comes from a contradiction or a gate.
2. **Cleaner genuine labels.** Tranco's lower bands keep supplying freshly registered random domains (n7a9u6d8.com, q3h7m2.com) and casino sites that are themselves sketchy. They count as false alarms here. A second genuine source, such as sites of registered US businesses, would make the false-alarm rate more honest.
3. **Keep every capture, replay new checks on all of them.** Each calibration run has 300–400 fakes from a few campaigns, so weights swing with whichever campaign is live that week. Saving raw captures of calibration-half sites (as workflow artifacts, not in the repo) would let every new check be fitted on every past site.
4. **"Contact form only" on big media sites.** U-A10 now weighs +3, and news and finance portals (cnbc.com) often list no phone or address on the homepage. It should look at the pages behind "Contact" and "About" before it fires.
5. **Screenshot-level brand matching.** Icon matching catches copied favicons; kits that copy a brand's layout with a different icon still pass. A small logo detector on the rendered screenshot (Phishpedia's approach) is the next step up.
6. **Hijacked homepages on old domains.** The optional Wayback lookup could compare today's homepage with the site's past.
7. **Measure the industry packs.** Phishing feeds rarely contain fake shops, loan scams or investment platforms, so most of the 87 industry checks are barely tested.
