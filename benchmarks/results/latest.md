Live run on **2026-12-07** (rules `2.0.0+1c7f896e`): **449 websites** that were online at scan time, 202 confirmed fakes and 247 genuine sites (21 more went offline before they could be scanned). A site counts as flagged when its published band is High risk or Likely fake.

| | Accuracy | Precision | Recall (fakes caught) | False-positive rate | ROC AUC |
|---|---:|---:|---:|---:|---:|
| **Maker-checker (shipped rules)** | **65.7%** | 60.9% | 66.3% | 34.8% | 0.736 |
| Maker pass only | 64.8% | 60.6% | 62.4% | 33.2% | |
| Weights learned on this run (5-fold CV) | 89.3% | 87.0% | 89.6% | 10.9% | 0.960 |

Confusion matrix (shipped rules): 134 fakes flagged, 68 fakes missed, 86 genuine sites wrongly flagged, 161 genuine sites passed.

Maker-checker: 82.9% agreed, 15.6% one band apart, 1.6% sent to human review; accuracy on the automatically decided sites was 65.2%. 4 gates failed to reproduce and were downgraded; 3 sites showed different content to different visitors.

| Source | Label | Sites | Flagged |
|---|---|---:|---:|
| openphish | fake | 126 | 64.3% |
| scamsniffer | fake | 76 | 69.7% |
| tranco 1,001-50,000 | genuine | 106 | 35.8% |
| tranco 1-1,000 | genuine | 34 | 32.4% |
| tranco 50,001-500,000 | genuine | 107 | 34.6% |

![Score distribution](benchmarks/results/scores.svg)