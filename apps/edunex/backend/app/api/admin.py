"""Administration endpoints: user management, audit trail, system info.

User management is ADMIN/SUPER_ADMIN only and writes to the dedicated
edunex_users.accounts.users catalog (bcrypt hashes). When a password is
not supplied at creation time a deterministic default is derived —
Student<student_id>@1234 for students, Faculty<faculty_id>@1234 for
faculty — and the account is flagged must_change_password. Only
SUPER_ADMIN may manage SUPER_ADMIN accounts; admins cannot disable
or delete themselves.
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
    # Optional: when omitted (or left blank) a deterministic default password
    # is derived (Student<student_id>@1234 / Faculty<faculty_id>@1234).
    password: str | None = Field(default=None, max_length=128)

    @field_validator("password")
    @classmethod
    def _password_rules(cls, v: str | None) -> str | None:
        # Blank = "use the default password", not a validation error.
        if v is None or not v.strip():
            return None
        if len(v) < 8:
            raise ValueError("password must be at least 8 characters")
        return v
    role: str
    student_id: str | None = None
    faculty_id: str | None = None
    display_name: str | None = None

    @field_validator("role")
    @classmethod
    def _valid_role(cls, v: str) -> str:
        v = v.upper()
        if v not in VALID_ROLES:
            raise ValueError(f"role must be one of {', '.join(VALID_ROLES)}")
        return v

    @field_validator("student_id", "faculty_id", "display_name")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        return v.strip() if v and v.strip() else None


class UserUpdateRequest(BaseModel):
    role: str | None = None
    is_active: bool | None = None
    student_id: str | None = None
    faculty_id: str | None = None
    # None = leave the password unchanged; "" = reset to the deterministic
    # role default (Student<id>@1234 / Faculty<id>@1234 / Admin<user_id>@1234);
    # a non-empty value becomes the new password (8-128 characters).
    password: str | None = Field(default=None, max_length=128)
    display_name: str | None = None

    @field_validator("password")
    @classmethod
    def _update_password_rules(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return v
        if len(v) < 8:
            raise ValueError("password must be at least 8 characters")
        return v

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
        raise HTTPException(
            status_code=403, detail="Only a Super Admin may manage Super Admin accounts."
        )


def _default_password_for(role: str, user_id: str,
                          student_id: str | None,
                          faculty_id: str | None) -> str:
    """Deterministic default password per role and linked ID.

    STUDENT  -> Student<student_id>@1234   e.g. StudentSTU0001@1234
    FACULTY  -> Faculty<faculty_id>@1234   e.g. FacultyFAC001@1234
    ADMIN    -> Admin<user_id>@1234
    """
    if role == "STUDENT":
        return f"Student{student_id}@1234"
    if role == "FACULTY":
        return f"Faculty{faculty_id}@1234"
    return f"Admin{user_id}@1234"


def _default_password(body: UserCreateRequest) -> str:
    return _default_password_for(
        body.role, body.user_id, body.student_id, body.faculty_id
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
) -> dict:
    _guard_super_admin(user, body.role)
    if body.role == "STUDENT" and not body.student_id:
        raise HTTPException(status_code=400, detail="STUDENT users need a linked student_id.")
    if body.role == "FACULTY" and not body.faculty_id:
        raise HTTPException(status_code=400, detail="FACULTY users need a linked faculty_id.")
    if not body.display_name:
        body.display_name = body.user_id
    explicit_password = bool(body.password)
    password = body.password or _default_password(body)
    try:
        users.create_user(
            body.user_id, password, body.role,
            student_id=body.student_id, faculty_id=body.faculty_id,
            display_name=body.display_name,
            must_change_password=not explicit_password,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    audit.audit(
        user.user_id, user.role, "users:create",
        resource=body.user_id, detail=f"role={body.role}",
    )
    return {
        "created": body.user_id,
        "role": body.role,
        "display_name": body.display_name,
        "must_change_password": not explicit_password,
    }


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
    if body.role:
        _guard_super_admin(user, body.role)
    # Blank password = reset to the deterministic role default.
    reset_default = body.password == ""
    new_password = (
        _default_password_for(
            target["role"], target["user_id"],
            target.get("student_id"), target.get("faculty_id"),
        )
        if reset_default
        else body.password
    )
    if not users.update_user(
        user_id, role=body.role, is_active=body.is_active,
        student_id=body.student_id, faculty_id=body.faculty_id,
        password=new_password, display_name=body.display_name,
    ):
        raise HTTPException(status_code=404, detail="User not found")
    audit.audit(
        user.user_id, user.role, "users:update",
        resource=user_id,
        detail=f"fields={', '.join(k for k, v in body.model_dump(exclude={'password'}).items() if v is not None)}"
        + (" +password" if body.password is not None else ""),
    )
    return {
        "updated": user_id,
        "must_change_password": body.password is not None,
    }


@router.delete("/users/{user_id}")
def delete_user(
    user_id: str,
    user: CurrentUser = Depends(require_permission("users:manage")),
) -> dict:
    """Permanently remove a user account (sign-in access only).

    Academic records keyed by student_id/faculty_id are kept. Admins
    cannot delete themselves; only SUPER_ADMIN may delete SUPER_ADMIN
    accounts (same guard as every other user-management operation).
    """
    if user_id == user.user_id:
        raise HTTPException(
            status_code=400, detail="You cannot delete your own account."
        )
    target = users.get_user(user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    _guard_super_admin(user, target["role"])
    users.delete_user(user_id)
    audit.audit(
        user.user_id, user.role, "users:delete",
        resource=user_id, detail=f"role={target['role']}",
    )
    return {"deleted": user_id}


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