"""Administration endpoints: user management, audit trail, system info.

User management writes to smart_education.education.users (existing table,
bcrypt password hashes). Only SUPER_ADMIN may create/modify SUPER_ADMIN
accounts; admins cannot disable themselves.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from app.core import audit
from app.core.rbac import require_permission
from app.core.security import CurrentUser
from app.repositories import users

router = APIRouter(prefix="/admin", tags=["admin"])

VALID_ROLES = ("SUPER_ADMIN", "ADMIN", "FACULTY", "STUDENT")


class UserCreateRequest(BaseModel):
    user_id: str = Field(min_length=3, max_length=100, pattern=r"^[A-Za-z0-9_.@-]+$")
    password: str = Field(min_length=8, max_length=128)
    role: str
    student_id: str | None = None
    faculty_id: str | None = None

    @field_validator("role")
    @classmethod
    def _valid_role(cls, v: str) -> str:
        v = v.upper()
        if v not in VALID_ROLES:
            raise ValueError(f"role must be one of {', '.join(VALID_ROLES)}")
        return v

    @field_validator("student_id", "faculty_id")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        return v.strip().upper() if v and v.strip() else None


class UserUpdateRequest(BaseModel):
    role: str | None = None
    is_active: bool | None = None
    student_id: str | None = None
    faculty_id: str | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)

    @field_validator("role")
    @classmethod
    def _valid_role(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.upper()
        if v not in VALID_ROLES:
            raise ValueError(f"role must be one of {', '.join(VALID_ROLES)}")
        return v


def _guard_super_admin(actor: CurrentUser, target_role: str) -> None:
    if target_role == "SUPER_ADMIN" and actor.role != "SUPER_ADMIN":
        raise HTTPException(status_code=403, detail="Only a Super Admin may manage Super Admin accounts.")


def _guard_faculty_scope(actor: CurrentUser, target_role: str) -> None:
    """FACULTY users may only manage STUDENT accounts."""
    if actor.role == "FACULTY" and target_role != "STUDENT":
        raise HTTPException(
            status_code=403,
            detail="Faculty may only create or manage STUDENT accounts.",
        )


@router.get("/users")
def list_users(
    search: str = "",
    role: str = "",
    user: CurrentUser = Depends(require_permission("users:manage")),
):
    return {"users": users.list_users(search=search, role=role)}


@router.get("/users/{user_id}")
def get_user(user_id: str, user: CurrentUser = Depends(require_permission("users:manage"))):
    record = users.get_user(user_id)
    if record is None:
        raise HTTPException(status_code=404, detail="User not found")
    return record


@router.post("/users")
def create_user(
    body: UserCreateRequest,
    user: CurrentUser = Depends(require_permission("users:manage")),
):
    _guard_super_admin(user, body.role)
    _guard_faculty_scope(user, body.role)
    if body.role == "STUDENT" and not body.student_id:
        raise HTTPException(status_code=400, detail="STUDENT users need a linked student_id.")
    if body.role == "FACULTY" and not body.faculty_id:
        raise HTTPException(status_code=400, detail="FACULTY users need a linked faculty_id.")
    try:
        users.create_user(
            body.user_id, body.password, body.role,
            student_id=body.student_id, faculty_id=body.faculty_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    audit.audit(
        user.user_id, user.role, "users:create",
        resource=body.user_id, detail=f"role={body.role}",
    )
    return {"created": body.user_id, "role": body.role}


@router.patch("/users/{user_id}")
def update_user(
    user_id: str,
    body: UserUpdateRequest,
    user: CurrentUser = Depends(require_permission("users:manage")),
):
    if user_id == user.user_id and body.is_active is False:
        raise HTTPException(status_code=400, detail="You cannot deactivate your own account.")
    target = users.get_user(user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    _guard_super_admin(user, target["role"])
    _guard_faculty_scope(user, target["role"])
    if body.role:
        _guard_super_admin(user, body.role)
        _guard_faculty_scope(user, body.role)
    if not users.update_user(
        user_id, role=body.role, is_active=body.is_active,
        student_id=body.student_id, faculty_id=body.faculty_id,
        password=body.password,
    ):
        raise HTTPException(status_code=404, detail="User not found")
    audit.audit(
        user.user_id, user.role, "users:update",
        resource=user_id,
        detail=f"fields={', '.join(k for k, v in body.model_dump(exclude={'password'}).items() if v is not None)}"
        + (" +password" if body.password else ""),
    )
    return {"updated": user_id}


@router.get("/audit")
def audit_trail(
    action: str = "",
    limit: int = 100,
    user: CurrentUser = Depends(require_permission("audit:read")),
):
    limit = max(1, min(limit, 500))
    from app.core.audit import recent_audit

    return {"entries": recent_audit(action=action, limit=limit)}


@router.get("/system")
def system_info(user: CurrentUser = Depends(require_permission("settings:manage"))):
    """Configuration snapshot for the admin Settings page (no secrets)."""
    from app.core import security
    from app.core.config import get_settings

    s = get_settings()
    return {
        "auth": {
            "jwt_expiry_minutes": s.jwt_expire_minutes,
            "max_failed_attempts": security.MAX_FAILED_ATTEMPTS,
            "lockout_minutes": round(security.FAILED_WINDOW_SECONDS / 60),
        },
        "ingestion": {"landing_dir": s.ingestion_dir},
        "databricks": {"warehouse_http_path": s.warehouse_http_path,
                      "pipeline_job_id": s.pipeline_job_id,
                      "genie_space_id": s.genie_space_id,
                      "rag_index": s.rag_index_name},
        "ai": {"gemini_model": s.gemini_model,
               "gemini_configured": bool(s.gemini_api_key)},
    }