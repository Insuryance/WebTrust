Live run on **2026-12-07** (rules `2.0.0+1c7f896e`): **437 websites** that were online at scan time, 189 confirmed fakes and 248 genuine sites (4 more went offline before they could be scanned). A site counts as flagged when its published band is High risk or Likely fake.

These sites come from the **holdout** half of every source. The calibrated points in [`data/weights.json`](src/webtrust/data/weights.json) were fitted on the other half, so no site here was used to tune the rules.

| | Accuracy | Precision | Recall (fakes caught) | False-positive rate | ROC AUC |
|---|---:|---:|---:|---:|---:|
| **Maker-checker (shipped rules)** | **79.9%** | 85.3% | 64.6% | 8.5% | 0.885 |
| Maker pass only | 79.6% | 85.7% | 63.5% | 8.1% | |
| Weights learned on this run (5-fold CV) | 84.7% | 83.2% | 81.0% | 12.5% | 0.916 |

Confusion matrix (shipped rules): 122 fakes flagged, 67 fakes missed, 21 genuine sites wrongly flagged, 227 genuine sites passed.

"Low risk" is the only verdict that tells someone to go ahead: 21 of 189 fakes (11.1%) received it. The other missed fakes were shown as Unverified.

Maker-checker: 78.7% agreed, 20.8% one band apart, 0.5% sent to human review; accuracy on the automatically decided sites was 80.0%. 0 gates failed to reproduce and were downgraded; 8 sites showed different content to different visitors.

| Source | Label | Sites | Flagged |
|---|---|---:|---:|
| github pages | genuine | 38 | 15.8% |
| openphish | fake | 55 | 74.5% |
| phishing.database | fake | 17 | 17.6% |
| scamsniffer | fake | 117 | 66.7% |
| tranco 1,001-50,000 | genuine | 79 | 3.8% |
| tranco 1-1,000 | genuine | 37 | 5.4% |
| tranco 50,001-500,000 | genuine | 94 | 10.6% |

![Score distribution](benchmarks/results/scores.svg)