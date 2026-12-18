"""Auth/JWT tests (no Databricks required — the users lookup is monkeypatched).

Run:  cd backend && pytest tests/test_security.py -q
"""

import time

import bcrypt
import jwt as pyjwt
import pytest

import app.core.security as security
from app.core.security import (
    AccountLocked, CurrentUser, InvalidCredentials, create_token, verify_token,
)


def _hash(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt(rounds=4)).decode()


@pytest.fixture(autouse=True)
def _clean_state(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-secret-only")
    security.get_settings.cache_clear()
    security.reset_login_state()
    yield
    security.reset_login_state()


def _login_row(password="Passw0rd!", active=True):
    return {
        "user_id": "alice",
        "password_hash": _hash(password),
        "role": "ADMIN",
        "student_id": None,
        "faculty_id": None,
        "is_active": active,
    }


def test_token_round_trip():
    token = create_token(CurrentUser(user_id="alice", role="ADMIN"))
    payload = verify_token(token)
    assert payload["sub"] == "alice"
    assert payload["role"] == "ADMIN"


def test_token_expired_rejected():
    token = create_token(CurrentUser(user_id="alice", role="ADMIN"))
    payload = pyjwt.decode(token, "test-secret-only", algorithms=["HS256"])
    expired = pyjwt.encode(
        {**payload, "exp": int(time.time()) - 10}, "test-secret-only", algorithm="HS256"
    )
    with pytest.raises(pyjwt.InvalidTokenError):
        verify_token(expired)


def test_token_wrong_secret_rejected():
    token = create_token(CurrentUser(user_id="alice", role="ADMIN"))
    with pytest.raises(pyjwt.InvalidTokenError):
        pyjwt.decode(token, "not-the-secret", algorithms=["HS256"])


def test_authenticate_success(monkeypatch):
    monkeypatch.setattr(security, "_login_lookup", lambda uid: _login_row())
    record = security.authenticate("alice", "Passw0rd!")
    assert record["role"] == "ADMIN"


def test_authenticate_wrong_password(monkeypatch):
    monkeypatch.setattr(security, "_login_lookup", lambda uid: _login_row())
    with pytest.raises(InvalidCredentials):
        security.authenticate("alice", "wrong")


def test_authenticate_unknown_user(monkeypatch):
    monkeypatch.setattr(security, "_login_lookup", lambda uid: None)
    with pytest.raises(InvalidCredentials):
        security.authenticate("nobody", "Passw0rd!")


def test_authenticate_inactive(monkeypatch):
    monkeypatch.setattr(security, "_login_lookup", lambda uid: _login_row(active=False))
    with pytest.raises(InvalidCredentials):
        security.authenticate("alice", "Passw0rd!")


def test_lockout_after_max_failures(monkeypatch):
    monkeypatch.setattr(security, "_login_lookup", lambda uid: _login_row())
    for _ in range(security.MAX_FAILED_ATTEMPTS):
        with pytest.raises(InvalidCredentials):
            security.authenticate("alice", "wrong")
    with pytest.raises(AccountLocked):
        security.authenticate("alice", "Passw0rd!")


def test_hash_password_verifiable():
    h = security.hash_password("Passw0rd!")
    assert h != "Passw0rd!"
    assert bcrypt.checkpw(b"Passw0rd!", h.encode("ascii"))
