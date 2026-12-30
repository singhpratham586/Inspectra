# Locked evaluation · Flange-256

Synthetic, registered steel flanges. All 64 training objects were normal. The 80 validation objects select a threshold independently for each candidate. No test images enter fitting or selection.

| Model | Split | n | Threshold | AUROC | AP | Precision | Recall | F1 | IoU |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| recon-v1 | validation | 80 | 0.4377 | 0.9956 | 0.9963 | 1.0000 | 0.9750 | 0.9873 | 0.7224 |
| recon-v1 | test | 120 | 0.4377 | 0.9839 | 0.9868 | 0.9821 | 0.9167 | 0.9483 | 0.7128 |
| patch-v1 | validation | 80 | 0.2820 | 0.9956 | 0.9963 | 1.0000 | 0.9750 | 0.9873 | 0.5485 |
| patch-v1 | test | 120 | 0.2820 | 0.9989 | 0.9989 | 0.9677 | 1.0000 | 0.9836 | 0.5507 |

Image flags use score ≥ threshold. Every example counts in the binary metrics, including review cases. Review reflects the ±0.03 uncertainty band. IoU pools native pixels on anomalous images only, using the frozen cutoff on the interpolated score field. This is a localisation measure, not the accuracy of a factory segmentation system.

| Model | Split | TN | FP | FN | TP | FPR | FNR | Review | Misses outside review |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| recon-v1 | validation | 40 | 0 | 1 | 39 | 0.0% | 2.5% | 7/80 (8.8%) | 1 |
| recon-v1 | test | 59 | 1 | 5 | 55 | 1.7% | 8.3% | 9/120 (7.5%) | 4 |
| patch-v1 | validation | 40 | 0 | 1 | 39 | 0.0% | 2.5% | 0/80 (0.0%) | 1 |
| patch-v1 | test | 58 | 2 | 0 | 60 | 3.3% | 0.0% | 7/120 (5.8%) | 0 |

## recon-v1 · test examples

TP test-001, test-003 · TN test-000, test-002 · FP test-116 · FN test-037, test-043 · review test-006, test-009

Flagged by label, including false alarms on normal parts

- dent 19/20 (95.0%)
- normal 1/60 (1.7%)
- scratch 16/20 (80.0%)
- stain 20/20 (100.0%)

Artifact SHA-256 `ba050dc0c83e2a5d0a355f393f8545efd05313f1733460de559280528df5550e`

## patch-v1 · test examples

TP test-001, test-003 · TN test-000, test-002 · FP test-006, test-078 · FN none · review test-006, test-028

Flagged by label, including false alarms on normal parts

- dent 20/20 (100.0%)
- normal 2/60 (3.3%)
- scratch 20/20 (100.0%)
- stain 20/20 (100.0%)

Artifact SHA-256 `8f206a71bbcb5a427dd318fa708c195ecb04a08449272721dad4834e69398708`

Shared test split SHA-256 `3141d2ee16432a5898fb6d7ad0baef54e11645ad0532608007474851b730df5d`

The split is balanced and entirely synthetic. The 20 cases per defect family cannot establish industrial reliability. Use the [model cards](model-cards.md) for failure analysis and the [CPU benchmark](benchmark.md) for timing conditions.
