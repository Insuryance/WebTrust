Live run on **2026-12-07** (rules `2.0.0+1c7f896e`): **459 websites** that were online at scan time, 210 confirmed fakes and 249 genuine sites (3 more went offline before they could be scanned). A site counts as flagged when its published band is High risk or Likely fake.

These sites come from the **holdout** half of every source. The calibrated points in [`data/weights.json`](src/webtrust/data/weights.json) were fitted on the other half, so no site here was used to tune the rules.

| | Accuracy | Precision | Recall (fakes caught) | False-positive rate | ROC AUC |
|---|---:|---:|---:|---:|---:|
| **Maker-checker (shipped rules)** | **80.0%** | 81.4% | 72.9% | 14.1% | 0.874 |
| Maker pass only | 81.5% | 86.5% | 70.5% | 9.2% | |
| Weights learned on this run (5-fold CV) | 86.1% | 85.8% | 83.3% | 11.6% | 0.918 |

Confusion matrix (shipped rules): 153 fakes flagged, 57 fakes missed, 35 genuine sites wrongly flagged, 214 genuine sites passed.

Maker-checker: 51.9% agreed, 45.5% one band apart, 2.6% sent to human review; accuracy on the automatically decided sites was 79.4%. 2 gates failed to reproduce and were downgraded; 6 sites showed different content to different visitors.

| Source | Label | Sites | Flagged |
|---|---|---:|---:|
| github pages | genuine | 39 | 20.5% |
| openphish | fake | 69 | 76.8% |
| phishing.database | fake | 17 | 23.5% |
| scamsniffer | fake | 124 | 77.4% |
| tranco 1,001-50,000 | genuine | 75 | 12.0% |
| tranco 1-1,000 | genuine | 36 | 11.1% |
| tranco 50,001-500,000 | genuine | 99 | 14.1% |

![Score distribution](benchmarks/results/scores.svg)