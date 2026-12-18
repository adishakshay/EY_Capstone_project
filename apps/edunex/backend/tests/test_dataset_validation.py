"""Dataset-model validation tests — the rules that guard every write,
whether from a form or a CSV upload.

Run:  cd backend && pytest tests/test_dataset_validation.py -q
"""

import pytest
from pydantic import ValidationError

from app.schemas.datasets import DATASETS, dataset_names


def test_dataset_registry_complete():
    assert set(dataset_names()) == {
        "students", "courses", "faculty", "enrollments", "attendance", "exams",
        "exam_results", "assignments", "assignment_submissions", "lms_activity",
        "course_materials_metadata", "academic_calendar",
    }


def _model(dataset: str):
    return DATASETS[dataset]["model"]


# ---------------------------------------------------------------------- exams
def test_exam_passing_below_total():
    ok = _model("exams")(
        exam_id="EXM001", exam_name="Midterm", course_id="CRS001", faculty_id="FAC001",
        exam_type="Midterm", exam_date="2026-01-01", semester="Fall",
        maximum_marks=100, passing_marks=40, exam_duration_minutes=90,
        academic_year="2026", exam_status="Scheduled",
    )
    assert ok.passing_marks == 40
    with pytest.raises(ValidationError):
        _model("exams")(
            exam_id="EXM001", exam_name="Midterm", course_id="CRS001", faculty_id="FAC001",
            exam_type="Midterm", exam_date="2026-01-01", semester="Fall",
            maximum_marks=100, passing_marks=100, exam_duration_minutes=90,
            academic_year="2026", exam_status="Scheduled",
        )


def test_exam_maximum_must_be_positive():
    with pytest.raises(ValidationError):
        _model("exams")(
            exam_id="EXM001", exam_name="Midterm", course_id="CRS001", faculty_id="FAC001",
            exam_type="Midterm", exam_date="2026-01-01", semester="Fall",
            maximum_marks=0, passing_marks=None, exam_duration_minutes=90,
            academic_year="2026", exam_status="Scheduled",
        )


# --------------------------------------------------------------- exam results
def _result(marks=72, maximum=100, **kw):
    base = dict(
        result_id="RES001", exam_id="EXM001", student_id="STU001", course_id="CRS001",
        marks_obtained=marks, maximum_marks=maximum, faculty_id="FAC001", remarks="",
    )
    base.update(kw)
    return _model("exam_results")(**base)


def test_result_derives_percentage_grade_and_pass():
    r = _result(marks=72, maximum=100)
    assert r.percentage == 72.0
    assert r.grade == "B"  # 70 <= 72 < 85
    assert r.result_status == "Pass"


def test_result_grade_bands():
    assert _result(marks=90).grade == "A"
    assert _result(marks=60).grade == "C"
    assert _result(marks=45).grade == "D"
    assert _result(marks=35).grade == "F"
    assert _result(marks=35).result_status == "Fail"


def test_result_marks_bounds():
    with pytest.raises(ValidationError):
        _result(marks=-1)
    with pytest.raises(ValidationError):
        _result(marks=101, maximum=100)


# --------------------------------------------------------------- attendance
def _attendance(status="Present", **kw):
    base = dict(
        attendance_id="ATT001", student_id="STU001", course_id="CRS001", faculty_id="FAC001",
        class_date="2026-01-05", attendance_status=status, semester="Fall",
        academic_year="2026",
    )
    base.update(kw)
    return _model("attendance")(**base)


def test_attendance_valid_statuses():
    assert _attendance(status="Late").attendance_status == "Late"
    with pytest.raises(ValidationError):
        _attendance(status="Maybe")


# ---------------------------------------------------------------- assignments
def test_assignment_due_not_before_assigned():
    with pytest.raises(ValidationError):
        _model("assignments")(
            assignment_id="ASG001", assignment_name="HW1", course_id="CRS001",
            faculty_id="FAC001", assigned_date="2026-02-10", due_date="2026-02-01",
            maximum_marks=50, assignment_type="Individual",
            difficulty_level="Easy", assignment_status="Active",
        )


# -------------------------------------------------- assignment submissions
def _submission(marks=None, maximum=50, **kw):
    base = dict(
        submission_id="SUB001", assignment_id="ASG001", student_id="STU001",
        course_id="CRS001", submission_date="2026-02-09",
        submission_status="Submitted", marks_obtained=marks, maximum_marks=maximum,
    )
    base.update(kw)
    return _model("assignment_submissions")(**base)


def test_submission_marks_within_bounds():
    assert _submission(marks=40).marks_obtained == 40
    with pytest.raises(ValidationError):
        _submission(marks=60, maximum=50)


def test_submission_plagiarism_out_of_range_coerced():
    """Out-of-range plagiarism is silently dropped (None), not stored."""
    assert _submission(plagiarism_percentage=120).plagiarism_percentage is None
    assert _submission(plagiarism_percentage=12).plagiarism_percentage == 12


# ------------------------------------------------------------------- students
def _student(**kw):
    base = dict(
        student_id="STU900", first_name="Test", last_name="Student",
        email="t@example.edu", gender="Other", date_of_birth="2005-01-01",
        department_id="computer_science", department_name="Computer Science",
        year_of_study=1, admission_date="2026-01-01", student_status="Active",
    )
    base.update(kw)
    return _model("students")(**base)


def test_student_id_length_bounds():
    with pytest.raises(ValidationError):
        _student(student_id="X" * 25)


def test_student_year_of_study_bounds():
    with pytest.raises(ValidationError):
        _student(year_of_study=9)


# ------------------------------------------------------------------ calendar
def test_calendar_event_round_trip():
    cal = _model("academic_calendar")(
        calendar_id="CAL001", academic_year="2026", semester="Fall",
        event_date="2026-10-05", event_name="Midterms", event_type="Exam",
        is_holiday="No", is_working_day="Yes", description="",
    )
    assert cal.event_name == "Midterms"
