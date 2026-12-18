"""Authentication endpoints."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from app.core import audit
from app.core.config import get_settings
from app.core.rbac import PERMISSIONS
from app.core.security import (
    AccountLocked,
    CurrentUser,
    InvalidCredentials,
    authenticate,
    create_token,
    get_current_user,
)

router = APIRouter(tags=["auth"])

log = logging.getLogger("edunex.auth")


class LoginRequest(BaseModel):
    user_id: str
    password: str
    role: str | None = None  # optional selected role (STUDENT/FACULTY/ADMIN)


class LoginResponse(BaseModel):
    token: str
    user: dict


class MeResponse(BaseModel):
    user_id: str
    role: str
    student_id: str | None
    faculty_id: str | None
    permissions: list[str]


@router.post("/auth/login", response_model=LoginResponse)
def login(body: LoginRequest, request: Request, response: Response) -> dict:
    # Diagnostic: what does the Databricks Apps proxy actually forward?
    # Header/cookie NAMES only — never values.
    log.info(
        "login request headers=%s cookies=%s",
        sorted(request.headers.keys()), sorted(request.cookies.keys()),
    )
    try:
        record = authenticate(body.user_id, body.password)
    except AccountLocked:
        audit.audit(body.user_id, "?", "login", allowed=False, detail="locked out")
        raise HTTPException(
            status_code=429, detail="Too many failed attempts. Try again later."
        ) from None
    except InvalidCredentials:
        audit.audit(body.user_id, "?", "login", allowed=False, detail="invalid credentials")
        raise HTTPException(status_code=401, detail="Invalid credentials") from None

    user = CurrentUser(
        user_id=record["user_id"],
        role=str(record["role"]).upper(),
        student_id=record.get("student_id"),
        faculty_id=record.get("faculty_id"),
    )

    # When the login page selected a role, make sure the account matches it.
    # ("ADMIN" also accepts SUPER_ADMIN accounts — a super admin is an admin.)
    if body.role:
        selected = body.role.upper()
        selected = ("ADMIN", "SUPER_ADMIN") if selected == "ADMIN" else (selected,)
        if user.role not in selected:
            audit.audit(user.user_id, user.role, "login", allowed=False,
                        detail=f"role mismatch: selected {body.role.upper()}")
            raise HTTPException(
                status_code=403,
                detail=f"This account does not have the {body.role.upper()} role. Select the correct role and try again.",
            )

    audit.audit(user.user_id, user.role, "login", allowed=True)
    token = create_token(user)
    # HttpOnly session-cookie carrier. The Databricks Apps proxy strips
    # client Authorization headers, so the browser's session rides on
    # this cookie (Path=/api, dies with the browser). The body token stays
    # for local dev / API clients via the other carriers.
    response.set_cookie(
        "edunex_token", token, httponly=True, secure=True,
        samesite="lax", path="/api",
    )
    return {
        "token": token,
        "user": {
            "user_id": user.user_id,
            "role": user.role,
            "student_id": user.student_id,
            "faculty_id": user.faculty_id,
            "permissions": sorted(PERMISSIONS.get(user.role, set())),
        },
    }


@router.get("/auth/me", response_model=MeResponse)
def me(user: CurrentUser = Depends(get_current_user)) -> dict:
    return {
        "user_id": user.user_id,
        "role": user.role,
        "student_id": user.student_id,
        "faculty_id": user.faculty_id,
        "permissions": sorted(PERMISSIONS.get(user.role, set())),
    }