Live run on **2026-12-31** (rules `2.2.0+5f700740`): **529 websites** that were online at scan time, 309 confirmed fakes and 220 genuine sites (36 more went offline before they could be scanned). A site counts as flagged when its published band is High risk or Likely fake.

| | Accuracy | Precision | Recall (fakes caught) | False-positive rate | ROC AUC |
|---|---:|---:|---:|---:|---:|
| **Maker-checker (shipped rules)** | **92.4%** | 96.2% | 90.6% | 5.0% | 0.955 |
| Maker pass only | 92.4% | 96.2% | 90.6% | 5.0% | |
| Weights learned on this run (5-fold CV) | 93.6% | 94.8% | 94.2% | 7.3% | 0.975 |

Confusion matrix (shipped rules): 280 fakes flagged, 29 fakes missed, 11 genuine sites wrongly flagged, 209 genuine sites passed.

"Low risk" is the only verdict that tells someone to go ahead: 9 of 309 fakes (2.9%) received it. The other missed fakes were shown as Unverified.

Maker-checker: 53.9% agreed, 43.9% one band apart, 2.3% sent to human review; accuracy on the automatically decided sites was 92.3%. 17 gates failed to reproduce and were downgraded; 14 sites showed different content to different visitors.

| Source | Label | Sites | Flagged |
|---|---|---:|---:|
| github pages | genuine | 23 | 0.0% |
| openphish | fake | 65 | 90.8% |
| phishing.database | fake | 21 | 61.9% |
| scamsniffer | fake | 223 | 93.3% |
| tranco 1,001-50,000 | genuine | 85 | 5.9% |
| tranco 1-1,000 | genuine | 36 | 2.8% |
| tranco 50,001-500,000 | genuine | 76 | 6.6% |

![Score distribution](benchmarks/results/scores.svg)