"""Academic operations: attendance, exams, exam results, assignments,
and assignment submissions.

All writes flow through the live ingestion service (validated batch CSV ->
raw landing volume -> existing medallion pipeline). Faculty can only write
records for courses they teach; every mark is validated 0..maximum_marks.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core import audit
from app.core.rbac import require_permission
from app.core.security import CurrentUser
from app.repositories import reads
from app.services import ingestion

router = APIRouter(tags=["operations"])
# main.py mounts this router under /api, so paths here are /attendance, /exams, ...


class AttendanceBulkRequest(BaseModel):
    course_id: str
    class_date: str
    semester: str | None = None
    academic_year: str | None = None
    class_start_time: str | None = None
    class_end_time: str | None = None
    total_class_duration: float | None = None
    records: list[dict] = Field(min_length=1)


def _faculty_teaches(user: CurrentUser, course_id: str) -> None:
    """FACULTY writes are limited to their own courses."""
    if user.role == "FACULTY":
        from app.core import db

        rows = db.execute(
            "SELECT 1 FROM smart_education.education.silver_enrollments "
            "WHERE upper(faculty_id) = upper(?) AND upper(course_id) = upper(?)",
            (user.faculty_id or "", course_id),
        )
        if not rows:
            raise HTTPException(status_code=403, detail="You do not teach this course.")


def _enrolled_students(course_id: str) -> set[str]:
    from app.core import db

    rows = db.execute(
        "SELECT student_id FROM smart_education.education.silver_enrollments "
        "WHERE upper(course_id) = upper(?) AND enrollment_status IN ('Enrolled', 'Completed')",
        (course_id,),
    )
    return {str(r[0]).upper() for r in rows}


@router.get("/my/courses")
def my_courses(
    user: CurrentUser = Depends(require_permission("dashboard:read")),
) -> dict:
    """Courses relevant to the caller, for course dropdowns in the UI.

    STUDENT -> enrolled courses; FACULTY -> courses they teach;
    ADMIN/SUPER_ADMIN -> all active courses. Mirrors the server-side
    write scoping so the form only offers courses the role may write.
    """
    from app.core import db

    if user.role == "STUDENT" and user.student_id:
        rows = db.execute(
            "SELECT DISTINCT course_id FROM smart_education.education.silver_enrollments "
            "WHERE upper(student_id) = upper(?) AND course_id IS NOT NULL ORDER BY course_id",
            (user.student_id,),
        )
    elif user.role == "FACULTY" and user.faculty_id:
        rows = db.execute(
            "SELECT DISTINCT course_id FROM smart_education.education.silver_enrollments "
            "WHERE upper(faculty_id) = upper(?) AND course_id IS NOT NULL ORDER BY course_id",
            (user.faculty_id,),
        )
    else:
        rows = db.execute(
            "SELECT course_id FROM smart_education.education.silver_courses "
            "WHERE course_id IS NOT NULL ORDER BY course_id"
        )
    return {"courses": [str(r[0]) for r in rows if r[0]]}


# ------------------------------------------------------------------ attendance
@router.get("/attendance")
def list_attendance(
    page: int = 1,
    page_size: int = 25,
    course_id: str | None = None,
    student_id: str | None = None,
    class_date: str | None = None,
    status: str | None = None,
    user: CurrentUser = Depends(require_permission("attendance:read")),
):
    filters = {
        "course_id": course_id, "student_id": student_id,
        "class_date": class_date, "status": status,
    }
    if user.role == "STUDENT":
        filters["student_id"] = user.student_id
    return reads.list_dataset("attendance", filters, page, page_size, user)


@router.post("/attendance/bulk")
def bulk_attendance(
    body: AttendanceBulkRequest,
    user: CurrentUser = Depends(require_permission("attendance:write")),
):
    """Record attendance for many students of one course/class session.

    Each record: {"student_id", "attendance_status"} (+ optional durations).
    Duplicate prevention: rows already recorded for the same student +
    course + class_date in silver are skipped and reported.
    """
    _faculty_teaches(user, body.course_id)
    enrolled = _enrolled_students(body.course_id)

    # Which (student, date) pairs already exist for this course?
    from app.core import db

    existing = db.execute(
        "SELECT upper(student_id) FROM smart_education.education.silver_attendance "
        "WHERE upper(course_id) = upper(?) AND CAST(class_date AS DATE) = CAST(? AS DATE)",
        (body.course_id, body.class_date),
    )
    already = {str(r[0]).upper() for r in existing}

    rows, skipped = [], []
    import uuid

    for rec in body.records:
        sid = str(rec.get("student_id", "")).strip().upper()
        if sid not in enrolled:
            skipped.append({"student_id": sid, "reason": "not enrolled in this course"})
            continue
        if sid in already:
            skipped.append({"student_id": sid, "reason": "attendance already recorded for this class"})
            continue
        already.add(sid)  # also dedupe within the request
        status = rec.get("attendance_status", "Present")
        attended = body.total_class_duration if status in ("Present", "Late") else 0.0
        pct = (
            round(100.0 * attended / body.total_class_duration, 2)
            if body.total_class_duration
            else (100.0 if status == "Present" else 0.0)
        )
        rows.append(
            {
                "attendance_id": f"ATT{uuid.uuid4().hex[:10].upper()}",
                "student_id": sid,
                "course_id": body.course_id,
                "faculty_id": user.faculty_id,
                "class_date": body.class_date,
                "class_start_time": body.class_start_time,
                "class_end_time": body.class_end_time,
                "attendance_status": status,
                "total_class_duration": body.total_class_duration,
                "attended_duration": attended,
                "attendance_percentage": pct,
                "semester": body.semester,
                "academic_year": body.academic_year,
            }
        )

    result = {"skipped": skipped}
    if rows:
        submitted = ingestion.submit_batch(
            "attendance", rows, "form", user, skip_existing_keys=False
        )
        result.update(submitted)
        audit.audit(
            user.user_id, user.role, "attendance:bulk",
            resource=f"{body.course_id}@{body.class_date}",
            detail=f"batch={submitted['batch_id']} rows={len(rows)} skipped={len(skipped)}",
        )
    else:
        result.update(
            {"batch_id": None, "status": "Failed",
             "message": "No new attendance rows to record (all skipped)."}
        )
    return result


# ---------------------------------------------------------------------- exams
@router.get("/exams")
def list_exams(
    page: int = 1,
    page_size: int = 25,
    course_id: str | None = None,
    semester: str | None = None,
    status: str | None = None,
    search: str | None = None,
    user: CurrentUser = Depends(require_permission("exams:read")),
):
    return reads.list_dataset(
        "exams",
        {"course_id": course_id, "semester": semester, "status": status, "search": search},
        page, page_size, user,
    )


@router.post("/exams")
def create_exam(
    row: dict,
    user: CurrentUser = Depends(require_permission("exams:write")),
):
    _faculty_teaches(user, str(row.get("course_id", "")))
    result = ingestion.submit_batch("exams", [row], "form", user)
    audit.audit(user.user_id, user.role, "exams:create", detail=f"batch={result['batch_id']}")
    return result


@router.post("/exam-results")
def create_exam_result(
    row: dict,
    user: CurrentUser = Depends(require_permission("results:write")),
):
    """Enter marks for one exam result. 0 <= marks <= maximum is enforced by
    the dataset model; grade + pass/fail derive from the grading rule."""
    result = ingestion.submit_batch("exam_results", [row], "form", user)
    audit.audit(user.user_id, user.role, "exam-results:create", detail=f"batch={result['batch_id']}")
    return result


@router.get("/exam-results")
def list_exam_results(
    page: int = 1,
    page_size: int = 25,
    student_id: str | None = None,
    course_id: str | None = None,
    exam_id: str | None = None,
    grade: str | None = None,
    search: str | None = None,
    user: CurrentUser = Depends(require_permission("results:read")),
):
    filters = {
        "student_id": student_id, "course_id": course_id,
        "exam_id": exam_id, "grade": grade, "search": search,
    }
    if user.role == "STUDENT":
        filters["student_id"] = user.student_id
    return reads.list_dataset("exam_results", filters, page, page_size, user)


# ---------------------------------------------------------------- assignments
@router.get("/assignments")
def list_assignments(
    page: int = 1,
    page_size: int = 25,
    course_id: str | None = None,
    status: str | None = None,
    search: str | None = None,
    user: CurrentUser = Depends(require_permission("assignments:read")),
):
    return reads.list_dataset(
        "assignments",
        {"course_id": course_id, "status": status, "search": search},
        page, page_size, user,
    )


@router.post("/assignments")
def create_assignment(
    row: dict,
    user: CurrentUser = Depends(require_permission("assignments:write")),
):
    _faculty_teaches(user, str(row.get("course_id", "")))
    result = ingestion.submit_batch("assignments", [row], "form", user)
    audit.audit(user.user_id, user.role, "assignments:create", detail=f"batch={result['batch_id']}")
    return result


@router.post("/assignment-submissions")
def create_submission(
    row: dict,
    user: CurrentUser = Depends(require_permission("submissions:write")),
):
    """Evaluate a submission: marks 0..maximum enforced by the model.

    STUDENT users can only submit as themselves (server-enforced).
    """
    if user.role == "STUDENT":
        if not user.student_id:
            raise HTTPException(
                status_code=403, detail="Your account is not linked to a student profile."
            )
        row = {**row, "student_id": user.student_id, "marks_obtained": None,
               "evaluated_by": None, "evaluation_date": None}
    result = ingestion.submit_batch("assignment_submissions", [row], "form", user)
    audit.audit(user.user_id, user.role, "submissions:create", detail=f"batch={result['batch_id']}")
    return result


@router.get("/assignment-submissions")
def list_submissions(
    page: int = 1,
    page_size: int = 25,
    student_id: str | None = None,
    course_id: str | None = None,
    assignment_id: str | None = None,
    status: str | None = None,
    search: str | None = None,
    user: CurrentUser = Depends(require_permission("submissions:read")),
):
    filters = {
        "student_id": student_id, "course_id": course_id,
        "assignment_id": assignment_id, "status": status, "search": search,
    }
    if user.role == "STUDENT":
        filters["student_id"] = user.student_id
    return reads.list_dataset("assignment_submissions", filters, page, page_size, user)