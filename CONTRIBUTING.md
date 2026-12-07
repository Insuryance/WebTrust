# Contributing

1. `pip install -e ".[dev]"` and `pytest`. Tests run offline in a couple of seconds.
2. **A new check**: add it to `src/webtrust/data/catalog.json`, write a function with `@check("ID")` in `src/webtrust/checks/`,
   and add a test. Return `None` when the check doesn't apply, `unknown()` when it can't be evaluated, `clear()` or `hit(points, evidence)`.
3. **A site WebTrust gets wrong**: `webtrust snapshot <url> src/webtrust/data/examples/<name>.json`, strip anything personal,
   and add a test asserting the verdict you think is right.
4. **Rule changes go through review** (the maker-checker rule for rules): open a pull request, and a maintainer who didn't write it merges it.
   The benchmark workflow re-measures accuracy on every merge to `main`, so a change that hurts accuracy shows up in the README the same day.

Please don't add examples that name a real business as fraudulent unless that's a matter of public record.
