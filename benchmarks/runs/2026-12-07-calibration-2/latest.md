Live run on **2026-12-07** (rules `2.0.0+1c7f896e`): **340 websites** that were online at scan time, 93 confirmed fakes and 247 genuine sites (6 more went offline before they could be scanned). A site counts as flagged when its published band is High risk or Likely fake.

| | Accuracy | Precision | Recall (fakes caught) | False-positive rate | ROC AUC |
|---|---:|---:|---:|---:|---:|
| **Maker-checker (shipped rules)** | **76.5%** | 55.0% | 77.4% | 23.9% | 0.837 |
| Maker pass only | 77.6% | 56.7% | 77.4% | 22.3% | |
| Weights learned on this run (5-fold CV) | 90.6% | 84.3% | 80.6% | 5.7% | 0.955 |

Confusion matrix (shipped rules): 72 fakes flagged, 21 fakes missed, 59 genuine sites wrongly flagged, 188 genuine sites passed.

Maker-checker: 81.8% agreed, 17.9% one band apart, 0.3% sent to human review; accuracy on the automatically decided sites was 76.4%. 0 gates failed to reproduce and were downgraded; 5 sites showed different content to different visitors.

| Source | Label | Sites | Flagged |
|---|---|---:|---:|
| github pages | genuine | 28 | 21.4% |
| openphish | fake | 54 | 75.9% |
| scamsniffer | fake | 39 | 79.5% |
| tranco 1,001-50,000 | genuine | 86 | 24.4% |
| tranco 1-1,000 | genuine | 33 | 18.2% |
| tranco 50,001-500,000 | genuine | 100 | 26.0% |

![Score distribution](benchmarks/results/scores.svg)