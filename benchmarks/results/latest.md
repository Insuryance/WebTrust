Live run on **2026-12-07** (rules `2.0.0+1c7f896e`): **428 websites** that were online at scan time, 184 confirmed fakes and 244 genuine sites (15 more went offline before they could be scanned). A site counts as flagged when its published band is High risk or Likely fake.

These sites come from the **holdout** half of every source. The calibrated points in [`data/weights.json`](src/webtrust/data/weights.json) were fitted on the other half, so no site here was used to tune the rules.

| | Accuracy | Precision | Recall (fakes caught) | False-positive rate | ROC AUC |
|---|---:|---:|---:|---:|---:|
| **Maker-checker (shipped rules)** | **82.2%** | 92.9% | 63.6% | 3.7% | 0.912 |
| Maker pass only | 82.5% | 93.6% | 63.6% | 3.3% | |
| Weights learned on this run (5-fold CV) | 85.3% | 82.4% | 83.7% | 13.5% | 0.937 |

Confusion matrix (shipped rules): 117 fakes flagged, 67 fakes missed, 9 genuine sites wrongly flagged, 235 genuine sites passed.

Maker-checker: 79.9% agreed, 19.2% one band apart, 0.9% sent to human review; accuracy on the automatically decided sites was 82.1%. 3 gates failed to reproduce and were downgraded; 3 sites showed different content to different visitors.

| Source | Label | Sites | Flagged |
|---|---|---:|---:|
| github pages | genuine | 30 | 3.3% |
| openphish | fake | 68 | 70.6% |
| phishing.database | fake | 5 | 20.0% |
| scamsniffer | fake | 111 | 61.3% |
| tranco 1,001-50,000 | genuine | 85 | 2.4% |
| tranco 1-1,000 | genuine | 34 | 2.9% |
| tranco 50,001-500,000 | genuine | 95 | 5.3% |

![Score distribution](benchmarks/results/scores.svg)