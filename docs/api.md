# Inspection service

The FastAPI server hosts the compiled client and the same-origin API. Run one local ASGI process per data directory. The local supervisor launches fitting in a separate Python process and the line scheduler uses its own thread. Camera captures, sensor readings and model promotions are simulations. Predictions, persisted decisions, training and validation use actual code and artifacts.

## Start and probe

From the repository root, with the Python 3.13 virtual environment activated, run the following commands.

```sh
python -m pip install -r requirements-dev.txt
npm ci --prefix apps/web
npm run build --prefix apps/web
python -m uvicorn services.api.main:app --host 127.0.0.1 --port 8000
```

Open the [overview](http://127.0.0.1:8000/), [API documentation](http://127.0.0.1:8000/docs) or [OpenAPI contract](http://127.0.0.1:8000/openapi.json). Check `GET /api/health` for liveness and `GET /api/ready` for storage, registered artifacts, worker availability and stream mode. The standalone frontend build is optional for API tests.

This example creates a disposable demo and runs an inspection. Run it in a second Python process. The final request deletes only the demo created by that client.

```python
import httpx

with httpx.Client(base_url="http://127.0.0.1:8000/api/", timeout=30) as c:
    workspace = c.get("state").raise_for_status().json()["workspace"]
    assert workspace["demo"]
    result = c.post("inspect", json={"sample": "scratch"}).raise_for_status().json()
    print(result["model"], result["decision"], result["regions"])
    c.post("review", json={
        "inspection": result["id"], "label": "fail", "reason": "Visible surface mark"
    }).raise_for_status()
    assert c.get("state").json()["reviews"][0]["inspection"] == result["id"]
    c.post("reset", json={}).raise_for_status()
```

## Session and storage boundaries

- `GET /api/state` issues an opaque 24-hour HttpOnly, SameSite=Lax cookie on first use. Only a digest is stored. Each anonymous visitor owns an isolated demo. Its owner can preview another role in Settings and switch back. A team credential cannot switch roles through that route.
- Optional team sign-in uses `POST /api/signin` with a JSON `token` field. Set independent random secrets of at least 24 characters in `INSPECTRA_OWNER_TOKEN`, `INSPECTRA_ENGINEER_TOKEN`, `INSPECTRA_REVIEWER_TOKEN` or `INSPECTRA_VIEWER_TOKEN`. Keep these server-side. Only configured roles are enabled. Tokens grant access to one shared team workspace. Audit attribution uses role and a session identifier. Shared role tokens do not identify an individual person. Deploy an identity provider before relying on individual accountability.
- `POST /api/signout` rotates the session and starts a new demo. Team records persist. `POST /api/reset` deletes the caller's demo, revokes its session and returns a fresh demo. Team resets are forbidden. Access expires immediately at the deadline. The local scheduler checks for expired records every ten minutes. A function also purges expired demos at startup, so physical cleanup on an idle host may lag expiry.
- Local state uses SQLite WAL, versioned migrations and private files below `INSPECTRA_HOME` (default `.inspectra`). Back up the database, uploaded objects and candidate directories together while the service is stopped. The distributed reference models are in [ml/registry](../ml/registry).
- Setting `DATABASE_URL` selects PostgreSQL. Hosted uploads use private PostgreSQL large objects with workspace-scoped metadata and deletion triggers. Synthetic frames replay from their generator, recorded gain and image hash. Heatmaps replay against the original model checksum and threshold. Request a fresh state snapshot if a signed link expires. Each private URL is session-bound and valid for 10–20 minutes. Uploaded image bytes and weights are never returned by the state endpoint.
- `VERCEL=1` requires persistent storage for workspaces and enables secure cookies by default. With `DATABASE_URL`, the same Python function can fit and serve candidates. Public inference on bundled specimens remains available without a database. A serverless line advances only while requests arrive. Use one supervisor for a local installation.
- Deploy behind HTTPS with `INSPECTRA_SECURE=1`. Origin checks and same-origin routing protect browser mutations. No cross-origin API is enabled. In-process rate limits are per observed client and reset every minute. They do not coordinate across replicas. At the edge, enforce independent rate and body limits. Redact cookies, query strings and uploaded content from access logs.

## Route guide

All paths below start with `/api`. Send JSON for mutations except the three multipart endpoints. Responses include `X-Request-ID`. Errors provide a human-readable `detail`. Never include secrets in URL parameters.

| Route | Access | Effect |
| --- | --- | --- |
| GET /public, /samples/{id} | Public | Synthetic dataset metadata, model reports and renderings |
| GET /preview/{sample} | Public | New unrecorded patch-v1 inference on a demo sample |
| GET /state, /events | Workspace | Snapshot or persistent event stream for one workspace |
| POST /inspect | Reviewer or higher | Inspect a catalog sample with an optional registered model |
| POST /upload, /preview | Reviewer or higher | Multipart file for inference or validation-only preview |
| POST /references | Engineer or owner | Approve one multipart file as an additional normal reference |
| POST /datasets | Engineer or owner | Create a private dataset with a JSON name |
| POST /datasets/{id}/images | Engineer or owner | Append a multipart batch to one draft group |
| POST /datasets/{id}/remove | Engineer or owner | Remove a draft image by JSON id |
| POST /datasets/{id}/freeze | Engineer or owner | Resolve the training and validation split and freeze its digest |
| POST /datasets/{id}/delete | Engineer or owner | Remove a dataset that no experiment references |
| GET /datasets/{id}/images/{image_id} | Signed workspace session | Read a normalized preview through the expiring link from state |
| POST /review | Reviewer or higher | Append a label, reason and reviewer to a prior inspection |
| POST /stream | Reviewer or higher | Play, pause, step, restart or configure a simulated batch |
| POST /train, /jobs | Engineer or owner | Queue a fixed recipe, cancel or retry |
| POST /models | Engineer or owner | Re-evaluate validation or toggle a shadow model |
| POST /models | Owner | Approve a promotion or roll back to the previous model |
| POST /settings | Owner | Rename the station or preview demo roles |
| POST /reset | Demo owner | Reset even when previewing a lower role |

The state response contains the latest 500 inspections, 1,000 labels and 250 events. Reviews never overwrite model decisions. The snapshot includes stored validation rows for threshold exploration and frozen test reports when available. Candidate test metrics remain absent. The registry accepts no model uploads or arbitrary training commands.

## Camera and inference

Uploads accept a single decoded JPEG, PNG or WebP image, up to 5 MiB, 64–4096 pixels per side and 8 million pixels total. Hosting limits may be smaller. The decoder checks the declared type against the file, applies EXIF orientation and discards metadata. Preview hashes identify submitted bytes. Inspection and reference hashes identify normalized RGB pixels. Uploaded images are not valid benchmarks without registered camera geometry and human ground truth.

Predictions use the [documented model pipeline](model-cards.md). Regions use the oriented original image coordinates, with inclusive left/top and exclusive right/bottom bounds. A quality flag or a score within ±0.03 of threshold routes the part to review. The quality screen checks blur, dark or overexposed images, and an aspect ratio outside 0.9–1.1. Other images at or above threshold fail. Scores are bounded distances. The measured latency is the model call in milliseconds, excluding network and database work.

## Private datasets

Use `GET /api/state` to open a demo and retain its cookie. Send `{"name":"Relay housings"}` to `POST /api/datasets`. Post one to sixteen `files` fields and one `kind` field to `/api/datasets/{id}/images` with a total multipart size of at most 4 MiB. Each group has its own limit.

| kind | Count | Use |
| --- | ---: | --- |
| normal | 8–128 | Fit on normal examples, reserving one in five rounded up if no separate normals are supplied |
| validation | 0 or 2–32 | Separate normal validation images |
| defect | 0–32 | Validation defects only |

All images in a batch must decode and have distinct normalized pixel hashes within the dataset. Each accepted batch commits as a unit. The server applies EXIF orientation, converts to grayscale, resamples to 128 × 128 using bilinear interpolation and stores a metadata-free PNG. Source filenames and full-resolution training files are discarded. The two-dataset workspace limit applies to both drafts and frozen datasets.

Post `{}` to `/api/datasets/{id}/freeze`. Automatic holdouts follow sorted pixel hashes. The version digest covers ordered hashes, splits and labels. Training takes `{"method":"recon","dataset_id":"ds-…","request_id":"my-run-01"}` on `POST /api/train`. A request ID binds both method and dataset. The job checks the frozen digest and verifies the normalized pixels. No benchmark samples or separate flange references enter that fit.

Use `/api/inspect` with the new model ID and a validation image ID as `sample`, or submit a new multipart `file` and `model` to `/api/upload`. Private models support validation replay and direct inspection. They cannot replace or shadow the simulated flange station. Private photos use a near-blank quality screen (grayscale standard deviation below 2) and the same review margin. The fixed flange aspect and lighting rules apply to the benchmark only.

For a deployment check run `python -m scripts.dataset_smoke https://inspectra-zeta.vercel.app`. The check opens isolated demo sessions, consumes one hosted start, checks private normal-only training and inspection, and resets its own training workspace.

## Model lifecycle

1. Approve up to six extra normal references. The service screens for low brightness, blur and near-duplicate fingerprints. Confirm the category, alignment and absence of defects manually. A preview alone registers nothing.
2. Submit `{"method":"patch","request_id":"experiment-01"}` or choose `recon`. Identical requests reuse the same job. The queue freezes approved reference IDs and digests at submission. Reviewed defects do not automatically enter training.
3. Each workspace has four experiments with one pending or running job at a time. Use `{"id":"…","action":"retry"}` once after failure or `cancel` while the run is pending or active. The runner checks reference digests and verifies the checkpoint before a transaction registers its candidate. Set `INSPECTRA_TRAINING=0` to disable fitting on either host.
4. The validation gate checks flange-v1 lineage, preprocessing, complete validation IDs and both F1 and recall at least 0.80. The evaluate operation recomputes these results at the stored threshold. The shadow operation scores the same active-model inputs with the candidate without changing decisions.
5. To promote, send `{"model":"recon-v1","action":"promote","approved":true}`. Roll back with `{"model":"patch-v1","action":"rollback"}` if that model is the previous version. Both operations recheck the artifact and policy, update active and previous pointers, and clear shadow routing. Existing runs retain their original version and score.

### Training modes and capacity

`GET /api/ready` and the workspace snapshot report `training_mode` as `request`, `worker` or `disabled`. Both runners use the same benchmark recipe, one numerical library thread and the frozen validation set. Per-job logs and candidate metrics are available through `GET /api/state`.

- **Request** runs inside the Vercel invocation that accepted the job. Each attempt checks a 90-second deadline at progress boundaries. The function limit is 120 seconds. If a function stops abruptly, the next state or job request after 130 seconds marks the interrupted attempt failed. Cancellation prevents publication even if the fit finishes concurrently.
- **Worker** runs a supervised subprocess locally with a 180-second wall limit and a sampled 700 MiB resident-memory limit. A supervisor restart marks interrupted runs failed.

The hosted site allows two concurrent attempts, 32 starts in a rolling 24 hours and a rolling 31-day allowance of 9,000 estimated training-thread CPU seconds. A start reserves 90 seconds until the final usage is recorded. Interrupted invocations retain the reservation. Retry counts as a start. A repeated request ID reuses the job. An HTTP 429 capacity rejection consumes no experiment slot. Reset leaves the shared counters intact. These application limits help conserve free resources. They do not measure total provider usage such as inference, storage and traffic.

For an end-to-end check, run `python -m scripts.training_smoke https://inspectra-zeta.vercel.app --method patch --promote` from a development checkout. This consumes one shared start. The script opens its own demo, checks duplicate submission, validation, private inference, isolation, promotion and rollback, then resets that demo. Use `--method recon --pause` to pause before the first candidate read and test a new deployment.

## Stream, monitoring and investigation

The first three captures show a clean part, a scratch and a blurred input. Subsequent parts use independent procedural seeds outside the training and evaluation sets. A batch stops at 120 frames. Restart creates a paused batch and retains earlier records. Each frame uses an actual inference call. A revision guard prevents a stale worker from appending a result after pause.

The stream targets a two-second interval at 1×. Effective speed depends on inference and storage latency. The server publishes timestamped acquisition, preprocessing, inference, localization and result events together when a run commits. SSE briefly spaces the latest stages for legibility. It accepts `Last-Event-ID` or `?after=` and replays persisted events. Function connections close after roughly 43 seconds to permit reconnection. The frontend falls back to state polling.

Monitoring uses recent records for the active model. Throughput is the observed interarrival rate in parts per minute. Errors count recorded workspace failures. A two-sample Kolmogorov–Smirnov screen compares up to 20 recent stream scores with the 80 validation scores. At least 12 observations per group are required. An investigation alert fires for D above 1.36 × √(1/n + 1/m). Repeated batches and overlapping windows are correlated. This rule is a prompt for investigation, with no calibrated production false-alert guarantee.

### Recorded shift study

Run `python -m pytest -q -s tests/test_api_scenarios.py` for two matched, 20-frame simulated batches through patch-v1. The second run applies a 0.34 brightness multiplier. Both runs use the same small deterministic gain variation. The threshold for this screen was 0.34.

| Condition | Mean score | KS distance | Pass | Review | Fail | Signal |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Reference | 0.3548 | 0.1500 | 11 | 1 | 8 | Stable |
| Dim lighting | 0.7172 | 0.9625 | 0 | 20 | 0 | Investigate |

The synthetic line also records illumination and vibration 120 ms before each trigger. The join requires the same capture and a preceding sample within 250 ms. The fixed simulation baselines are 800 ± 35 lux and 2 ± 0.25 mm/s. A deviation beyond three standard deviations retrieves a local procedure. Hypotheses rank by matching frame count over the most recent 50 sensor frames. Evidence links to inspections, and the operator sees missing checks. Both sensor signals change by design. Neither establishes a physical cause. No external LLM, PLC or machine control is connected.

## Verification

Run `python -m pytest -q tests -k "api_ or test_objects"` with the development dependencies. Tests use temporary local workspaces and an ephemeral loopback listener. They cover session revocation, team permissions, cross-session media and feedback, image validation, CSRF, model checksums, reference approval, real candidate fitting, cancellation, timeout and retry, SSE replay, shift detection and request-driven function behavior. Serverless tests exercise the code paths locally. They do not validate a cloud database, live domain or provider limits.
