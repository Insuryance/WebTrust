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
