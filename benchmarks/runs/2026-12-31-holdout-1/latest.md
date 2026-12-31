Live run on **2026-12-31** (rules `2.2.0+aaf1d7da`): **467 websites** that were online at scan time, 230 confirmed fakes and 237 genuine sites (33 more went offline before they could be scanned). A site counts as flagged when its published band is High risk or Likely fake.

These sites come from the **holdout** half of every source. The calibrated points in [`data/weights.json`](src/webtrust/data/weights.json) were fitted on the other half, so no site here was used to tune the rules.

| | Accuracy | Precision | Recall (fakes caught) | False-positive rate | ROC AUC |
|---|---:|---:|---:|---:|---:|
| **Maker-checker (shipped rules)** | **83.5%** | 85.3% | 80.4% | 13.5% | 0.926 |
| Maker pass only | 85.4% | 91.3% | 77.8% | 7.2% | |
| Weights learned on this run (5-fold CV) | 88.4% | 89.3% | 87.0% | 10.1% | 0.948 |

Confusion matrix (shipped rules): 185 fakes flagged, 45 fakes missed, 32 genuine sites wrongly flagged, 205 genuine sites passed.

"Low risk" is the only verdict that tells someone to go ahead: 35 of 230 fakes (15.2%) received it. The other missed fakes were shown as Unverified.

Maker-checker: 72.8% agreed, 25.5% one band apart, 1.7% sent to human review; accuracy on the automatically decided sites was 83.4%. 6 gates failed to reproduce and were downgraded; 15 sites showed different content to different visitors.

| Source | Label | Sites | Flagged |
|---|---|---:|---:|
| github pages | genuine | 25 | 20.0% |
| openphish | fake | 63 | 95.2% |
| phishing.database | fake | 15 | 60.0% |
| scamsniffer | fake | 152 | 76.3% |
| tranco 1,001-50,000 | genuine | 82 | 15.9% |
| tranco 1-1,000 | genuine | 41 | 4.9% |
| tranco 50,001-500,000 | genuine | 89 | 13.5% |

![Score distribution](benchmarks/results/scores.svg)