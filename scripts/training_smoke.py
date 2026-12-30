"""Train and inspect a private candidate using only new, isolated demo sessions."""

import argparse
import secrets
import time
from urllib.parse import urlsplit

import httpx


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def checked(response, expected=200):
    route = response.request.url.path
    require(
        response.status_code == expected,
        f"{route} returned HTTP {response.status_code}, expected {expected}",
    )
    return response.json()


def state(client, workspace=None):
    data = checked(client.get("/api/state"))
    owner = data["workspace"]
    require(
        owner["demo"] and owner["role"] == "owner", "Refusing to use a non-demo or restricted session"
    )
    if workspace is None:
        require(
            not data["jobs"] and not data["inspections"] and not data["references"],
            "Expected a fresh demo",
        )
    else:
        require(owner["id"] == workspace, "Demo session changed or expired")
    return data


def wait_for_candidate(client, workspace, job_id, method, started, timeout):
    last = None
    while time.monotonic() - started < timeout:
        data = state(client, workspace)
        jobs = data["jobs"]
        require(len(jobs) == 1 and jobs[0]["id"] == job_id, "Missing job or duplicate submission")
        job = jobs[0]
        require(job["method"] == method, "Unexpected training recipe")
        status = job["status"]
        if status in ("failed", "cancelled"):
            error = job.get("error", "").lower()
            reason = next(
                (
                    word
                    for word in ("timeout", "timed out", "memory", "interrupted", "quota")
                    if word in error
                ),
                "check worker logs",
            )
            raise RuntimeError(f"Experiment {status} at {job['progress']}% ({reason})")
        require(status in ("queued", "running", "completed"), "Unrecognised job status")
        if (status, job["progress"]) != last:
            last = status, job["progress"]
            print(
                f"{method} {status} · {job['progress']}% · {time.monotonic() - started:.1f} s",
                flush=True,
            )
        if status == "completed":
            matches = [m for m in data["models"] if m["id"] == job["model"]]
            require(
                len(matches) == 1 and job["progress"] == 100, "Completed job has no unique candidate"
            )
            return matches[0]
        time.sleep(2)
    raise RuntimeError(f"Training did not complete within {timeout} seconds")


def validate(candidate, method, initial):
    reference = next(m for m in initial["models"] if m["id"] == f"{method}-v1")
    v = candidate["validation"]
    require(
        candidate["method"] == method and candidate["stage"] == "candidate", "Wrong candidate identity"
    )
    require(
        candidate["train_count"] == initial["dataset"]["counts"]["train"]
        and not candidate["references"],
        "Unexpected training lineage",
    )
    require(candidate["test"] is None, "Candidate unexpectedly includes locked test results")
    require(
        v["split"] == "validation"
        and v["split_hash"] == reference["validation"]["split_hash"]
        and len(v["rows"]) == v["n"] == initial["dataset"]["counts"]["validation"]
        and all(row["split"] == "validation" for row in v["rows"]),
        "Validation split mismatch",
    )
    require(
        v["threshold"] == candidate["threshold"] and 0 < candidate["threshold"] < 1,
        "Inconsistent validation cutoff",
    )
    require(
        v["tn"] + v["tp"] + v["fn"] + v["fp"] == v["n"] and v["f1"] >= 0.8 and v["recall"] >= 0.8,
        "Candidate did not pass the validation policy",
    )
    print(
        f"Validation n={v['n']} · F1 {v['f1']:.4f} · recall {v['recall']:.4f} · no test data", flush=True
    )


