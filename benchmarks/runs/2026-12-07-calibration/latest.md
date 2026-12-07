Live run on **2026-12-07** (rules `2.0.0+1c7f896e`): **342 websites** that were online at scan time, 94 confirmed fakes and 248 genuine sites (2 more went offline before they could be scanned). A site counts as flagged when its published band is High risk or Likely fake.

| | Accuracy | Precision | Recall (fakes caught) | False-positive rate | ROC AUC |
|---|---:|---:|---:|---:|---:|
| **Maker-checker (shipped rules)** | **77.2%** | 58.5% | 58.5% | 15.7% | 0.817 |
| Maker pass only | 77.2% | 58.7% | 57.4% | 15.3% | |
| Weights learned on this run (5-fold CV) | 88.3% | 81.4% | 74.5% | 6.5% | 0.934 |

Confusion matrix (shipped rules): 55 fakes flagged, 39 fakes missed, 39 genuine sites wrongly flagged, 209 genuine sites passed.

Maker-checker: 83.0% agreed, 16.7% one band apart, 0.3% sent to human review; accuracy on the automatically decided sites was 77.1%. 0 gates failed to reproduce and were downgraded; 5 sites showed different content to different visitors.

| Source | Label | Sites | Flagged |
|---|---|---:|---:|
| github pages | genuine | 30 | 13.3% |
| openphish | fake | 55 | 50.9% |
| scamsniffer | fake | 39 | 69.2% |
| tranco 1,001-50,000 | genuine | 79 | 12.7% |
| tranco 1-1,000 | genuine | 45 | 11.1% |
| tranco 50,001-500,000 | genuine | 94 | 21.3% |

![Score distribution](benchmarks/results/scores.svg)