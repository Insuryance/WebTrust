Live run on **2026-12-31** (rules `2.2.0+68a45d15`): **675 websites** that were online at scan time, 389 confirmed fakes and 286 genuine sites (25 more went offline before they could be scanned). A site counts as flagged when its published band is High risk or Likely fake.

| | Accuracy | Precision | Recall (fakes caught) | False-positive rate | ROC AUC |
|---|---:|---:|---:|---:|---:|
| **Maker-checker (shipped rules)** | **62.2%** | 91.4% | 38.0% | 4.9% | 0.908 |
| Maker pass only | 62.2% | 91.4% | 38.0% | 4.9% | |
| Weights learned on this run (5-fold CV) | 90.7% | 91.2% | 92.8% | 12.2% | 0.967 |

Confusion matrix (shipped rules): 148 fakes flagged, 241 fakes missed, 14 genuine sites wrongly flagged, 272 genuine sites passed.

"Low risk" is the only verdict that tells someone to go ahead: 110 of 389 fakes (28.3%) received it. The other missed fakes were shown as Unverified.

Maker-checker: 68.0% agreed, 30.2% one band apart, 1.8% sent to human review; accuracy on the automatically decided sites was 61.7%. 5 gates failed to reproduce and were downgraded; 19 sites showed different content to different visitors.

| Source | Label | Sites | Flagged |
|---|---|---:|---:|
| github pages | genuine | 39 | 7.7% |
| openphish | fake | 64 | 76.6% |
| scamsniffer | fake | 325 | 30.5% |
| tranco 1,001-50,000 | genuine | 87 | 2.3% |
| tranco 1-1,000 | genuine | 56 | 3.6% |
| tranco 50,001-500,000 | genuine | 104 | 6.7% |

![Score distribution](benchmarks/results/scores.svg)