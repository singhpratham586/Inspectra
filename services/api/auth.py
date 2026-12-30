"""Expiring opaque session cookies, isolated sandbox ownership and team roles."""

import hashlib
import hmac
import os
import secrets
import shutil
import time
from dataclasses import dataclass
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from . import db

router = APIRouter(prefix="/api")
TTL = 86400
COOKIE = "inspectra_session"
SERVERLESS = os.environ.get("VERCEL") == "1"
TRAINING = (not SERVERLESS or db.hosted()) and os.environ.get("INSPECTRA_TRAINING", "1") == "1"
ROLES = ("owner", "engineer", "reviewer", "viewer")


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Login(Body):
    token: str = Field(min_length=1, max_length=256)


class Settings(Body):
    station: str | None = Field(default=None, min_length=1, max_length=40)
    role: Literal["owner", "engineer", "reviewer", "viewer"] | None = None


@dataclass(frozen=True)
class Session:
    key: str
    ws: str
    role: str
    expires: float
    demo: bool

    def require(self, *roles):
        if self.role not in roles:
            raise HTTPException(403, "Your current role cannot perform this action.")
        return self

    def media(self, path: str, until: int | None = None):
        # Stable URLs for ten minutes, good for ten to twenty minutes.
        expires = until or 600 * (int(time.time() / 600) + 2)
        value = f"{self.ws}|{path}|{expires}".encode()
        signature = hmac.digest(self.key.encode(), value, "sha256").hex()
        return f"{path}?until={expires}&sig={signature}"


def digest(token: str):
    return hashlib.sha256(token.encode()).hexdigest()


def credentials():
    return {
        role: token
        for role in ROLES
        if len(token := os.getenv(f"INSPECTRA_{role.upper()}_TOKEN", "")) >= 24
    }


def lookup(key: str) -> Session | None:
    with db.transaction() as conn:
        row = conn.execute(
            "SELECT s.*,w.owner FROM sessions s JOIN workspaces w ON w.id=s.ws "
            "WHERE digest=? AND s.expires>? AND w.expires>?",
            (key, time.time(), time.time()),
        ).fetchone()
    if row:
        return Session(key, row["ws"], row["role"], row["expires"], row["owner"] is None)
    return None


def session(request: Request, *roles: str) -> Session:
    user = lookup(digest(request.cookies.get(COOKIE, "")))
    if not user:
        raise HTTPException(401, "Session expired. Refresh to start a new demo.")
    return user.require(*roles) if roles else user


def issue(response: Response, role: str | None = None) -> Session:
    token = secrets.token_urlsafe(32)
    key = digest(token)
    expiry = time.time() + TTL
    ws = db.uid("ws")
    with db.transaction(True) as conn:
        team = conn.execute("SELECT id FROM workspaces WHERE owner='team'").fetchone()
        if role and team:
            ws = team["id"]
        else:
            conn.execute(
                "INSERT INTO workspaces(id,owner,expires) VALUES (?,?,?)",
                (ws, "team" if role else None, 253402300799 if role else expiry),
            )
            conn.execute("INSERT INTO streams(id,ws,status) VALUES (?,?,'paused')", (db.uid("line"), ws))
            for model in ("recon-v1", "patch-v1"):
                db.event(conn, ws, "registered", "Reference build · flange-v1", model)
            db.event(conn, ws, "active", "Initial station assignment", "patch-v1")
        conn.execute("INSERT INTO sessions VALUES (?,?,?,?)", (key, ws, role or "owner", expiry))
    response.set_cookie(
        COOKIE,
        token,
        httponly=True,
        samesite="lax",
        max_age=TTL,
        secure=os.environ.get("INSPECTRA_SECURE", "1" if SERVERLESS else "0") == "1",
    )
    return Session(key, ws, role or "owner", expiry, role is None)


def open_session(request: Request, response: Response):
    return lookup(digest(request.cookies.get(COOKIE, ""))) or issue(response)


def clear_expired():
    with db.transaction(True) as conn:
        conn.execute("DELETE FROM sessions WHERE expires<=?", (time.time(),))
        stale = conn.execute(
            "SELECT id FROM workspaces WHERE owner IS NULL AND expires<=?", (time.time(),)
        ).fetchall()
        for row in stale:
            conn.execute("DELETE FROM workspaces WHERE id=?", (row["id"],))
    for row in stale:
        remove_media(row["id"])


def remove_media(ws: str):
    from . import objects

    objects.delete_workspace(ws)
    if ws.startswith("ws-") and (db.HOME / ws).resolve().parent == db.HOME:
        shutil.rmtree(db.HOME / ws, ignore_errors=True)


def revoke(request: Request):
    with db.transaction(True) as conn:
        conn.execute("DELETE FROM sessions WHERE digest=?", (digest(request.cookies.get(COOKIE, "")),))


@router.post("/signin")
def signin(login: Login, request: Request, response: Response):
    for role, token in credentials().items():
        if hmac.compare_digest(login.token.encode(), token.encode()):
            revoke(request)
            user = issue(response, role)
            with db.transaction(True) as conn:
                db.event(conn, user.ws, "signin", f"Authenticated as {role}")
            return {"id": user.ws}
    raise HTTPException(401, "Invalid or unconfigured team access token.")


@router.post("/signout")
def signout(request: Request, response: Response):
    revoke(request)
    return {"id": issue(response).ws}


@router.post("/reset")
def reset(request: Request, response: Response):
    user = session(request)
    if not user.demo:
        raise HTTPException(403, "Only an isolated demo can be reset.")
    with db.transaction(True) as conn:
        conn.execute("DELETE FROM workspaces WHERE id=? AND owner IS NULL", (user.ws,))
    remove_media(user.ws)
    return {"id": issue(response).ws}


@router.post("/settings")
def settings(change: Settings, request: Request):
    user = session(request)
    with db.transaction(True) as conn:
        if change.station:
            user.require("owner")
            conn.execute("UPDATE workspaces SET station=? WHERE id=?", (change.station, user.ws))
            db.event(conn, user.ws, "station", f"Renamed station to {change.station}")
        if change.role:
            if not user.demo:
                raise HTTPException(403, "Team roles require the appropriate access token.")
            conn.execute("UPDATE sessions SET role=? WHERE digest=?", (change.role, user.key))
            db.event(conn, user.ws, "role", f"Demo owner previewing {change.role} permissions")
    return {"ok": True}


def training_mode():
    if not TRAINING:
        return "disabled"
    return "request" if SERVERLESS else "worker"


def workspace(row, user: Session):
    return {
        "id": user.ws,
        "role": user.role,
        "expires": db.utc(user.expires),
        "station": row["station"],
        "active": row["active"],
        "previous": row["previous"],
        "shadow": row["shadow"],
        "demo": user.demo,
        "can_switch": user.demo,
        "training": TRAINING,
        "training_mode": training_mode(),
        "provider": "local",
        "retention": 24 if user.demo else None,
        "auth_enabled": bool(credentials()),
    }
