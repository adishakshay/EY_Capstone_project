"""Dashboard endpoints — always driven by real Gold/Silver data.

GET /api/dashboard/summary  — institution KPIs + chart series (ADMIN/FACULTY)
GET /api/dashboard/student  — personalised STUDENT dashboard (own data only)
GET /api/dashboard/faculty — faculty course analytics (own courses only)
GET /api/dashboard/filters — filter option lists for the UI dropdowns
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.core import audit
from app.core.rbac import require_permission
from app.core.security import CurrentUser, get_current_user
from app.repositories import reads

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary")
def summary(
    user: CurrentUser = Depends(require_permission("dashboard:read")),
):
    """Institution-level KPIs and visualisations from the Gold layer."""
    audit.audit(user.user_id, user.role, "dashboard:summary")
    if user.role == "STUDENT":
        raise HTTPException(status_code=403, detail="Students have a personalised dashboard.")
    return reads.dashboard_summary()


@router.get("/student")
def student_dashboard(user: CurrentUser = Depends(require_permission("dashboard:read"))):
    """Personalised dashboard: own courses, attendance, results, progress,
    upcoming exams/assignments and the academic calendar."""
    if not user.student_id:
        raise HTTPException(
            status_code=403,
            detail="Your login is not linked to a student record (missing student_id).",
        )
    audit.audit(user.user_id, user.role, "dashboard:student", resource=user.student_id)
    return reads.student_dashboard(user.student_id)


@router.get("/faculty")
def faculty_dashboard(user: CurrentUser = Depends(require_permission("dashboard:read"))):
    """Assigned courses with enrolled students, attendance and performance."""
    if not user.faculty_id:
        raise HTTPException(
            status_code=403,
            detail="Your login is not linked to a faculty record (missing faculty_id).",
        )
    audit.audit(user.user_id, user.role, "dashboard:faculty", resource=user.faculty_id)
    return reads.faculty_overview(user.faculty_id)


@router.get("/filters")
def filters(user: CurrentUser = Depends(require_permission("dashboard:read"))):
    """Distinct departments/courses/semesters/academic years for filters."""
    return reads.filter_options()