# Release verification

The following evidence is specific to this synthetic demonstration.

| Check | Observation |
| --- | --- |
| Local Python | 74 tests passed across ML, uploads, dataset splitting, storage, API, both private training methods, checkpoint recovery, quotas and interruptions |
| Private dataset browser test | A local browser submitted 17 normals across two batches and two defects. The job used 13 training images and six validation images, then served a held-out image and an unseen upload with the registered reconstruction checkpoint |
| Clean training | A second full run reproduced the bundled checkpoint SHA-256 values, frozen thresholds, predictions and aggregate results |
| ONNX | All 80 validation decisions matched, maximum absolute score difference 0.0000122 |
| Hosted readiness | HTTP 200 with Postgres, patch-v1 and recon-v1, request-driven stream and request-bound training |
| Hosted fitting | Two separate live runs of the 64-image recipes completed in 8.7 s for patch memory and 8.2 s for reconstruction as observed by the polling client. Both reported validation F1 0.9873 and recall 0.9750 on 80 images. These timings include network and polling delay. Neither candidate had a test result |
| Approved reference | An additional synthetic normal produced a 65-image, 18-epoch reconstruction fit with a distinct checkpoint digest. Its scratch inspection returned the new digest and a 0.7716 score. A separate cancellation published no candidate |
| Candidate isolation | A second session could neither select the newly fitted patch version nor read its heatmap. Promoting the candidate changed the next inspection. Rollback restored the original version |
| Hosted routes | HTTP 200 for the homepage, workspace deep link, API docs, public metadata and synthetic scratch preview |
| Hosted inference | Normal 0.15067 pass, scratch 0.72245 fail, blurred 0.74693 review |
| Private upload | Uploaded the supplied synthetic PNG, fetched the heatmap, and checked a 256 × 256 map against the source-space defect region |
| Access and persistence | A second cookie jar could not read original or heatmap. Feedback survived a new state request. Reset preserved the second workspace |
| Model lifecycle | An actual shadow score was returned. The approved reconstruction model served the next request. Rollback restored patch-v1 |
| Event stream | Replayed from a persisted event ID, received an inference event, paused and read the resulting records |
| Live browser | All 12 Playwright checks passed against the deployed site, including both training methods, reload during a run, registry links, candidate inference, responsive layouts and the inspection and review workflows |
| Responsive | Checked 390, 768, 1280 and 1440 CSS pixels with Chromium-based browsers. Captures include the real dashboard and evaluation views |
| Containers | [GitHub Actions](https://github.com/singhpratham586/Inspectra/actions/runs/52812360390) built the image on Linux and passed Compose startup, health and smoke checks. Windows Docker Desktop could not start from this session |

The first readiness request after the deployment correction took 4.17 seconds from this client. The next smoke run took 2.22 seconds for readiness. This includes networking and application startup and does not isolate cold-start cost. An earlier deployment selected a tooling-only Python configuration and returned HTTP 500. Moving those settings into dedicated files let Vercel install requirements.txt. Readiness and full workflow checks were repeated.

See the [workflow](../.github/workflows/verify.yml), [CPU measurements](benchmark.md), [held-out results](benchmark-evaluation.md) and [controlled lighting study](api.md#recorded-shift-study). No physical factory, real customer image corpus, GPU, PLC or automatic rejection policy was tested.

