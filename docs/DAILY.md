# A day of work on WebTrust

Each day follows the same steps, so that every claim of improvement is measured the same way.

1. **Review.** Read the misses and false alarms of the latest evaluation run
   (`benchmarks/results/results.jsonl`, or the newest `benchmarks/runs/*/results.jsonl`). Group them by
   cause, not by site, and pick the biggest group.
2. **Change the rules.** Add or fix checks in `src/webtrust/checks/`, list each new check in
   `src/webtrust/data/catalog.json`, and add an edge case to `tests/test_edge_cases.py` for every
   rule. `pytest` must pass.
3. **Calibrate** on the calibration half only. Run the *Accuracy benchmark* workflow with
   `split=calibration`, a new seed and `out=benchmarks/runs/<date>-calibration`, then:

   ```bash
   python benchmarks/calibrate.py benchmarks/runs/<date>-calibration/results.jsonl \
       --prior benchmarks/runs/<previous>-calibration/weights.json
   ```

   Pool only runs made with the current checks: older runs don't contain the new ones. The script
   also fits the checker's thresholds; keep the previous `weights.json` next to its calibration run
   so the next refit can start from it.
4. **Test on unseen sites.** Run the workflow with `split=holdout`, a seed not used before and
   `readme=true`. Archive the output as `benchmarks/runs/<date>-holdout-<n>`. Never tune on a
   holdout run; if a holdout run reveals a bug, fix it and say so in the change note.
5. **Write it down.** Add `benchmarks/changes/<date>.md` (what changed, why, and the result), then
   run `python benchmarks/history.py` to rebuild [IMPROVEMENTS.md](IMPROVEMENTS.md).

The weekly scheduled run (Mondays) adds a fresh holdout reading with no changes, which shows how
much results move by chance.
