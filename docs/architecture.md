# Architecture and deployment

[Public overview](https://inspectra-zeta.vercel.app) · [Health](https://inspectra-zeta.vercel.app/api/health) · [Readiness](https://inspectra-zeta.vercel.app/api/ready) · [OpenAPI](https://inspectra-zeta.vercel.app/openapi.json)

## Request path

```mermaid
sequenceDiagram
  participant B as Browser
  participant A as FastAPI
  participant D as Workspace store
  participant M as Registered CPU models
  B->>A: GET /api/state
  A->>D: Resolve opaque session and isolated workspace
  D-->>A: Active version, history and stream cursor
  A-->>B: State and expiring media URLs
  B->>A: Request sample, upload or stream step
  A->>D: Read active and optional shadow pointers
  A->>M: Verify artifact and preprocess oriented frame
  M-->>A: Score, map, region and timing
  A->>D: Commit evidence and ordered stage events
  A-->>B: Result and SSE notification
  B->>A: Reviewer label and reason
  A->>D: Append decision without replacing prediction
  B->>A: POST /api/train with recipe and request ID
  A->>D: Freeze references and reserve capacity atomically
  A-->>B: 202 with job ID
  A->>A: Fit normal images and validate on 80 images
  A->>D: Commit verified weights, manifest and completion together
  B->>A: Inspect with private candidate
  A->>D: Verify workspace membership and recover weights
  A-->>B: Prediction with candidate version and digest
```

The React and TypeScript client uses Vite, native browser controls, CSS motion and a lazy Three.js module. A static build and one same-origin Python service avoid a second application server, cross-site cookies and API keys in the client. The diagram on the public page is interactive. The inference code depends on NumPy and Pillow. The reference methods are small enough to run on CPU. A Python process handles local fitting separately.

### Durable boundaries

| Capability | Vercel release | Local installation |
| --- | --- | --- |
| Web | Edge-served build of apps/web | Same compiled bundle through FastAPI |
| API | Python 3.13, 120-second function configuration | Single Uvicorn process |
| State | Neon Postgres, scoped queries and advisory write lock | SQLite WAL and transactional writes |
| Private media | Binary large objects, access-controlled metadata, cascade cleanup | Files under the workspace directory |
| Registry | Two immutable release checkpoints, private candidates in Neon, per-workspace pointers | Release pair plus private candidate directories |
| Jobs | Request-bound CPU fitting with shared admission limits and durable progress | Durable job table and one supervised fitting subprocess |
| Line | On-demand ticks from SSE and state requests | Independent scheduler thread |

The local queue is deliberately single-host. Each fit freezes its reference list and records progress. A restart surfaces interrupted jobs for explicit retry. Concurrent requests keep using the last approved model. The database is the authority for history, jobs and version pointers. Adding independent worker hosts would require distributed ownership, coordination and shared candidate storage.

The hosted API accepts a job and awaits a FastAPI background task within that same function invocation. Training runs outside database transactions. Short transactions record progress and check cancellation. A final conditional write ensures that only the current attempt can publish a candidate. A hard interruption leaves a recoverable job for the next workspace request. There is no automatic retry.

For a [private dataset](api.md#private-datasets), the browser sends bounded batches. The server stores normalized grayscale images as private objects and freezes a version digest before accepting a fit. The hosted worker fetches those objects together, verifies each frame and separates training normals from validation data. The registry binds the new checkpoint to that exact digest. The simulator keeps its independent flange policy.

Temporary files are disposable. Every private model read checks the workspace and registered object. The service caches up to four verified byte arrays and materializes at most eight temporary read directories simultaneously. The checkpoint must match its registered digest and expected array shapes before inference. Reset revokes the workspace and cascades to private model objects.

### Release and rollback

1. The public repository is [singhpratham586/Inspectra](https://github.com/singhpratham586/Inspectra), with production tracking main. The [Vercel configuration](../vercel.json) builds the UI and routes API paths and Swagger to [the ASGI function](../api/index.py). Server dependencies are pinned at the repository root. The static homepage has no local API fallback.
2. Use a dedicated Postgres database and supply DATABASE_URL as a sensitive Vercel production variable. The deployed demo uses Neon. Keep private sessions and credentials out of Git. The production database is not shared with previews or CI. The [function entrypoint](../api/index.py) uses temporary space only for disposable operations. Without persistent storage, the public specimen preview can run but workspace state fails closed.
3. Versioned [migrations](../services/api/migrations) run under a transaction on initialization. The [Postgres adapter](../services/api/postgres.py) converts the small shared schema and installs the media cleanup trigger. For incompatible migrations, snapshot first and use an additive rollout so the prior build can still read the schema.
4. Verify [readiness](https://inspectra-zeta.vercel.app/api/ready), then run `python -m scripts.smoke https://inspectra-zeta.vercel.app`. The script uses new demo cookies only. To run browser checks against the release, set BASE_URL to the same origin before running the web tests.
5. For an application incident, use Vercel's deployment history to promote a previously verified deployment whose database contract remains compatible. Re-run readiness and smoke checks. Restoring a release does not undo data writes. For an inspection-model change, use the registry's rollback operation. See [API roles and recovery](api.md).

### Deployment constraints

This portfolio uses Vercel Hobby and Neon Free. The live demo and local checkout share the same fitting recipes. Serverless execution can incur cold-start latency, and an inactive browser may stop advancing a line. The application limits inference concurrency per instance and emits reconnectable SSE. There is no continuous background service on Vercel. Use small non-sensitive uploads. The public demo uses deterministic investigation templates. A GPU, paid LLM, external object bucket, Redis and MLflow are unnecessary for this one-station scope.

Provider references include [Vercel Python functions](https://vercel.com/docs/functions/runtimes/python), [function limits](https://vercel.com/docs/functions/limitations), [Hobby](https://vercel.com/docs/plans/hobby) and [Neon plans](https://neon.com/docs/introduction/plans).
