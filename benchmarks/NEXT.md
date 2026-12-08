## What to work on next

Ranked by how many misses or false alarms each would remove, from the review of 2026-12-09.

1. **Keep every capture, replay new checks on all of them.** Each calibration run only has ~100–200 fakes, and a new check can only be fitted on runs made after it exists. Saving the raw captures of calibration-half sites (as workflow artifacts, not in the repo) would let every new check be replayed offline on every past site, and make weights far less noisy.
2. **Pages that look like a brand without naming it.** Free-host phishing and wallet drainers often copy a brand's look with no brand name in the text. Comparing the page's favicon and logo with the brand's own (fetched live from the brand's domain, Phishpedia-style) needs no stored dataset.
3. **Hijacked homepages on old domains** (15 of 121 misses on 2026-12-07). The optional Wayback lookup could compare today's homepage with the site's past.
4. **Domains with no age.** .de and some other registries publish no creation date over RDAP or WHOIS. The first certificate date from certificate-transparency logs is the next-best proxy.
5. **Measure the industry packs.** Phishing feeds rarely contain fake shops, loan scams or investment platforms, so the 87 industry checks are barely tested. The benchmark needs labelled sources for those (regulator warning lists can label the benchmark without becoming a check).
6. **Cleaner genuine labels.** Tranco's lower bands include spam and gambling domains that count as false alarms. A second genuine source (for example, sites of registered US businesses) would make the false-alarm rate more honest.
7. **Speed.** A scan takes ~40 s, mostly sequential fetches. Fetching key pages, scripts and DNS in parallel would roughly halve it.
