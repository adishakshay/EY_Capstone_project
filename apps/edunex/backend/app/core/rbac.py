"""Role-Based Access Control.

Four roles: SUPER_ADMIN, ADMIN, FACULTY, STUDENT. The backend is the
security boundary: every endpoint declares the permission it needs and
this module enforces it from the JWT identity. The frontend hides UI
elements for usability only — it is never trusted for authorization.

Role -> permission matrix (mirrors docs/rbac_matrix.md in the frontend docs):

  SUPER_ADMIN  everything, incl. managing SUPER_ADMIN users + system settings
  ADMIN        academic records, users (non-super), ingestion, pipelines, AI
  FACULTY      their courses only: attendance, exams, results, assignments
               (user management is admin-only)
  STUDENT      own records only: profile, progress, materials, AI assistant
"""

from __future__ import annotations

from fastapi import Depends, HTTPException

from app.core.security import CurrentUser, get_current_user

SUPER_ADMIN = "SUPER_ADMIN"
ADMIN = "ADMIN"
FACULTY = "FACULTY"
STUDENT = "STUDENT"
ALL_ROLES = (SUPER_ADMIN, ADMIN, FACULTY, STUDENT)

PERMISSIONS: dict[str, set[str]] = {
    SUPER_ADMIN: {
        "dashboard:read", "students:read", "students:write",
        "courses:read", "courses:write", "faculty:read", "faculty:write",
        "enrollments:read", "enrollments:write", "attendance:read", "attendance:write",
        "exams:read", "exams:write", "results:read", "results:write",
        "assignments:read", "assignments:write", "submissions:read", "submissions:write",
        "materials:read", "materials:write", "calendar:read", "calendar:write",
        "analytics:read", "ingestion:create", "ingestion:read", "ingestion:retry",
        "pipeline:read", "pipeline:trigger", "ai:ask", "genie:ask",
        "users:manage", "settings:manage", "audit:read",
    },
    ADMIN: {
        "dashboard:read", "students:read", "students:write",
        "courses:read", "courses:write", "faculty:read", "faculty:write",
        "enrollments:read", "enrollments:write", "attendance:read", "attendance:write",
        "exams:read", "exams:write", "results:read", "results:write",
        "assignments:read", "assignments:write", "submissions:read", "submissions:write",
        "materials:read", "materials:write", "calendar:read", "calendar:write",
        "analytics:read", "ingestion:create", "ingestion:read", "ingestion:retry",
        "pipeline:read", "pipeline:trigger", "ai:ask", "genie:ask",
        "users:manage", "audit:read",
    },
    FACULTY: {
        "dashboard:read", "students:read", "courses:read", "faculty:read",
        "enrollments:read", "attendance:read", "attendance:write",
        "exams:read", "exams:write", "results:read", "results:write",
        "assignments:read", "assignments:write", "submissions:read", "submissions:write",
        "materials:read", "materials:write", "calendar:read",
        "analytics:read", "ingestion:read", "ai:ask", "genie:ask",
    },
    STUDENT: {
        "dashboard:read", "students:read", "courses:read", "enrollments:read",
        "attendance:read", "exams:read", "results:read",
        "assignments:read", "submissions:read", "submissions:write",
        "materials:read", "calendar:read",
        "analytics:read", "ai:ask",
    },
}


def has_permission(user: CurrentUser, permission: str) -> bool:
    return permission in PERMISSIONS.get(user.role, set())


def require_permission(permission: str):
    """FastAPI dependency factory enforcing one permission."""

    def _dependency(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if not has_permission(user, permission):
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to perform this action.",
            )
        return user

    return _dependency


def require_any_role(*roles: str):
    """FastAPI dependency factory enforcing role membership."""

    def _dependency(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if user.role not in roles:
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to perform this action.",
            )
        return user

    return _dependency


def scope_student_id(user: CurrentUser) -> str | None:
    """STUDENT users are hard-scoped to their own student_id (row-level)."""
    return user.student_id if user.role == STUDENT else None


def scope_faculty_id(user: CurrentUser) -> str | None:
    """FACULTY users are hard-scoped to their own faculty_id (row-level)."""
    return user.faculty_id if user.role == FACULTY else None