# Security

WebTrust fetches pages that are often hostile. If you find a way for a scanned page to reach a
private network address (SSRF), run code in the scanner, read local files, or break out of the
headless browser's limits, please report it privately through GitHub's
[security advisory form](https://github.com/Insuryance/WebTrust/security/advisories/new) rather than
a public issue.

What the scanner already does:

- every request, including the headless browser's, is refused if the host resolves to a private,
  loopback, link-local or reserved address;
- the browser refuses downloads, media and fonts, and each page gets a hard time limit;
- the web app rate-limits scans per IP and stores no page content: only hashed fingerprints of flagged pages, so the same kit can be recognised on another site.

To report a site WebTrust gets wrong, use the *Wrong verdict* issue form instead.
