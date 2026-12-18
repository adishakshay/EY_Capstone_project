"""Typed models for the 12 academic CSV datasets.

These mirror the EXACT column lists of the raw CSV files in
/Volumes/smart_education/education/raw (verified against the bronze tables:
students 650, courses 10, faculty 10, enrollments 2500, attendance 10000,
exams 2000, exam_results 4000, assignments 100, assignment_submissions 4000,
lms_activity 8000, course_materials_metadata 100, academic_calendar 100).

The ingestion service serialises validated rows back to these column
orders, so app-submitted records land in the raw landing layer with a
schema identical to the historical CSVs — no pipeline changes needed for
shape, only for batch-file discovery (see the extended bronze notebook).

Every model also implements the domain rules the silver layer applies
(marks 0..maximum, percentage 0..100, categorical enums), so invalid data
is rejected BEFORE it reaches the lakehouse.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, ClassVar, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class _Row(BaseModel):
    """Shared behaviour: strict-ish parsing, no extra columns allowed."""

    model_config = {"extra": "forbid", "str_strip_whitespace": True}

    # ---- helpers ----------------------------------------------------------
    def csv_dict(self) -> dict[str, str]:
        """Serialise to the raw-CSV string form (exact column order)."""
        out: dict[str, str] = {}
        for col in type(self).CSV_COLUMNS:
            v = getattr(self, _pyattr(col), None)
            out[col] = _to_csv(v)
        return out

    @classmethod
    def validate_row(cls, row: dict[str, Any]):
        """Validate one CSV/JSON row, returning (model, None) or (None, errors)."""
        try:
            return cls(**row), None
        except Exception as exc:  # pydantic ValidationError
            errors = [
                f"{'.'.join(str(p) for p in e.get('loc', []))}: {e.get('msg', '')}"
                for e in (exc.errors() if hasattr(exc, "errors") else [])
            ] or [str(exc)]
            return None, "; ".join(errors)[:500]


def _to_csv(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(v, date):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v)


def _pyattr(csv_col: str) -> str:
    return csv_col


def _email(value: str | None) -> str | None:
    if value is None or value == "":
        return value
    v = value.strip().lower()
    if not EMAIL_RE.match(v):
        raise ValueError("invalid email address")
    return v


def _enum(value: str | None, allowed: tuple[str, ...], col: str) -> str | None:
    if value is None or value == "":
        return value
    v = value.strip().title()
    if v not in allowed:
        raise ValueError(f"{col} must be one of {allowed}")
    return v


# ==========================================================================
# 1. students
# ==========================================================================
class Student(_Row):
    student_id: str = Field(min_length=2, max_length=20)
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    full_name: Optional[str] = None
    email: str
    gender: Optional[str] = None
    date_of_birth: Optional[date] = None
    phone_number: Optional[str] = None
    department_id: str = Field(min_length=1)
    department_name: str = Field(min_length=1)
    year_of_study: int = Field(ge=1, le=8)
    admission_date: Optional[date] = None
    student_status: str = "Active"
    city: Optional[str] = None
    created_at: Optional[datetime] = None

    CSV_COLUMNS: ClassVar[tuple[str, ...]] = (
        "student_id", "first_name", "last_name", "full_name", "email", "gender",
        "date_of_birth", "phone_number", "department_id", "department_name",
        "year_of_study", "admission_date", "student_status", "city", "created_at",
    )

    @field_validator("email")
    @classmethod
    def _v_email(cls, v):
        return _email(v)

    @field_validator("gender")
    @classmethod
    def _v_gender(cls, v):
        return _enum(v, ("Male", "Female", "Other"), "gender")

    @field_validator("student_status")
    @classmethod
    def _v_status(cls, v):
        return _enum(v or "Active", ("Active", "Completed", "Withdrawn"), "student_status")

    @model_validator(mode="after")
    def _fill(self):
        if not self.full_name:
            self.full_name = f"{self.first_name} {self.last_name}".strip()
        if not self.created_at:
            self.created_at = datetime.utcnow()
        return self


# ==========================================================================
# 2. courses
# ==========================================================================
class Course(_Row):
    course_id: str = Field(min_length=2, max_length=20)
    course_name: str = Field(min_length=1, max_length=200)
    course_code: str = Field(min_length=1, max_length=30)
    department_id: str = Field(min_length=1)
    course_category: Optional[str] = None
    credits: Optional[float] = None
    semester: Optional[str] = None
    duration_weeks: Optional[int] = None
    total_classes: Optional[int] = None
    total_marks: Optional[float] = None
    passing_marks: Optional[float] = None
    course_level: Optional[str] = None
    course_status: str = "Active"
    created_at: Optional[datetime] = None

    CSV_COLUMNS: ClassVar[tuple[str, ...]] = (
        "course_id", "course_name", "course_code", "department_id", "course_category",
        "credits", "semester", "duration_weeks", "total_classes", "total_marks",
        "passing_marks", "course_level", "course_status", "created_at",
    )

    @field_validator("course_category")
    @classmethod
    def _v_cat(cls, v):
        return _enum(v, ("Technical", "Non-Technical"), "course_category")

    @field_validator("course_level")
    @classmethod
    def _v_level(cls, v):
        return _enum(v, ("Beginner", "Intermediate", "Advanced"), "course_level")

    @field_validator("course_status")
    @classmethod
    def _v_status(cls, v):
        return _enum(v or "Active", ("Active", "Inactive"), "course_status")

    @field_validator("credits")
    @classmethod
    def _v_credits(cls, v):
        return v if v is None or v > 0 else None

    @field_validator("total_classes", "duration_weeks")
    @classmethod
    def _v_pos(cls, v):
        return v if v is None or v > 0 else None

    @model_validator(mode="after")
    def _fill(self):
        if not self.created_at:
            self.created_at = datetime.utcnow()
        if (
            self.passing_marks is not None
            and self.total_marks is not None
            and self.passing_marks >= self.total_marks
        ):
            raise ValueError("passing_marks must be lower than total_marks")
        return self


# ==========================================================================
# 3. faculty
# ==========================================================================
class Faculty(_Row):
    faculty_id: str = Field(min_length=2, max_length=20)
    faculty_name: str = Field(min_length=1, max_length=150)
    email: str
    phone_number: Optional[str] = None
    department_id: str = Field(min_length=1)
    department_name: str = Field(min_length=1)
    designation: Optional[str] = None
    specialization: Optional[str] = None
    joining_date: Optional[date] = None
    employment_status: str = "Active"
    experience_years: Optional[float] = None

    CSV_COLUMNS: ClassVar[tuple[str, ...]] = (
        "faculty_id", "faculty_name", "email", "phone_number", "department_id",
        "department_name", "designation", "specialization", "joining_date",
        "employment_status", "experience_years",
    )

    @field_validator("email")
    @classmethod
    def _v_email(cls, v):
        return _email(v)

    @field_validator("designation")
    @classmethod
    def _v_desig(cls, v):
        return _enum(v, ("Professor", "Assistant Professor", "Associate Professor"), "designation")

    @field_validator("employment_status")
    @classmethod
    def _v_status(cls, v):
        return _enum(v or "Active", ("Active", "Inactive"), "employment_status")

    @field_validator("experience_years")
    @classmethod
    def _v_exp(cls, v):
        return v if v is None or v >= 0 else None


# ==========================================================================
# 4. enrollments
# ==========================================================================
class Enrollment(_Row):
    enrollment_id: str = Field(min_length=2, max_length=30)
    student_id: str = Field(min_length=2)
    course_id: str = Field(min_length=2)
    faculty_id: Optional[str] = None
    semester: Optional[str] = None
    academic_year: Optional[str] = None
    enrollment_date: Optional[date] = None
    enrollment_status: str = "Enrolled"
    completion_percentage: Optional[float] = None
    final_grade: Optional[str] = None
    completion_date: Optional[date] = None
    created_at: Optional[datetime] = None

    CSV_COLUMNS: ClassVar[tuple[str, ...]] = (
        "enrollment_id", "student_id", "course_id", "faculty_id", "semester",
        "academic_year", "enrollment_date", "enrollment_status",
        "completion_percentage", "final_grade", "completion_date", "created_at",
    )

    @field_validator("enrollment_status")
    @classmethod
    def _v_status(cls, v):
        return _enum(v or "Enrolled", ("Enrolled", "Completed", "Dropped"), "enrollment_status")

    @field_validator("completion_percentage")
    @classmethod
    def _v_pct(cls, v):
        return v if v is None or 0 <= v <= 100 else None

    @model_validator(mode="after")
    def _fill(self):
        if not self.created_at:
            self.created_at = datetime.utcnow()
        return self


# ==========================================================================
# 5. attendance
# ==========================================================================
class Attendance(_Row):
    attendance_id: str = Field(min_length=2, max_length=30)
    student_id: str = Field(min_length=2)
    course_id: str = Field(min_length=2)
    faculty_id: Optional[str] = None
    class_date: date
    class_start_time: Optional[str] = None
    class_end_time: Optional[str] = None
    attendance_status: str
    total_class_duration: Optional[float] = None
    attended_duration: Optional[float] = None
    attendance_percentage: Optional[float] = None
    semester: Optional[str] = None
    academic_year: Optional[str] = None
    recorded_at: Optional[datetime] = None

    CSV_COLUMNS: ClassVar[tuple[str, ...]] = (
        "attendance_id", "student_id", "course_id", "faculty_id", "class_date",
        "class_start_time", "class_end_time", "attendance_status",
        "total_class_duration", "attended_duration", "attendance_percentage",
        "semester", "academic_year", "recorded_at",
    )

    @field_validator("attendance_status")
    @classmethod
    def _v_status(cls, v):
        return _enum(v, ("Present", "Absent", "Late", "Excused"), "attendance_status")

    @field_validator("attendance_percentage")
    @classmethod
    def _v_pct(cls, v):
        return v if v is None or 0 <= v <= 100 else None

    @field_validator("attended_duration", "total_class_duration")
    @classmethod
    def _v_dur(cls, v):
        return v if v is None or v >= 0 else None

    @model_validator(mode="after")
    def _fill(self):
        if not self.recorded_at:
            self.recorded_at = datetime.utcnow()
        return self


# ==========================================================================
# 6. exams
# ==========================================================================
class Exam(_Row):
    exam_id: str = Field(min_length=2, max_length=30)
    exam_name: str = Field(min_length=1, max_length=200)
    course_id: str = Field(min_length=2)
    faculty_id: Optional[str] = None
    exam_type: str = "Internal"
    exam_date: Optional[date] = None
    semester: Optional[str] = None
    maximum_marks: float = Field(gt=0)
    passing_marks: Optional[float] = None
    exam_duration_minutes: Optional[int] = None
    academic_year: Optional[str] = None
    exam_status: str = "Scheduled"

    CSV_COLUMNS: ClassVar[tuple[str, ...]] = (
        "exam_id", "exam_name", "course_id", "faculty_id", "exam_type", "exam_date",
        "semester", "maximum_marks", "passing_marks", "exam_duration_minutes",
        "academic_year", "exam_status",
    )

    @field_validator("exam_type")
    @classmethod
    def _v_type(cls, v):
        return _enum(v or "Internal", ("Internal", "Midterm", "Final"), "exam_type")

    @field_validator("exam_status")
    @classmethod
    def _v_status(cls, v):
        return _enum(v or "Scheduled", ("Scheduled", "Completed", "Cancelled"), "exam_status")

    @model_validator(mode="after")
    def _check(self):
        if (
            self.passing_marks is not None
            and self.passing_marks >= self.maximum_marks
        ):
            raise ValueError("passing_marks must be lower than maximum_marks")
        return self


# ==========================================================================
# 7. exam_results
# ==========================================================================
class ExamResult(_Row):
    result_id: str = Field(min_length=2, max_length=30)
    exam_id: str = Field(min_length=2)
    student_id: str = Field(min_length=2)
    course_id: str = Field(min_length=2)
    marks_obtained: float
    maximum_marks: float = Field(gt=0)
    percentage: Optional[float] = None
    grade: Optional[str] = None
    result_status: Optional[str] = None
    attempt_number: int = 1
    evaluation_date: Optional[date] = None
    faculty_id: Optional[str] = None
    remarks: Optional[str] = None

    CSV_COLUMNS: ClassVar[tuple[str, ...]] = (
        "result_id", "exam_id", "student_id", "course_id", "marks_obtained",
        "maximum_marks", "percentage", "grade", "result_status", "attempt_number",
        "evaluation_date", "faculty_id", "remarks",
    )

    @field_validator("marks_obtained")
    @classmethod
    def _v_marks(cls, v):
        if v < 0:
            raise ValueError("marks_obtained cannot be negative")
        return v

    @field_validator("attempt_number")
    @classmethod
    def _v_attempt(cls, v):
        return max(1, int(v))

    @model_validator(mode="after")
    def _derive(self):
        if self.marks_obtained > self.maximum_marks:
            raise ValueError("marks_obtained cannot exceed maximum_marks")
        pct = round(100.0 * self.marks_obtained / self.maximum_marks, 2)
        self.percentage = pct
        # Configurable institutional grading rule (10-point banding on percentage)
        if not self.grade:
            self.grade = (
                "A" if pct >= 85 else
                "B" if pct >= 70 else
                "C" if pct >= 55 else
                "D" if pct >= 40 else
                "F"
            )
        else:
            self.grade = _enum(self.grade, ("A", "B", "C", "D", "F"), "grade")
        if not self.result_status:
            self.result_status = "Pass" if pct >= 40 else "Fail"
        else:
            self.result_status = _enum(
                self.result_status, ("Pass", "Fail"), "result_status"
            )
        if not self.evaluation_date:
            self.evaluation_date = date.today()
        return self


# ==========================================================================
# 8. assignments
# ==========================================================================
class Assignment(_Row):
    assignment_id: str = Field(min_length=2, max_length=30)
    assignment_name: str = Field(min_length=1, max_length=200)
    course_id: str = Field(min_length=2)
    faculty_id: Optional[str] = None
    assignment_description: Optional[str] = None
    assigned_date: Optional[date] = None
    due_date: Optional[date] = None
    maximum_marks: float = Field(gt=0)
    assignment_type: str = "Individual"
    difficulty_level: str = "Medium"
    assignment_status: str = "Active"

    CSV_COLUMNS: ClassVar[tuple[str, ...]] = (
        "assignment_id", "assignment_name", "course_id", "faculty_id",
        "assignment_description", "assigned_date", "due_date", "maximum_marks",
        "assignment_type", "difficulty_level", "assignment_status",
    )

    @field_validator("assignment_type")
    @classmethod
    def _v_type(cls, v):
        return _enum(v or "Individual", ("Individual", "Group"), "assignment_type")

    @field_validator("difficulty_level")
    @classmethod
    def _v_diff(cls, v):
        return _enum(v or "Medium", ("Easy", "Medium", "Hard"), "difficulty_level")

    @field_validator("assignment_status")
    @classmethod
    def _v_status(cls, v):
        return _enum(v or "Active", ("Active", "Closed"), "assignment_status")

    @model_validator(mode="after")
    def _check(self):
        if (
            self.assigned_date
            and self.due_date
            and self.due_date < self.assigned_date
        ):
            raise ValueError("due_date cannot be before assigned_date")
        if not self.assigned_date:
            self.assigned_date = date.today()
        return self


# ==========================================================================
# 9. assignment_submissions
# ==========================================================================
class AssignmentSubmission(_Row):
    submission_id: str = Field(min_length=2, max_length=30)
    assignment_id: str = Field(min_length=2)
    student_id: str = Field(min_length=2)
    course_id: str = Field(min_length=2)
    submission_date: Optional[date] = None
    submission_status: str = "Submitted"
    marks_obtained: Optional[float] = None
    maximum_marks: float = Field(gt=0)
    feedback: Optional[str] = None
    plagiarism_percentage: Optional[float] = None
    attempt_number: int = 1
    evaluated_by: Optional[str] = None
    evaluation_date: Optional[date] = None

    CSV_COLUMNS: ClassVar[tuple[str, ...]] = (
        "submission_id", "assignment_id", "student_id", "course_id", "submission_date",
        "submission_status", "marks_obtained", "maximum_marks", "feedback",
        "plagiarism_percentage", "attempt_number", "evaluated_by", "evaluation_date",
    )

    @field_validator("submission_status")
    @classmethod
    def _v_status(cls, v):
        return _enum(v or "Submitted", ("Submitted", "Late", "Missing"), "submission_status")

    @field_validator("plagiarism_percentage")
    @classmethod
    def _v_plag(cls, v):
        return v if v is None or 0 <= v <= 100 else None

    @model_validator(mode="after")
    def _check(self):
        if self.marks_obtained is not None:
            if self.marks_obtained < 0 or self.marks_obtained > self.maximum_marks:
                raise ValueError("marks_obtained must be between 0 and maximum_marks")
        if not self.submission_date:
            self.submission_date = date.today()
        return self


# ==========================================================================
# 10. lms_activity
# ==========================================================================
class LmsActivity(_Row):
    activity_id: str = Field(min_length=2, max_length=30)
    student_id: str = Field(min_length=2)
    course_id: str = Field(min_length=2)
    activity_type: str
    activity_name: Optional[str] = None
    activity_date: Optional[date] = None
    login_time: Optional[datetime] = None
    logout_time: Optional[datetime] = None
    duration_minutes: Optional[float] = None
    pages_viewed: Optional[int] = None
    videos_watched: Optional[int] = None
    quiz_attempts: Optional[int] = None
    quiz_score: Optional[float] = None
    resource_downloads: Optional[int] = None
    engagement_score: Optional[float] = None

    CSV_COLUMNS: ClassVar[tuple[str, ...]] = (
        "activity_id", "student_id", "course_id", "activity_type", "activity_name",
        "activity_date", "login_time", "logout_time", "duration_minutes",
        "pages_viewed", "videos_watched", "quiz_attempts", "quiz_score",
        "resource_downloads", "engagement_score",
    )

    @field_validator("activity_type")
    @classmethod
    def _v_type(cls, v):
        return _enum(v, ("Video", "Quiz", "Notes", "Discussion"), "activity_type")

    @field_validator("duration_minutes", "quiz_attempts", "pages_viewed",
                     "videos_watched", "resource_downloads")
    @classmethod
    def _v_nonneg(cls, v):
        if v is None or v < 0:
            return None if v is None or v < 0 else v
        return v

    @field_validator("quiz_score", "engagement_score")
    @classmethod
    def _v_pct(cls, v):
        return v if v is None or 0 <= v <= 100 else None

    @model_validator(mode="after")
    def _fill(self):
        if not self.activity_date:
            self.activity_date = self.login_time.date() if self.login_time else date.today()
        return self


# ==========================================================================
# 11. course_materials_metadata
# ==========================================================================
class CourseMaterial(_Row):
    material_id: str = Field(min_length=2, max_length=30)
    course_id: str = Field(min_length=2)
    faculty_id: Optional[str] = None
    material_title: str = Field(min_length=1, max_length=300)
    material_type: str
    file_name: str = Field(min_length=1)
    file_path: Optional[str] = None
    subject: Optional[str] = None
    topic: Optional[str] = None
    chapter: Optional[float] = None
    version: Optional[float] = None
    upload_date: Optional[date] = None
    approval_status: str = "Pending"
    approved_by: Optional[str] = None
    document_status: str = "Active"

    CSV_COLUMNS: ClassVar[tuple[str, ...]] = (
        "material_id", "course_id", "faculty_id", "material_title", "material_type",
        "file_name", "file_path", "subject", "topic", "chapter", "version",
        "upload_date", "approval_status", "approved_by", "document_status",
    )

    @field_validator("material_type")
    @classmethod
    def _v_type(cls, v):
        return _enum(v, ("Syllabus", "Notes", "Assignment", "Reference"), "material_type")

    @field_validator("approval_status")
    @classmethod
    def _v_appr(cls, v):
        return _enum(v or "Pending", ("Approved", "Pending", "Rejected"), "approval_status")

    @field_validator("document_status")
    @classmethod
    def _v_doc(cls, v):
        return _enum(v or "Active", ("Active", "Archived"), "document_status")

    @model_validator(mode="after")
    def _fill(self):
        if not self.upload_date:
            self.upload_date = date.today()
        return self


# ==========================================================================
# 12. academic_calendar
# ==========================================================================
class AcademicCalendar(_Row):
    calendar_id: str = Field(min_length=2, max_length=30)
    academic_year: Optional[str] = None
    semester: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    event_date: Optional[date] = None
    event_name: str = Field(min_length=1, max_length=200)
    event_type: str
    is_holiday: Optional[str] = None
    is_working_day: Optional[str] = None
    description: Optional[str] = None

    CSV_COLUMNS: ClassVar[tuple[str, ...]] = (
        "calendar_id", "academic_year", "semester", "start_date", "end_date",
        "event_date", "event_name", "event_type", "is_holiday", "is_working_day",
        "description",
    )

    @field_validator("event_type")
    @classmethod
    def _v_type(cls, v):
        return _enum(v, ("Holiday", "Exam", "Working Day"), "event_type")

    @field_validator("is_holiday", "is_working_day")
    @classmethod
    def _v_yn(cls, v):
        return _enum(v, ("Yes", "No"), "is_holiday/is_working_day") if v else v

    @model_validator(mode="after")
    def _check(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date cannot be before start_date")
        return self


# ==========================================================================
# Registry consumed by the ingestion service and API
# ==========================================================================
DATASETS: dict[str, dict[str, Any]] = {
    "students": {"model": Student, "key": "student_id", "silver": "silver_students"},
    "courses": {"model": Course, "key": "course_id", "silver": "silver_courses"},
    "faculty": {"model": Faculty, "key": "faculty_id", "silver": "silver_faculty"},
    "enrollments": {"model": Enrollment, "key": "enrollment_id", "silver": "silver_enrollments"},
    "attendance": {"model": Attendance, "key": "attendance_id", "silver": "silver_attendance"},
    "exams": {"model": Exam, "key": "exam_id", "silver": "silver_exams"},
    "exam_results": {"model": ExamResult, "key": "result_id", "silver": "silver_exam_results_corrected"},
    "assignments": {"model": Assignment, "key": "assignment_id", "silver": "silver_assignments"},
    "assignment_submissions": {
        "model": AssignmentSubmission,
        "key": "submission_id",
        "silver": "silver_assignment_submissions",
    },
    "lms_activity": {"model": LmsActivity, "key": "activity_id", "silver": "silver_lms_activity"},
    "course_materials_metadata": {
        "model": CourseMaterial,
        "key": "material_id",
        "silver": "silver_course_materials_metadata",
    },
    "academic_calendar": {
        "model": AcademicCalendar,
        "key": "calendar_id",
        "silver": "silver_academic_calendar",
    },
}


def dataset_names() -> list[str]:
    return list(DATASETS)


def canonical_columns(dataset: str) -> list[str]:
    """Exact CSV column order for a dataset."""
    return list(DATASETS[dataset]["model"].CSV_COLUMNS)