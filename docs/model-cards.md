# Inspectra model cards

Both versions inspect a **single aligned synthetic steel flange** from the fixed overhead camera. They rank unusual appearance. They cannot identify the physical cause, certify safety, classify arbitrary components or reject production units. No industrial operations, external weights or pretrained classifiers were involved.

## Shared protocol

- [Flange-256](model-data.md) has 64 independent normal training parts, 80 labelled validation parts and 120 locked test parts. Six demo images are outside those partitions. Run [both benchmark profiles](../ml/configs/) on CPU. The [immutable candidate snapshots](../ml/registry/) store software versions, hashes, timing, loss traces and every held-out image score.
- The API normalises EXIF orientation. The input becomes luminance in [0,1], bilinearly resampled across the entire field to 128 × 128. This assumes fixed framing. Non-square or off-centre uploads can produce misleading scores.
- For local distance d, use d / (d + 0.1) on each map cell. The image score applies that transform to the mean of the six largest distances. It is a bounded distance, **not a probability**. Bilinear projection restores original coordinates. The heatmap starts at 79% of the threshold and saturates at 147%. The box encloses all cells at or above the threshold. Separate hot spots can yield a wide box. Interpolation can remove isolated peaks.
- Choose each cutoff using the highest validation F1 over midpoints between consecutive scores and the minimum observed score. Ties favour the lower cutoff. Freeze both configurations before scoring the locked test. A binary flag means score ≥ cutoff. The console defers to a reviewer within ±0.03 or for poor image quality. A 256 × 256 grayscale frame is dark below mean intensity 43 or blurry below Laplacian variance 24. These are illustrative station rules. The synthetic evaluation uses only the uncertainty band and counts every binary decision.
- The frozen [test comparison](benchmark-evaluation.md) includes average precision, AUROC, confusion matrices and pooled IoU on defective images. Per-label support is only 20. [Scores](benchmark-scores.csv) and [CPU timings](benchmark.md) are available separately. Detection, localisation and review load should be compared together.

## recon-v1 · Learned reconstruction

[Run manifest](../ml/registry/recon-v1/manifest.json) · [Checkpoint](../ml/registry/recon-v1/weights.npz) · [Implementation](../ml/recon.py)

A fixed 4 × 4 grid of pooled illumination measurements feeds a learned linear decoder. Standardisation and the output bias come from the 64 normal training images. Mini-batch SGD updates 262,144 decoder parameters with squared reconstruction loss. Seed 1013, batch size 8, learning rate 0.035, 18 epochs. The final epoch is always retained. Mean squared pixel error fell from 0.000227 after epoch one to 0.0000864. A 3 × 3 average filters absolute residuals.

- Threshold 0.437689. On 120 test parts, 55 of 60 defects were flagged with one normal false alarm. F1 was 0.9483 and IoU 0.7128. Nine images fell within the review band. Four missed defects fell outside it.
- Four misses were scratches and one was a dent. The weak scratch in `test-043` scored 0.2949. The false alarm `test-116` scored 0.4411 and would enter review. Averaging residuals can suppress thin features. A second finer-scale branch is a testable next step.
- CPU fitting including data generation took 4.76 seconds here. The optional reconstruction graph exports to ONNX. Residuals and score reduction stay in NumPy.

## patch-v1 · Registered patch memory

[Run manifest](../ml/registry/patch-v1/manifest.json) · [Checkpoint](../ml/registry/patch-v1/weights.npz) · [Implementation](../ml/patch.py)

A fixed multiscale filter bank encodes mean luminance, horizontal, vertical and diagonal Haar components plus centre-surround contrast. Farthest-first sampling chooses 24 normal views from 64 with seed 1013. The stored float16 bank has 98,304 five-dimensional vectors. Each query patch compares only to the corresponding position in the references using Euclidean distance. The minimum distance forms a 64 × 64 field. This is a memory fit. There is no gradient update or pretrained backbone. Positional retrieval takes advantage of the fixture and keeps the demo CPU-sized.

- Threshold 0.282033. All 60 synthetic defects were flagged. Two of 60 normals were flagged. F1 was 0.9836 and IoU 0.5507. Seven images entered the review band, including both false alarms.
- The false alarms `test-006` and `test-078` scored 0.3066 and 0.2882. In the latter, the map exceeded threshold in a tiny region around x=82, y=147. Isolated changes and misregistration can trigger high local scores. The coarser field sacrifices boundary precision. Check fixture repeatability and evaluate independent batches before expanding the reference bank.
- CPU fitting including data generation took 4.81 seconds here. The reference vectors are fitted from original synthetic pixels. The API reads trusted numeric NPZ arrays with digest, key, shape and finiteness checks.

## Private dataset versions

The same two image anomaly detectors can fit one uploaded product category at a time. The reconstruction decoder learns from training normals across 18 epochs. Patch memory selects up to 24 training views and shrinks the bank when fewer are available. Each model records the dataset digest, preprocessing, training count, validation scores, cutoff, configuration and artifact checksum. An uploaded dataset is independent of the flange benchmark.

When known defects are available, the cutoff maximizes F1 on the labelled validation split. With only normal validation images, the cutoff is the empirical 95th percentile using the higher observation plus 0.03, capped just below 1. False alarms are observable. Defect recall, precision, F1, AUROC and average precision remain unknown. Mask IoU and locked test scores are unavailable for either custom mode. Validation scores help choose a cutoff and cannot estimate independent test performance.

The 128 × 128 luminance input can hide colour changes and tiny defects. Variations in position, lighting, focus and background can dominate an anomaly score. Split data by acquisition session when possible. Remove near-duplicates manually. The upload guard checks for exact duplicates after normalization. Use independent examples to check a model before drawing conclusions.

## Scope and rights

These checkpoints belong to the project and contain no third-party weights. No independent redistribution licence is granted. Trained workspace candidates may contain information about uploaded references. Keep them private. Human feedback does not alter either frozen evaluation. Real inspection would require an authorised dataset, traceable acquisition groups, local failure costs and a new evaluation before use.

