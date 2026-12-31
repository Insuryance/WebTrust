Live run on **2026-12-14** (rules `2.1.0+ce383e22`): **414 websites** that were online at scan time, 165 confirmed fakes and 249 genuine sites (5 more went offline before they could be scanned). A site counts as flagged when its published band is High risk or Likely fake.

These sites come from the **holdout** half of every source. The calibrated points in [`data/weights.json`](src/webtrust/data/weights.json) were fitted on the other half, so no site here was used to tune the rules.

| | Accuracy | Precision | Recall (fakes caught) | False-positive rate | ROC AUC |
|---|---:|---:|---:|---:|---:|
| **Maker-checker (shipped rules)** | **87.9%** | 85.7% | 83.6% | 9.2% | 0.938 |
| Maker pass only | 88.6% | 87.3% | 83.6% | 8.0% | |
| Weights learned on this run (5-fold CV) | 88.9% | 90.5% | 80.6% | 5.6% | 0.936 |

Confusion matrix (shipped rules): 138 fakes flagged, 27 fakes missed, 23 genuine sites wrongly flagged, 226 genuine sites passed.

"Low risk" is the only verdict that tells someone to go ahead: 8 of 165 fakes (4.8%) received it. The other missed fakes were shown as Unverified.

Maker-checker: 66.4% agreed, 32.9% one band apart, 0.7% sent to human review; accuracy on the automatically decided sites was 87.8%. 1 gates failed to reproduce and were downgraded; 15 sites showed different content to different visitors.

| Source | Label | Sites | Flagged |
|---|---|---:|---:|
| github pages | genuine | 31 | 12.9% |
| openphish | fake | 33 | 78.8% |
| phishing.database | fake | 8 | 62.5% |
| scamsniffer | fake | 124 | 86.3% |
| tranco 1,001-50,000 | genuine | 83 | 9.6% |
| tranco 1-1,000 | genuine | 38 | 2.6% |
| tranco 50,001-500,000 | genuine | 97 | 10.3% |

![Score distribution](benchmarks/results/scores.svg)