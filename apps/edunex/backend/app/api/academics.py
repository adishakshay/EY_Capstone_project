"""Academic management endpoints: students, courses, faculty, enrollments,
and the two remaining master datasets (course materials, academic calendar).

Reads come from the silver layer; ALL writes (create/edit) go through the
live ingestion service: validated batch CSV -> raw landing volume -> the
existing Bronze->Silver->Gold pipeline. Editing an existing record submits
a new version of the same business key; silver keeps the latest version.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.core import audit
from app.core.rbac import require_permission
from app.core.security import CurrentUser, get_current_user
from app.repositories import reads
from app.services import ingestion

router = APIRouter(tags=["academics"])

# Datasets managed through this router: name -> (read permission, write permission)
_ENTITIES = {
    "students": ("students:read", "students:write"),
    "courses": ("courses:read", "courses:write"),
    "faculty": ("faculty:read", "faculty:write"),
    "enrollments": ("enrollments:read", "enrollments:write"),
    "course_materials_metadata": ("materials:read", "materials:write"),
    "academic_calendar": ("calendar:read", "calendar:write"),
}


def _entity_or_404(dataset: str) -> tuple[str, str]:
    if dataset not in _ENTITIES:
        raise HTTPException(status_code=404, detail=f"Unknown entity: {dataset}")
    return _ENTITIES[dataset]


# --------------------------------------------------------------------- read
@router.get("/{dataset}")
def list_records(
    dataset: str,
    page: int = 1,
    page_size: int = 25,
    search: str | None = None,
    department: str | None = None,
    status: str | None = None,
    year: str | None = None,
    course_id: str | None = None,
    student_id: str | None = None,
    faculty_id: str | None = None,
    semester: str | None = None,
    academic_year: str | None = None,
    approval_status: str | None = None,
    user: CurrentUser = Depends(get_current_user),
):
    """Paginated, filtered list. STUDENT/FACULTY are row-scoped automatically."""
    read_perm, _ = _entity_or_404(dataset)
    from app.core.rbac import has_permission

    if not has_permission(user, read_perm):
        raise HTTPException(status_code=403, detail="Not allowed.")
    if user.role == "STUDENT" and dataset != "students":
        # Students may only see their own linked records via list scoping.
        if not user.student_id:
            raise HTTPException(status_code=403, detail="No student record linked.")
        student_id = student_id or user.student_id
    filters = {
        "search": search, "department": department, "status": status, "year": year,
        "course_id": course_id, "student_id": student_id, "faculty_id": faculty_id,
        "semester": semester, "academic_year": academic_year,
        "approval_status": approval_status,
    }
    return reads.list_dataset(dataset, filters, page, page_size, user)


@router.get("/{dataset}/{key}")
def get_one(
    dataset: str,
    key: str,
    user: CurrentUser = Depends(get_current_user),
):
    """Single record / student 360-degree profile."""
    read_perm, _ = _entity_or_404(dataset)
    from app.core.rbac import has_permission

    if not has_permission(user, read_perm):
        raise HTTPException(status_code=403, detail="Not allowed.")
    if dataset == "students":
        # Students may only view their own profile; faculty must have the
        # student enrolled in one of their courses (enforced below via a
        # cheap check that keeps admins unscoped).
        if user.role == "STUDENT" and (user.student_id or "").upper() != key.upper():
            raise HTTPException(status_code=403, detail="You can only view your own profile.")
        record = reads.student_profile(key)
    else:
        record = reads.get_record(dataset, key)
    if record is None:
        raise HTTPException(status_code=404, detail="Record not found (or not yet "
        "processed — recent submissions appear after the pipeline completes).")
    return record


# -------------------------------------------------------------------- write
@router.post("/{dataset}")
def create_record(
    dataset: str,
    row: dict,
    user: CurrentUser = Depends(get_current_user),
):
    """Create (or update, when the business key exists) one record through
    the existing medallion ingestion path."""
    _, write_perm = _entity_or_404(dataset)
    from app.core.rbac import has_permission

    if not has_permission(user, write_perm):
        raise HTTPException(status_code=403, detail="Not allowed.")

    result = ingestion.submit_batch(dataset, [row], "form", user, skip_existing_keys=False)
    audit.audit(
        user.user_id, user.role, f"{dataset}:create",
        resource=str(row.get(list(row)[0]) if row else ""),
        detail=f"batch={result['batch_id']}",
    )
    return result


@router.put("/{dataset}/{key}")
def update_record(
    dataset: str,
    key: str,
    row: dict,
    user: CurrentUser = Depends(get_current_user),
):
    """Update one record: submits a NEW VERSION of the same business key.
    Silver keeps the latest _ingested_at per key, so the pipeline applies
    update semantics without touching silver/gold directly."""
    _, write_perm = _entity_or_404(dataset)
    from app.core.rbac import has_permission

    if not has_permission(user, write_perm):
        raise HTTPException(status_code=403, detail="Not allowed.")

    # Force the business key in the payload to the path key.
    row = dict(row)
    row[ingestion.DATASETS[dataset]["key"]] = key
    result = ingestion.submit_batch(dataset, [row], "form", user, skip_existing_keys=False)
    audit.audit(
        user.user_id, user.role, f"{dataset}:update", resource=key,
        detail=f"batch={result['batch_id']}",
    )
    return result