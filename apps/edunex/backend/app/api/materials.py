"""Course materials API: typed-text and file-upload creation, content read.

Materials created here (faculty for their own courses, admins for any
course) are:
  1. registered as metadata rows through the async ingestion flow
     (validated -> batch CSV in the raw volume -> bronze -> pipeline
     -> silver/gold), auto-approved since the creator is faculty/admin;
  2. stored in full (typed text or uploaded .txt/.md, up to 10,000,000
     words) in app_material_content for students to read in the app;
  3. chunked into the RAG corpus so the AI Learning Assistant can answer
     questions about them (document_name == material file_name).

Reads: GET /api/materials/{id}/content enforces role scoping — students
only enrolled-course approved materials, faculty only their courses.
"""

from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, field_validator

from app.core import audit
from app.core.rbac import require_permission
from app.core.security import CurrentUser
from app.repositories import materials as materials_repo
from app.services import ingestion

router = APIRouter(tags=["materials"])

MAX_WORDS = 10_000_000
MAX_UPLOAD_BYTES = 100 * 1024 * 1024  # 100 MB


class MaterialCreateRequest(BaseModel):
    course_id: str
    material_title: str
    material_type: str = "Notes"
    subject: str | None = None
    topic: str | None = None
    chapter: float | None = None
    content: str

    @field_validator("material_type")
    @classmethod
    def _v_type(cls, v: str) -> str:
        v = (v or "Notes").strip().title()
        if v not in ("Syllabus", "Notes", "Assignment", "Reference"):
            raise ValueError("material_type must be Syllabus, Notes, Assignment or Reference")
        return v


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


def _course_teacher(course_id: str, user: CurrentUser) -> str | None:
    """faculty_id for the metadata row: the caller's own id for faculty,
    otherwise the course's teacher from enrollments."""
    if user.role == "FACULTY":
        return user.faculty_id
    from app.core import db

    rows = db.execute(
        "SELECT faculty_id FROM smart_education.education.silver_enrollments "
        "WHERE upper(course_id) = upper(?) AND faculty_id IS NOT NULL LIMIT 1",
        (course_id,),
    )
    return str(rows[0][0]) if rows else None


def _validated_text(content: str) -> str:
    text = content.strip()
    if not text:
        raise HTTPException(status_code=422, detail="Material content is empty.")
    words = len(text.split())
    if words > MAX_WORDS:
        raise HTTPException(
            status_code=422,
            detail=f"Material exceeds the maximum of {MAX_WORDS:,} words (got {words:,}).",
        )
    return text


def _create_material(
    user: CurrentUser,
    course_id: str,
    material_title: str,
    material_type: str,
    subject: str | None,
    topic: str | None,
    chapter: float | None,
    content: str,
) -> dict:
    course_id = course_id.strip().upper()
    material_title = material_title.strip()
    if not course_id or not material_title:
        raise HTTPException(status_code=422, detail="Course ID and material title are required.")
    _faculty_teaches(user, course_id)
    text = _validated_text(content)

    material_id = f"MAT{uuid.uuid4().hex[:10].upper()}"
    file_name = f"{material_id}.txt"
    metadata_row = {
        "material_id": material_id,
        "course_id": course_id,
        "faculty_id": _course_teacher(course_id, user),
        "material_title": material_title,
        "material_type": material_type,
        "file_name": file_name,
        "file_path": f"raw/materials/{file_name}",
        "subject": subject,
        "topic": topic,
        "chapter": chapter,
        "version": 1,
        "upload_date": date.today().isoformat(),
        "approval_status": "Approved",  # creator is faculty/admin
        "approved_by": user.user_id,
        "document_status": "Active",
    }

    receipt = ingestion.submit_batch(
        "course_materials_metadata", [metadata_row], "form", user
    )
    words = materials_repo.save_content(material_id, text, user.user_id)
    indexed = materials_repo.index_for_rag(material_id, file_name, text)
    audit.audit(
        user.user_id, user.role, "materials:create",
        resource=material_id,
        detail=f"course={course_id} words={words} batch={receipt.get('batch_id')} rag_indexed={indexed}",
    )
    return {
        **receipt,
        "material_id": material_id,
        "file_name": file_name,
        "word_count": words,
        "rag_indexed": indexed,
    }


@router.post("/materials")
def create_material(
    body: MaterialCreateRequest,
    user: CurrentUser = Depends(require_permission("materials:write")),
) -> dict:
    """Create a material by typing its text (up to 10,000,000 words)."""
    return _create_material(
        user, body.course_id, body.material_title, body.material_type,
        body.subject, body.topic, body.chapter, body.content,
    )


@router.post("/materials/upload")
async def upload_material(
    course_id: str = Form(...),
    material_title: str = Form(...),
    material_type: str = Form("Notes"),
    subject: str | None = Form(None),
    topic: str | None = Form(None),
    chapter: float | None = Form(None),
    file: UploadFile = File(...),
    user: CurrentUser = Depends(require_permission("materials:write")),
) -> dict:
    """Create a material by uploading a plain-text file (.txt or .md)."""
    name = (file.filename or "").lower()
    if not (name.endswith(".txt") or name.endswith(".md")):
        raise HTTPException(
            status_code=422,
            detail="Only plain-text files (.txt or .md) can be uploaded.",
        )
    raw = await file.read()
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=422, detail="File exceeds the 100 MB limit.")
    try:
        content = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=422,
            detail="Could not read the file as UTF-8 text. Save it as .txt/.md and retry.",
        ) from None
    return _create_material(
        user, course_id, material_title, material_type,
        subject, topic, chapter, content,
    )


@router.get("/materials/{material_id}/content")
def material_content(
    material_id: str,
    user: CurrentUser = Depends(require_permission("materials:read")),
) -> dict:
    """Read one material's full text with role scoping."""
    from app.core import db

    meta = db.execute(
        "SELECT course_id, approval_status, document_status "
        "FROM smart_education.education.silver_course_materials_metadata "
        "WHERE material_id = ?",
        (material_id,),
    )
    if not meta:
        raise HTTPException(status_code=404, detail="Material not found yet — it may still be processing.")
    course_id = str(meta[0][0])

    if user.role == "FACULTY":
        rows = db.execute(
            "SELECT 1 FROM smart_education.education.silver_enrollments "
            "WHERE upper(faculty_id) = upper(?) AND upper(course_id) = upper(?)",
            (user.faculty_id or "", course_id),
        )
        if not rows:
            raise HTTPException(status_code=403, detail="You do not teach this course.")
    elif user.role == "STUDENT":
        if str(meta[0][1]) != "Approved" or str(meta[0][2]) != "Active":
            raise HTTPException(status_code=403, detail="This material is not approved for students.")
        rows = db.execute(
            "SELECT 1 FROM smart_education.education.silver_enrollments "
            "WHERE upper(student_id) = upper(?) AND upper(course_id) = upper(?) "
            "AND enrollment_status IN ('Enrolled', 'Completed')",
            (user.student_id or "", course_id),
        )
        if not rows:
            raise HTTPException(status_code=403, detail="You are not enrolled in this course.")

    record = materials_repo.get_content(material_id)
    if record is None:
        raise HTTPException(status_code=404, detail="No stored content for this material.")
    return {"material_id": material_id, "course_id": course_id, **record}
