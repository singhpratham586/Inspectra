"""Inspectra's same-origin API, isolated workspace state and built SPA."""

import asyncio
import json
import logging
import secrets
import threading
import time
from collections import defaultdict
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse

import ml
from services.worker import hosted

from . import auth, datasets, db, inference, media, registry, stream, telemetry
from . import jobs as job_api
from .images import MAX_BYTES

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "dist"
logger = logging.getLogger("uvicorn.error")


bootstrap_lock = threading.Lock()


def initialize(app):
    registry.bundled.cache_clear()
    registry.bundled()
    storage_ready = not auth.SERVERLESS or db.hosted()
    if storage_ready:
        db.initialize()
        auth.clear_expired()
    app.state.storage_ready = storage_ready


def warm_function(app):
    # Some function adapters deliver HTTP requests without an ASGI lifespan.
    with bootstrap_lock:
        if not hasattr(app.state, "storage_ready"):
            initialize(app)


@asynccontextmanager
async def lifespan(app):
    initialize(app)
    stop = threading.Event()
    workers = []
    if not auth.SERVERLESS:
        workers.append(threading.Thread(target=stream.loop, args=(stop,), daemon=True))
    if auth.TRAINING and not auth.SERVERLESS:
        from services.worker import supervisor

        supervisor.recover()
        workers.append(threading.Thread(target=supervisor.loop, args=(stop,), daemon=True))
    for worker in workers:
        worker.start()
    try:
        yield
    finally:
        stop.set()
        for worker in workers:
            await asyncio.to_thread(worker.join, 4)


app = FastAPI(
    title="Inspectra",
    version="1.0",
    lifespan=lifespan,
    description="Synthetic flange inspection. GET /api/state first to issue a demo cookie.",
)
for routes in (
    auth.router,
    datasets.router,
    registry.router,
    media.router,
    inference.router,
    stream.router,
    job_api.router,
):
    app.include_router(routes)


def reject(status, detail):
    return JSONResponse({"detail": detail}, status_code=status)


@app.exception_handler(RequestValidationError)
async def invalid(request: Request, exc: RequestValidationError):
    error = exc.errors()[0]
    return reject(422, " · ".join(map(str, error["loc"])) + " — " + error["msg"])


# Fixed windows limit expensive actions per observed client, in addition to per-workspace budgets.
buckets = defaultdict(int)
window = 0
bucket_lock = threading.Lock()


def limited(request):
    global window
    address = request.client.host if request.client else "unknown"
    path = request.url.path
    limit = {
        "/api/state": 30,
        "/api/signin": 12,
        "/api/train": 8,
        "/api/reset": 10,
        "/api/upload": 25,
        "/api/references": 10,
        "/api/models": 25,
    }.get(path, 120)
    kind = path if limit != 120 else "actions"
    with bucket_lock:
        now = int(time.monotonic() // 60)
        if now != window:
            buckets.clear()
            window = now
        buckets[(address, kind)] += 1
        return buckets[(address, kind)] > limit


def check_request(request):
    if request.method == "POST":
        origin = request.headers.get("origin")
        if request.headers.get("sec-fetch-site") == "cross-site" or (
            origin and urlsplit(origin).netloc.lower() != request.headers.get("host", "").lower()
        ):
            return reject(403, "Use the same-origin workspace.")
        length = request.headers.get("content-length", "")
        if not length.isdigit() or len(length) > 10:
            return reject(411, "Content-Length is required.")
        maximum = (
            MAX_BYTES + 16384
            if request.url.path in ("/api/upload", "/api/preview", "/api/references")
            else 8192
        )
        if request.url.path.startswith("/api/datasets/") and request.url.path.endswith("/images"):
            maximum = datasets.MAX_REQUEST
        if int(length) > maximum:
            return reject(413, "Request exceeds the upload budget.")
    new_demo = request.url.path == "/api/state" and auth.COOKIE not in request.cookies
    if (
        new_demo or request.method == "POST" or request.url.path.startswith("/api/preview/")
    ) and limited(request):
        return reject(429, "Action budget reached. Wait one minute before retrying.")
    return None


@app.middleware("http")
async def guard(request: Request, call_next):
    start = time.monotonic()
    correlation = secrets.token_hex(8)
    path = request.url.path
    try:
        if not hasattr(app.state, "storage_ready"):
            await asyncio.to_thread(warm_function, app)
        response = check_request(request)
        if (
            response is None
            and not app.state.storage_ready
            and path.startswith("/api/")
            and not (
                path.startswith(
                    (
                        "/api/preview/",
                        "/api/public",
                        "/api/samples/",
                        "/api/overlay/",
                        "/api/health",
                        "/api/ready",
                    )
                )
            )
        ):
            response = reject(
                503, "Persistent storage is unavailable. Configure DATABASE_URL for this host."
            )
        if response is None:
            response = await call_next(request)
    except Exception:
        logger.exception("request error %s", correlation)
        response = reject(500, f"Inspection service error. Reference {correlation}.")
    if response.status_code >= 400 and path in ("/api/inspect", "/api/upload"):
        await asyncio.to_thread(log_error, request, response.status_code, correlation)
    response.headers.update(
        {
            "X-Request-ID": correlation,
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "X-Frame-Options": "DENY",
        }
    )
    if path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "private, no-store")
        logger.info(
            json.dumps(
                {
                    "request_id": correlation,
                    "route": path,
                    "status": response.status_code,
                    "duration_ms": round((time.monotonic() - start) * 1000, 1),
                }
            )
        )
    return response


