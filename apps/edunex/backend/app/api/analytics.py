"""Learning analytics endpoints — every number comes from the Gold layer."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core import audit
from app.core.rbac import require_permission
from app.core.security import CurrentUser
from app.repositories import reads

router = APIRouter(prefix="/analytics", tags=["analytics"])

_KINDS = (
    "performance", "attendance", "engagement", "dropout-risk",
    "course-performance", "course-completion", "faculty-performance",
)


@router.get("/{kind}")
def analytics_endpoint(
    kind: str,
    department: str | None = None,
    course_id: str | None = None,
    below: float | None = Query(default=None, description="attendance below %"),
    risk_level: str | None = Query(default=None, pattern="^(High|Medium|Low)$"),
    user: CurrentUser = Depends(require_permission("analytics:read")),
):
    """Gold-table analytics with filters. STUDENT results are constrained
    to their own student_id by post-filtering (gold tables are aggregate)."""
    if kind not in _KINDS:
        raise HTTPException(status_code=404, detail=f"Unknown analytics: {kind}")

    filters = {
        "department": department, "course_id": course_id,
        "below": below, "risk_level": risk_level,
    }
    filters = {k: v for k, v in filters.items() if v not in (None, "", "all")}
    result = reads.analytics(kind, filters, user)

    # Row-level security for students on student-keyed gold tables.
    if user.role == "STUDENT" and kind in ("performance", "engagement", "dropout-risk"):
        sid = (user.student_id or "").upper()
        result["rows"] = [r for r in result["rows"] if str(r.get("student_id", "")).upper() == sid]
        result["total"] = len(result["rows"])
    audit.audit(user.user_id, user.role, f"analytics:{kind}")
    return result