def exercise(client, other, initial, other_workspace, method, pause, promote, timeout):
    workspace = initial["workspace"]["id"]
    active = initial["workspace"]["active"]
    body = {"method": method, "request_id": secrets.token_hex(12)}
    started = time.monotonic()
    first = checked(client.post("/api/train", json=body), 202)
    repeat = checked(client.post("/api/train", json=body), 202)
    require(first["id"] == repeat["id"], "Reusing a request id scheduled a second job")
    candidate = wait_for_candidate(client, workspace, first["id"], method, started, timeout)
    validate(candidate, method, initial)
    key = candidate["id"]
    if pause is not None:
        print("Candidate registered. Pausing before the first checkpoint read.", flush=True)
        if pause == 0:
            input("Press Enter when the deployment is ready. ")
        else:
            time.sleep(pause)
    fresh = state(client, workspace)
    require(fresh["workspace"]["active"] == active, "Training changed the active model")
    require(
        any(m["id"] == key and m["sha256"] == candidate["sha256"] for m in fresh["models"]),
        "Candidate did not persist",
    )
    request = {"sample": "scratch", "model": key}
    result = checked(client.post("/api/inspect", json=request))
    require(
        result["model"] == key
        and result["digest"] == candidate["sha256"]
        and result["threshold"] == candidate["threshold"]
        and result["decision"] == "fail"
        and result["regions"],
        "Inspection failed to use the fitted checkpoint",
    )
    media = result["heatmap"]
    require(media.startswith("/api/media/"), "Unexpected heatmap location")
    heatmap = client.get(media)
    require(
        heatmap.status_code == 200 and heatmap.content.startswith(b"\x89PNG\r\n\x1a\n"),
        "Missing candidate heatmap",
    )
    saved = state(client, workspace)["inspections"]
    require(
        any(
            r["id"] == result["id"] and r["model"] == key and r["score"] == result["score"]
            for r in saved
        ),
        "Candidate inspection not recorded",
    )
    isolated = state(other, other_workspace)
    require(
        not isolated["jobs"] and all(m["id"] != key for m in isolated["models"]),
        "Candidate visible across workspaces",
    )
    require(
        other.post("/api/inspect", json=request).status_code in (403, 404)
        and other.get(media).status_code in (403, 404),
        "Cross-workspace access allowed",
    )
    print(
        f"Private checkpoint served · scratch score {result['score']:.4f} · isolation verified",
        flush=True,
    )
    if promote:
        require(candidate["eligible"], "Candidate ineligible for promotion")
        checked(client.post("/api/models", json={"action": "promote", "model": key, "approved": True}))
        promoted = checked(client.post("/api/inspect", json={"sample": "normal"}))
        require(
            promoted["model"] == key and promoted["decision"] == "pass", "Promotion did not take effect"
        )
        checked(client.post("/api/models", json={"action": "rollback", "model": active}))
        require(
            state(client, workspace)["workspace"]["active"] == active, "Rollback did not restore model"
        )
        print("Promotion and rollback verified", flush=True)


def run(base, method="patch", pause=None, promote=False, timeout=240):
    url = urlsplit(base)
    require(
        url.scheme in ("http", "https")
        and url.hostname
        and not url.username
        and not url.password
        and not url.query
        and not url.fragment
        and url.path in ("", "/"),
        "Use a bare deployment origin",
    )
    origin = base.rstrip("/")
    options = {"base_url": origin, "headers": {"Origin": origin}, "timeout": min(timeout, 140)}
    with httpx.Client(**options) as client, httpx.Client(**options) as other:
        ready = checked(client.get("/api/ready"))
        require(
            ready["status"] == "ready" and ready["training"], "Training unavailable on this deployment"
        )
        initial = state(client)
        workspace = initial["workspace"]["id"]
        other_workspace = state(other)["workspace"]["id"]
        require(workspace != other_workspace, "The two demos share a workspace")
        try:
            exercise(client, other, initial, other_workspace, method, pause, promote, timeout)
        finally:
            # Never reset if the session expired, changed identity or stopped being a demo.
            state(client, workspace)
            reset = checked(client.post("/api/reset", json={}))
            require(reset["id"] != workspace, "Reset did not replace the demo")
            require(state(client)["workspace"]["id"] == reset["id"], "Unexpected post-reset workspace")
            state(other, other_workspace)
    print("PASS · training, inference and scoped demo reset")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", nargs="?", default="http://127.0.0.1:8000")
    parser.add_argument("--method", choices=("patch", "recon"), default="patch")
    parser.add_argument(
        "--pause",
        type=int,
        nargs="?",
        const=0,
        metavar="SECONDS",
        help="Pause before inspecting. Omit seconds to wait for Enter.",
    )
    parser.add_argument(
        "--promote", action="store_true", help="Also promote and roll back the candidate."
    )
    parser.add_argument("--timeout", type=int, default=240, help="Training time limit in seconds.")
    args = parser.parse_args()
    if args.timeout < 1 or (args.pause is not None and args.pause < 0):
        parser.error("Use a positive timeout and a nonnegative pause.")
    try:
        run(**vars(args))
    except RuntimeError as exc:
        raise SystemExit(f"FAIL · {exc}") from None
    except (ValueError, KeyError, StopIteration, httpx.HTTPError, EOFError) as exc:
        raise SystemExit(f"FAIL · {type(exc).__name__} while checking training") from None