def log_error(request, status, correlation):
    try:
        user = auth.lookup(auth.digest(request.cookies.get(auth.COOKIE, "")))
        if user:
            with db.transaction(True) as conn:
                db.event(conn, user.ws, "error", f"Inference HTTP {status} · {correlation}")
    except Exception:
        logger.exception("Could not record failure for %s", correlation)


@app.get("/api/health")
@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok"}


@app.get("/api/ready")
@app.get("/ready", include_in_schema=False)
def ready():
    if not app.state.storage_ready:
        return reject(503, "Persistent storage unavailable.")
    with db.transaction() as conn:
        conn.execute("SELECT 1 FROM workspaces LIMIT 1")
    models = [m["id"] for m in ml.models()]
    if not {"patch-v1", "recon-v1"}.issubset(models):
        return reject(503, "Required registered checkpoints missing.")
    return {
        "status": "ready",
        "models": models,
        "storage": "postgres" if db.hosted() else "sqlite",
        "training": auth.TRAINING,
        "training_mode": auth.training_mode(),
        "stream": "request" if auth.SERVERLESS else "background",
    }


def jobs(conn, ws):
    return [
        dict(row, logs=json.loads(row["logs"]))
        for row in conn.execute(
            "SELECT id,ts,model,method,status,progress,logs,error,attempts,started,dataset_id "
            "FROM jobs WHERE ws=? ORDER BY ts DESC",
            (ws,),
        )
    ]


@app.get("/api/state")
def state(request: Request, response: Response):
    user = auth.open_session(request, response)
    ws = user.ws
    if auth.SERVERLESS:
        stream.tick(ws)
    with db.transaction() as conn:
        station = conn.execute("SELECT * FROM workspaces WHERE id=?", (ws,)).fetchone()
        if not station:
            return reject(401, "Session expired. Refresh this workspace.")
        runs = db.records(conn, ws)
        models = [registry.describe(m, station) for m in registry.registered(conn, ws)]
        active = next(m for m in models if m["id"] == station["active"])
        errors = conn.execute(
            "SELECT COUNT(*) FROM events WHERE type='error' AND ws=?", (ws,)
        ).fetchone()[0]
        reviews = [
            dict(r)
            for r in conn.execute(
                "SELECT id,ts,inspection,label,reason,reviewer,model FROM reviews WHERE ws=? ORDER BY ts DESC LIMIT 1000",
                (ws,),
            )
        ]
        data = {
            "workspace": auth.workspace(station, user),
            "datasets": datasets.list_for(conn, user),
            "reviews": reviews,
            "models": models,
            "stream": db.current_stream(conn, ws),
            "references": media.references(conn, user),
            "events": db.history(conn, ws),
            "jobs": jobs(conn, ws),
        }
    if auth.SERVERLESS and any(hosted.expired(row) for row in data["jobs"]):
        hosted.recover(ws)
        with db.transaction() as conn:
            data.update(jobs=jobs(conn, ws), events=db.history(conn, ws))
    data.update(
        dataset=ml.DATASET,
        samples=media.samples(),
        inspections=[media.private_record(r, user) for r in runs],
        monitoring=telemetry.monitoring(runs, active, errors),
        investigation=telemetry.investigation(runs),
    )
    return data


@app.get("/{path:path}", include_in_schema=False)
def web(path: str):
    if path == "api" or path.startswith("api/"):
        return reject(404, "Unknown API route.")
    file = (WEB / path).resolve()
    if file.is_relative_to(WEB) and file.is_file():
        return FileResponse(file)
    if (WEB / "index.html").is_file() and (not path or path.startswith("app/")):
        return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})
    return reject(404, "Build apps/web or open /docs to explore the API.")
