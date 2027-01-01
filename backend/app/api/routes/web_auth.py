"""Local demo authentication; session tokens stay in server memory."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse, Response

COOKIE = "__Host-vitalink_session"
SESSION_SECONDS = 8 * 60 * 60
MAX_SESSIONS = 128
ORIGINS = {"https://localhost:8443", "https://127.0.0.1:8443"}


def create_auth_router(key_file: str) -> APIRouter:
    key = Path(key_file).read_text(encoding="utf-8").strip()
    if len(key) != 64 or any(c not in "0123456789abcdef" for c in key):
        raise RuntimeError("Invalid local demo credential file")

    router = APIRouter(include_in_schema=False)
    sessions: dict[str, float] = {}

    def is_key(value: object) -> bool:
        return isinstance(value, str) and len(value) == len(key) and hmac.compare_digest(
            value.encode("utf-8"), key.encode("ascii")
        )

    def token_digest(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def revoke(request: Request) -> None:
        token = request.cookies.get(COOKIE)
        if token:
            sessions.pop(token_digest(token), None)

    def valid_session(request: Request) -> bool:
        token = request.cookies.get(COOKIE)
        if not token:
            return False
        digest = token_digest(token)
        expires = sessions.get(digest, 0)
        if expires <= time.monotonic():
            sessions.pop(digest, None)
            return False
        return True

    @router.get("/web-auth/check")
    async def check(request: Request) -> Response:
        allowed = is_key(request.headers.get("X-API-Key")) or valid_session(request)
        return Response(status_code=204 if allowed else 401)

    @router.post("/web-auth/login")
    async def login(request: Request) -> Response:
        if request.headers.get("Origin") not in ORIGINS:
            return Response(status_code=403)
        try:
            payload = await request.json()
        except (ValueError, UnicodeError):
            return Response(status_code=400)
        if not isinstance(payload, dict) or payload.get("username") != "demo" or not is_key(payload.get("password")):
            return Response(status_code=401)
        revoke(request)
        now = time.monotonic()
        for digest, expires in list(sessions.items()):
            if expires <= now:
                sessions.pop(digest, None)
        if len(sessions) >= MAX_SESSIONS:
            sessions.pop(min(sessions, key=sessions.__getitem__), None)
        token = secrets.token_urlsafe(32)
        sessions[token_digest(token)] = now + SESSION_SECONDS
        response = Response(status_code=204)
        response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, path="/",
                            secure=True, httponly=True, samesite="strict")
        return response

    @router.post("/web-auth/logout")
    async def logout(request: Request) -> Response:
        # A same-origin HTML form submission may send Origin: null under
        # Referrer-Policy: no-referrer. Only accept that case when the browser
        # explicitly identifies it as same-origin (never cross-site).
        origin = request.headers.get("Origin")
        same_origin_form = (
            origin in (None, "null")
            and request.headers.get("Sec-Fetch-Site") == "same-origin"
        )
        if origin not in ORIGINS and not same_origin_form:
            return Response(status_code=403)
        revoke(request)
        response = RedirectResponse("/login", status_code=303)
        response.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="strict")
        return response

    return router
