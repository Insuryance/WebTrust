Live run on **2026-12-08** (rules `2.1.0+b9436c0b`): **524 websites** that were online at scan time, 228 confirmed fakes and 296 genuine sites (6 more went offline before they could be scanned). A site counts as flagged when its published band is High risk or Likely fake.

| | Accuracy | Precision | Recall (fakes caught) | False-positive rate | ROC AUC |
|---|---:|---:|---:|---:|---:|
| **Maker-checker (shipped rules)** | **83.8%** | 89.9% | 70.6% | 6.1% | 0.919 |
| Maker pass only | 83.6% | 90.3% | 69.7% | 5.7% | |
| Weights learned on this run (5-fold CV) | 85.9% | 84.4% | 82.9% | 11.8% | 0.934 |

Confusion matrix (shipped rules): 161 fakes flagged, 67 fakes missed, 18 genuine sites wrongly flagged, 278 genuine sites passed.

"Low risk" is the only verdict that tells someone to go ahead: 18 of 228 fakes (7.9%) received it. The other missed fakes were shown as Unverified.

Maker-checker: 77.7% agreed, 22.1% one band apart, 0.2% sent to human review; accuracy on the automatically decided sites was 83.7%. 4 gates failed to reproduce and were downgraded; 12 sites showed different content to different visitors.

| Source | Label | Sites | Flagged |
|---|---|---:|---:|
| github pages | genuine | 35 | 11.4% |
| openphish | fake | 43 | 67.4% |
| phishing.database | fake | 20 | 40.0% |
| scamsniffer | fake | 165 | 75.2% |
| tranco 1,001-50,000 | genuine | 117 | 5.1% |
| tranco 1-1,000 | genuine | 40 | 2.5% |
| tranco 50,001-500,000 | genuine | 104 | 6.7% |

![Score distribution](benchmarks/results/scores.svg)