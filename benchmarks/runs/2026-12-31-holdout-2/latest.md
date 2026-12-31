Live run on **2026-12-31** (rules `2.2.0+09d676c5`): **450 websites** that were online at scan time, 216 confirmed fakes and 234 genuine sites (50 more went offline before they could be scanned). A site counts as flagged when its published band is High risk or Likely fake.

These sites come from the **holdout** half of every source. The calibrated points in [`data/weights.json`](src/webtrust/data/weights.json) were fitted on the other half, so no site here was used to tune the rules.

| | Accuracy | Precision | Recall (fakes caught) | False-positive rate | ROC AUC |
|---|---:|---:|---:|---:|---:|
| **Maker-checker (shipped rules)** | **90.9%** | 90.3% | 90.7% | 9.0% | 0.950 |
| Maker pass only | 91.6% | 93.6% | 88.4% | 5.6% | |
| Weights learned on this run (5-fold CV) | 91.1% | 93.6% | 87.5% | 5.6% | 0.965 |

Confusion matrix (shipped rules): 196 fakes flagged, 20 fakes missed, 21 genuine sites wrongly flagged, 213 genuine sites passed.

"Low risk" is the only verdict that tells someone to go ahead: 9 of 216 fakes (4.2%) received it. The other missed fakes were shown as Unverified.

Maker-checker: 69.1% agreed, 28.2% one band apart, 2.7% sent to human review; accuracy on the automatically decided sites was 90.6%. 20 gates failed to reproduce and were downgraded; 14 sites showed different content to different visitors.

| Source | Label | Sites | Flagged |
|---|---|---:|---:|
| github pages | genuine | 36 | 8.3% |
| openphish | fake | 59 | 93.2% |
| phishing.database | fake | 17 | 52.9% |
| scamsniffer | fake | 140 | 94.3% |
| tranco 1,001-50,000 | genuine | 90 | 10.0% |
| tranco 1-1,000 | genuine | 34 | 5.9% |
| tranco 50,001-500,000 | genuine | 74 | 9.5% |

![Score distribution](benchmarks/results/scores.svg)