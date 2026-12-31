Live run on **2026-12-21** (rules `2.1.0+ce383e22`): **495 websites** that were online at scan time, 248 confirmed fakes and 247 genuine sites (5 more went offline before they could be scanned). A site counts as flagged when its published band is High risk or Likely fake.

These sites come from the **holdout** half of every source. The calibrated points in [`data/weights.json`](src/webtrust/data/weights.json) were fitted on the other half, so no site here was used to tune the rules.

| | Accuracy | Precision | Recall (fakes caught) | False-positive rate | ROC AUC |
|---|---:|---:|---:|---:|---:|
| **Maker-checker (shipped rules)** | **89.3%** | 89.5% | 89.1% | 10.5% | 0.900 |
| Maker pass only | 89.3% | 89.8% | 88.7% | 10.1% | |
| Weights learned on this run (5-fold CV) | 88.1% | 87.4% | 89.1% | 13.0% | 0.945 |

Confusion matrix (shipped rules): 221 fakes flagged, 27 fakes missed, 26 genuine sites wrongly flagged, 221 genuine sites passed.

"Low risk" is the only verdict that tells someone to go ahead: 8 of 248 fakes (3.2%) received it. The other missed fakes were shown as Unverified.

Maker-checker: 53.7% agreed, 46.1% one band apart, 0.2% sent to human review; accuracy on the automatically decided sites was 89.3%. 0 gates failed to reproduce and were downgraded; 10 sites showed different content to different visitors.

| Source | Label | Sites | Flagged |
|---|---|---:|---:|
| github pages | genuine | 36 | 22.2% |
| openphish | fake | 26 | 84.6% |
| phishing.database | fake | 15 | 26.7% |
| scamsniffer | fake | 207 | 94.2% |
| tranco 1,001-50,000 | genuine | 84 | 4.8% |
| tranco 1-1,000 | genuine | 33 | 6.1% |
| tranco 50,001-500,000 | genuine | 94 | 12.8% |

![Score distribution](benchmarks/results/scores.svg)