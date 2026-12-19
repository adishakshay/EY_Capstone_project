"""Authentication: bcrypt login against the EDUNEX account catalog, JWT issue.

The backend is the security boundary:
  * POST /api/auth/login verifies bcrypt password hashes stored in
    edunex_users.accounts.users — the dedicated application user catalog
    (role, user ID, password hash, display name, links).
  * Every protected endpoint resolves the caller from the signed JWT
  * Constant-style errors keep unknown user / wrong password / inactive
    indistinguishable; brute-force lockout applies after repeated failures.
"""

from __future__ import annotations

import logging
import time
from collections import deque
from dataclasses import dataclass
from threading import Lock
from typing import Any

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings

_bearer = HTTPBearer(auto_error=False)

log = logging.getLogger("edunex.auth")

# --- brute-force protection (per user_id, in-memory) ------------------------
MAX_FAILED_ATTEMPTS = 5
FAILED_WINDOW_SECONDS = 10 * 60
_failed: dict[str, deque[float]] = {}
_lock = Lock()


class InvalidCredentials(Exception):
    """Unknown user, wrong password or inactive account (same message)."""


class AccountLocked(Exception):
    """Too many recent failed attempts."""


@dataclass
class CurrentUser:
    """Identity resolved from the signed token — the only identity source."""

    user_id: str
    role: str
    student_id: str | None = None
    faculty_id: str | None = None
    display_name: str | None = None
    must_change_password: bool = False


def _login_lookup(user_id: str) -> dict[str, Any] | None:
    """Fetch a login row from the account catalog (parameterised)."""
    from app.core import db

    rows = db.execute(
        "SELECT user_id, password_hash, upper(role), student_id, faculty_id, "
        "display_name, must_change_password, is_active "
        "FROM edunex_users.accounts.users WHERE user_id = ?",
        (user_id,),
    )
    if not rows:
        return None
    keys = (
        "user_id", "password_hash", "role", "student_id", "faculty_id",
        "display_name", "must_change_password", "is_active",
    )
    return dict(zip(keys, rows[0]))


def _recent_failures(user_id: str, now: float) -> list[float]:
    with _lock:
        failures = _failed.get(user_id, deque())
        cutoff = now - FAILED_WINDOW_SECONDS
        while failures and failures[0] <= cutoff:
            failures.popleft()
        return list(failures)


def record_failed_attempt(user_id: str) -> None:
    with _lock:
        _failed.setdefault(user_id, deque()).append(time.time())


def clear_failed_attempts(user_id: str) -> None:
    with _lock:
        _failed.pop(user_id, None)


def reset_login_state() -> None:
    with _lock:
        _failed.clear()


def create_token(user: CurrentUser) -> str:
    s = get_settings()
    now = int(time.time())
    payload = {
        "sub": user.user_id,
        "role": user.role,
        "student_id": user.student_id,
        "faculty_id": user.faculty_id,
        "display_name": user.display_name,
        "must_change_password": bool(user.must_change_password),
        "iat": now,
        "exp": now + s.jwt_expire_minutes * 60,
    }
    return jwt.encode(payload, s.jwt_secret, algorithm="HS256")


def verify_token(token: str) -> dict[str, Any]:
    return jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])


def authenticate(user_id: str, password: str) -> dict[str, Any]:
    """Verify a login end-to-end. Raises InvalidCredentials / AccountLocked."""
    if len(_recent_failures(user_id, time.time())) >= MAX_FAILED_ATTEMPTS:
        raise AccountLocked()

    record = _login_lookup(user_id) or {}
    # Boolean columns may arrive as real bools (SQL connector) or as the
    # strings "true"/"false" (Statement Execution API) — normalise both.
    ok = (
        bool(record)
        and str(record.get("is_active")).lower() == "true"
        and _password_matches(password, record)
    )
    if not ok:
        record_failed_attempt(user_id)
        raise InvalidCredentials()

    clear_failed_attempts(user_id)
    return record


def _password_matches(password: str, record: dict[str, Any]) -> bool:
    try:
        return bcrypt.checkpw(
            password.encode("utf-8"), str(record["password_hash"]).encode("ascii")
        )
    except (KeyError, ValueError):
        return False


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> CurrentUser:
    """FastAPI dependency: resolve and validate the caller's JWT.

    The token arrives via any of three carriers, in priority order:
    ``Authorization: Bearer`` (local dev / API clients), the
    ``X-Edunex-Token`` custom header, or the ``edunex_token`` HttpOnly
    cookie set at login. The Databricks Apps reverse proxy strips
    client-supplied Authorization headers before requests reach the app
    (it injects its own X-Forwarded-* identity headers), so browser
    sessions ride on the cookie; the other carriers keep local dev and
    API clients working unchanged.
    """
    token = credentials.credentials if credentials else ""
    carrier = "authorization"
    if not token:
        token = request.headers.get("x-edunex-token", "")
        carrier = "x-edunex-token"
    if not token:
        token = request.cookies.get("edunex_token", "")
        carrier = "cookie"
    # Diagnostic: header/cookie NAMES only — never values (no secrets).
    log.info(
        "auth carrier=%s headers=%s cookies=%s",
        carrier, sorted(request.headers.keys()), sorted(request.cookies.keys()),
    )
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = verify_token(token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Session expired") from None
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token") from None

    user = CurrentUser(
        user_id=str(payload["sub"]),
        role=str(payload.get("role") or "").upper(),
        student_id=payload.get("student_id"),
        faculty_id=payload.get("faculty_id"),
        display_name=payload.get("display_name"),
        must_change_password=bool(payload.get("must_change_password")),
    )
    request.state.user = user  # for structured request logging
    return user


def hash_password(password: str) -> str:
    """bcrypt hash for user provisioning (admin endpoints + seed script)."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("ascii")