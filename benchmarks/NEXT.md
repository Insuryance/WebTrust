## What to work on next

Ranked by how many misses or false alarms each would remove. Updated 2026-12-31.

1. **Rethink "publish the riskier band".** When maker and checker are one band apart, the riskier one is shown. In most runs that costs little. Whenever the checker runs hot, though, it turns genuine "Unverified" sites into "High risk": on the first 2026-12-31 holdout, half of the false alarms came from it. Options are to show the maker's band with a "second scan saw more risk" note, or to publish the riskier band only when the checker's extra risk comes from a contradiction or a gate.
2. **Cleaner genuine labels.** Tranco's lower bands keep supplying freshly registered random domains (n7a9u6d8.com, q3h7m2.com) and casino sites that are themselves sketchy. They count as false alarms here. A second genuine source, such as sites of registered US businesses, would make the false-alarm rate more honest.
3. **Keep every capture, replay new checks on all of them.** Each calibration run has 300–400 fakes from a few campaigns, so weights swing with whichever campaign is live that week. Saving raw captures of calibration-half sites (as workflow artifacts, not in the repo) would let every new check be fitted on every past site.
4. **"Contact form only" on big media sites.** U-A10 now weighs +3, and news and finance portals (cnbc.com) often list no phone or address on the homepage. It should look at the pages behind "Contact" and "About" before it fires.
5. **Screenshot-level brand matching.** Icon matching catches copied favicons; kits that copy a brand's layout with a different icon still pass. A small logo detector on the rendered screenshot (Phishpedia's approach) is the next step up.
6. **Hijacked homepages on old domains.** The optional Wayback lookup could compare today's homepage with the site's past.
7. **Measure the industry packs.** Phishing feeds rarely contain fake shops, loan scams or investment platforms, so most of the 87 industry checks are barely tested.
