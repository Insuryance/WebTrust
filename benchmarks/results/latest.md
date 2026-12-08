Live run on **2026-12-08** (rules `2.1.0+2361606a`): **476 websites** that were online at scan time, 179 confirmed fakes and 297 genuine sites (7 more went offline before they could be scanned). A site counts as flagged when its published band is High risk or Likely fake.

These sites come from the **holdout** half of every source. The calibrated points in [`data/weights.json`](src/webtrust/data/weights.json) were fitted on the other half, so no site here was used to tune the rules.

| | Accuracy | Precision | Recall (fakes caught) | False-positive rate | ROC AUC |
|---|---:|---:|---:|---:|---:|
| **Maker-checker (shipped rules)** | **83.6%** | 81.4% | 73.2% | 10.1% | 0.911 |
| Maker pass only | 83.8% | 82.3% | 72.6% | 9.4% | |
| Weights learned on this run (5-fold CV) | 86.6% | 87.1% | 75.4% | 6.7% | 0.926 |

Confusion matrix (shipped rules): 131 fakes flagged, 48 fakes missed, 30 genuine sites wrongly flagged, 267 genuine sites passed.

"Low risk" is the only verdict that tells someone to go ahead: 9 of 179 fakes (5.0%) received it. The other missed fakes were shown as Unverified.

Maker-checker: 71.2% agreed, 27.9% one band apart, 0.8% sent to human review; accuracy on the automatically decided sites was 83.5%. 1 gates failed to reproduce and were downgraded; 12 sites showed different content to different visitors.

| Source | Label | Sites | Flagged |
|---|---|---:|---:|
| github pages | genuine | 42 | 11.9% |
| openphish | fake | 30 | 80.0% |
| phishing.database | fake | 15 | 13.3% |
| scamsniffer | fake | 134 | 78.4% |
| tranco 1,001-50,000 | genuine | 94 | 9.6% |
| tranco 1-1,000 | genuine | 44 | 6.8% |
| tranco 50,001-500,000 | genuine | 117 | 11.1% |

![Score distribution](benchmarks/results/scores.svg)