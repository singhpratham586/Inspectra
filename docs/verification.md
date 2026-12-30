# Release verification

The following evidence is specific to this synthetic demonstration.

| Check | Observation |
| --- | --- |
| Local Python | 43 tests passed across ML, uploads, storage, API, queue, real fitting and failures |
| Clean training | A second full run reproduced the bundled checkpoint SHA-256 values, frozen thresholds, predictions and aggregate results |
| ONNX | All 80 validation decisions matched, maximum absolute score difference 0.0000122 |
| Hosted readiness | HTTP 200 with Postgres, patch-v1 and recon-v1, request-driven stream and fitting disabled |
| Hosted routes | HTTP 200 for the homepage, workspace deep link, API docs, public metadata and synthetic scratch preview |
| Hosted inference | Normal 0.15067 pass, scratch 0.72245 fail, blurred 0.74693 review |
| Private upload | Uploaded the supplied synthetic PNG, fetched the heatmap, and checked a 256 × 256 map against the source-space defect region |
| Access and persistence | A second cookie jar could not read original or heatmap. Feedback survived a new state request. Reset preserved the second workspace |
| Model lifecycle | An actual shadow score was returned. The approved reconstruction model served the next request. Rollback restored patch-v1 |
| Event stream | Replayed from a persisted event ID, received an inference event, paused and read the resulting records |
| Live browser | All 11 Playwright checks passed against the deployed site. Public replay, three distinct predictions, one-click launch, pause, single-step, restart, refresh, review transition, valid and corrupt uploads passed |
| Responsive | Checked 390, 768, 1280 and 1440 CSS pixels with Chromium-based browsers. Captures include the real dashboard and evaluation views |
| Containers | [GitHub Actions](https://github.com/singhpratham586/Inspectra/actions/runs/52742129963) built the image on Linux and passed Compose startup, health and smoke checks. Windows Docker Desktop could not start from this session |

The first readiness request after the deployment correction took 4.17 seconds from this client. The next smoke run took 2.22 seconds for readiness. This includes networking and application startup and does not isolate cold-start cost. An earlier deployment selected a tooling-only Python configuration and returned HTTP 500. Moving those settings into dedicated files let Vercel install requirements.txt. Readiness and full workflow checks were repeated.

See the [workflow](../.github/workflows/verify.yml), [CPU measurements](benchmark.md), [held-out results](benchmark-evaluation.md) and [controlled lighting study](api.md#recorded-shift-study). No physical factory, real customer image corpus, GPU, PLC or automatic rejection policy was tested.

