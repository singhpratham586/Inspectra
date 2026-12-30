# CPU inference benchmark

AMD Ryzen 5 5600H with Radeon Graphics · Windows · Python 3.13.5 · NumPy 2.5.5 · Pillow 13.0.0 · ONNX Runtime 1.32.0.

Each path ran ten warmups followed by the same 80 validation images in manifest order, batch size one, one request at a time. ONNX Runtime used one CPU thread. Input was decoded 256 × 256 RGB in memory. Timing covers luminance conversion, resize to 128 × 128, model execution, spatial scores and reduction to one image score. It excludes registry access, disk I/O, overlay rendering and HTTP.

| Path | Artifact bytes | Preprocess p50 ms | Total p50 ms | Total p95 ms | Images/s |
|---|---:|---:|---:|---:|---:|
| recon-v1 · NumPy | 977,312 | 0.721 | 1.462 | 2.202 | 603.2 |
| recon-v1 · ONNX CPU | 1,114,715 | 0.995 | 1.863 | 2.090 | 576.2 |
| patch-v1 · NumPy | 568,966 | 1.080 | 6.978 | 8.009 | 145.4 |

Process RSS after all three paths was 146.62 MiB including cached frames, both models and the ONNX runtime. This is one observed workload. Host scheduling and CPU load can change absolute timings.

## Export parity

On 80 validation images the maximum absolute reconstruction difference was 5.96e-06 on a 0–1 input scale. Maximum score error was 1.22e-05. Binary decisions differed on 0 images. The check fails at an error above 0.0001 or any decision difference.

The ONNX graph implements the fixed pooling encoder, normalisation and learned linear decoder. NumPy computes residuals and reduces scores. Patch retrieval remains in NumPy. The API uses the original verified NPZ checkpoints. The optional ONNX export is for benchmarking.

ONNX SHA-256 `356e06e2ffa13b353ce8465a2f5a54ea142d1e9ec3cef4329b00c3e8701e128e`

Run `python -m ml.benchmark` against the bundled pair, or pass `--root runs/benchmark` after training both models. Output defaults to `runs/benchmark-report`. See the [held-out evaluation](benchmark-evaluation.md) for quality measures.
