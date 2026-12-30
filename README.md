[![Inspectra • Industrial visual inspection. A scan line crosses a steel flange.](docs/media/hero.gif)](https://inspectra-zeta.vercel.app)

[![Verify Inspectra](https://github.com/singhpratham586/Inspectra/actions/workflows/verify.yml/badge.svg?branch=main)](https://github.com/singhpratham586/Inspectra/actions/workflows/verify.yml)
**[Launch demo ↗](https://inspectra-zeta.vercel.app/app/live?demo=1)**  ·  **[Train a model](https://inspectra-zeta.vercel.app/app/training)**  ·  [Overview](https://inspectra-zeta.vercel.app)  ·  [API](https://inspectra-zeta.vercel.app/docs)  ·  [Five-minute tour](docs/demo.md)  ·  [Static banner](docs/media/hero.png)

# Inspectra

**Which part needs another look, and why?** A scratch can be subtle. A blurred camera frame can look more anomalous than an actual scratch. Inspectra gives the reviewer the original image, the model's spatial evidence, and a record of what happened next.

This is a computer vision portfolio project by **Pratham Singh Bisht**. The camera line, parts and machine signals are synthetic. Training, inference, heatmaps, user reviews, version changes and evaluation run on real code and stored artifacts. No external LLM key is required.

## Inspect a part

[![Flange-256 normal and scratched samples. The patch detector highlights a scratch near the upper right bolt hole.](docs/media/defect.gif)](https://inspectra-zeta.vercel.app/#inspection)

*Exported predictions from patch-v1 on the independent Flange-256 demo samples.* The normal part scores 0.151, the scratched part 0.722. The cutoff is 0.282. A score measures visual deviation. It has no probability calibration. [Static comparison](docs/media/defect.png) · [Try this image](docs/media/sample-input.png)

1. [Start the simulated line](https://inspectra-zeta.vercel.app/app/live?demo=1). The first three frames show a pass, a scratch and a blurred image that needs review.
2. Pause on a frame. Choose **Review this result**. Drag the split divider, zoom and change overlay opacity. Add a reason and check the saved judgement in **Activity**.
3. [Compare versions](https://inspectra-zeta.vercel.app/app/evaluation). Change a validation threshold, then switch to the locked test report. Try **Run in shadow** in the registry and inspect a part with both versions.
4. Enable **Simulate lighting shift**. Check the drift window and inspect the matched sensor observations under **Investigate**. Synthetic correlation cannot establish a machine fault.

## Train a model on the live demo

**[Upload your own dataset](https://inspectra-zeta.vercel.app/app/datasets?import=1)** to train exclusively on your images. Create a dataset, select a folder or multiple files under **Normal images**, then choose **Freeze dataset → Confirm split → Train on dataset**. Use 8–128 aligned, defect-free images of the same product. The app accepts PNG, JPEG and WebP stills up to 3.75 MiB each.

The default split holds out 20% of normals, rounded up. You can supply 2–32 separate validation normals instead. Add up to 32 known defects for validation if you want to measure recall and F1. Without labelled defects, Inspectra reports false alarms on the reserved normals. New models can inspect a held-out image or a fresh upload. The simulated flange line stays on the benchmark models.

Each 24-hour demo supports two private datasets. Inspectra stores 128 × 128 grayscale training images. Use non-confidential files you have permission to upload. See the [dataset guide](docs/demo.md#6-train-on-your-own-images) for limits and cleanup.

Open [Training](https://inspectra-zeta.vercel.app/app/training), choose **Reconstruction** and click **Start training**. Watch the 18 epochs, then check the loss and validation metrics. Select **Inspect with model** to try the new version on a scratched part. For the memory bank method choose **Patch memory** and **Start fitting**.

Selecting **Flange-256** uses 64 synthetic normal images plus any approved flange references. It scores 80 validation images and leaves the test set locked. Each run saves a private candidate. The station keeps its active model until the owner approves a promotion.

[![Recording of the built station stepping through four recorded inference results](docs/media/live.gif)](https://inspectra-zeta.vercel.app/app/live)

*Local browser recording, four real single-step requests.* [Static frame](docs/media/live.png) · [Homepage screenshot](docs/media/overview.png) · [Evaluation screenshot](docs/media/evaluation.png)

## What the test measured

The **Flange-256** generator produces aligned eight-hole steel parts with known masks. The two models used the same 64 normal training images, 80 validation images and 120 locked test images. The latter contain 60 normal parts and 20 of each defect type. Six separate demo images are excluded. Each threshold maximizes validation F1 before test evaluation.

| Test result | recon-v1 | patch-v1 |
| --- | ---: | ---: |
| Image AUROC | 0.9839 | 0.9989 |
| Precision / recall | 0.9821 / 0.9167 | 0.9677 / 1.0000 |
| F1 | 0.9483 | 0.9836 |
| Missed defects / 60 | 5 | 0 |
| False alarms / 60 | 1 | 2 |
| In review band / 120 | 9 | 7 |
| Pooled defect mask IoU | 0.7128 | 0.5507 |
| CPU p50 / p95, ms | 1.462 / 2.202 | 6.978 / 8.009 |

**Patch memory caught more scratches, while reconstruction traced tighter boundaries.** Both false alarms from patch memory fell within its review band. Four of the reconstruction model's five misses fell outside review. Binary metrics include every image. Neither abstention nor human correction counts as a perfect prediction.

- **recon-v1** learns a linear image decoder from pooled luminance using 18 epochs of mini-batch SGD. The spatial residual provides its anomaly map.
- **patch-v1** stores 24 selected normal feature grids. It compares each local descriptor with the same location in the memory bank. This assumes a registered fixture. The fixed multiscale features require no pretrained network.
- Windows, Ryzen 5 5600H, CPU, 128 × 128 model input. Timings use 10 warm-ups and 80 validation frames, batch and concurrency one. They include preprocessing and scoring and exclude HTTP, storage and rendering. ONNX Runtime matched 80/80 decisions but raised median reconstruction latency to 1.863 ms.

[Model cards](docs/model-cards.md) · [Test report and mistakes](docs/benchmark-evaluation.md) · [Per-image CSV](docs/benchmark-scores.csv) · [Benchmark and ONNX parity](docs/benchmark.md) · [Measured drift experiment](docs/api.md#recorded-shift-study)

## Model lifecycle

[![Animated walkthrough from dataset through preprocessing, fitting, inference, map, review and versioned feedback](docs/media/pipeline.gif)](https://inspectra-zeta.vercel.app/#workflow)

*Illustrated walkthrough.* [Static version](docs/media/pipeline.png)

```mermaid
flowchart LR
  UI[React console] <-->|REST and SSE| API[FastAPI]
  API --> P[CPU inference]
  R[Model registry] --> P
  P --> S[(Workspace store)]
  S --> H[Human review]
  H --> S
  API --> Q[Local job queue]
  Q --> W[Fitting worker]
  W --> E[Validation gate]
  E -->|candidate| R
  UI -->|owner approval| R
```

The service snapshots the exact model, threshold and preprocessor per result. A candidate must pass the complete validation policy before an owner can promote it. Shadow predictions are advisory. Rollback changes a pointer and preserves prior decisions. Reviewed labels never mutate the frozen test set.

Vercel Hobby hosts the static React client and Python API on one origin. Neon Free stores sessions, reviews, private images and trained checkpoints. Each 24-hour demo has four experiment slots and can run one fit at a time. Shared [training limits](docs/api.md#model-lifecycle) protect the free allowance. The inspection line advances on connected requests and may pause when the browser is inactive. Use **Settings → Reset demo → Delete my demo** to clear a workspace. Local installations default to SQLite WAL, a private file store and a supervised fitting subprocess.

[Architecture and rollback](docs/architecture.md) · [API and access control](docs/api.md) · [Verification record](docs/verification.md) · [Theme tokens](apps/web/src/theme.css)

## Local setup

Clone the repository and run the container with Docker Compose.

```sh
git clone https://github.com/singhpratham586/Inspectra.git
cd Inspectra
docker compose up --build --wait
```

Open [localhost:8000](http://127.0.0.1:8000/). The image includes both verified CPU checkpoints. Use `docker compose down` to stop the service while preserving the volume.

For development, use Python 3.13, Node 22 and an activated virtual environment. On Windows, activate it with `.venv\Scripts\Activate.ps1`. On macOS or Linux use `source .venv/bin/activate`.

```sh
python -m venv .venv
# Activate .venv in your shell before continuing.
python -m pip install -r requirements-dev.txt
npm ci --prefix apps/web
npm run build --prefix apps/web
python -m uvicorn services.api.main:app --port 8000 --no-access-log
```

### Reproduce the experiments

Run these from the repository root in the development environment. Each fit needs a fresh output directory to avoid replacing an earlier experiment. The final command exports the supported reconstruction graph, checks numerical and decision parity, then benchmarks both methods.

```sh
python -m ml.train --profile smoke --root runs/smoke
python -m ml.train --root runs/benchmark
python -m ml.evaluate --root runs/benchmark
python -m ml.benchmark --root runs/benchmark
```

[Experiment configuration](ml/configs/benchmark.json) · [Bundled registry](ml/registry) · [Data provenance and private benchmark](docs/model-data.md)

### Verify the release

With the server available, use a second shell. Browser tests use installed Chrome locally, or Playwright Chromium in CI.

```sh
python -m pytest -q
npm test --prefix apps/web
python -m scripts.smoke
npm run e2e --prefix apps/web
python -m scripts.smoke https://inspectra-zeta.vercel.app
```

To regenerate repository media, run `python -m scripts.readme_art`, `node apps/web/capture.mjs` and `python -m scripts.record` with a local server running. See [asset credits and rights](docs/assets.md).

## Limits

No real production images were evaluated. Camera pose, material finish, optics, defect prevalence and failure costs can all change the result. Misalignment and unusual illumination may dominate distance scores. The review band and drift alert are laboratory heuristics. Inspectra never commands machinery or rejects a physical part. Use non-sensitive sample images on the public demo.

