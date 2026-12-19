"""Faculty/student-scoped academic analytics for the AI Assistants.

Every public function takes the caller's student_id or faculty_id — which
the orchestrator has already resolved from the JWT — and runs one or more
parameterized SQL queries against the ACTUAL Unity Catalog silver tables
(inspected via information_schema; no assumed schema).

Why NOT Databricks Genie for these assistants: the workspace Genie space is
served through a single shared app service principal over workspace-wide
tables with NO row-level faculty/student isolation. Exposing its
conversations to end users would let a faculty member ask for any
student's records — post-query filtering is provably insufficient. Per the
security requirement, this backend-controlled analytics service is the
secured equivalent: authorization is enforced in the WHERE clause of every
query (identity-scoped, parameterized, injection-safe), before any data
leaves Databricks. A dedicated Genie space over row-filtered secure views
could replace it later without changing this module's interface.

Attendance is computed from attendance_status (Present/Late count as
attended; Absent/Excused do not; *_conflict duplicate rows are excluded)
because the raw attendance_percentage column is synthetic and uncorrelated
with the actual statuses. All target math runs HERE in backend code —
never in the LLM.
"""

from __future__ import annotations

import logging
import math
import os
import re

from app.core import db
from app.core.config import get_settings

log = logging.getLogger("edunex.assistant.analytics")

ATTENDED_STATUSES = "'Present', 'Late'"
VALID_STATUSES = "'Present', 'Late', 'Absent', 'Excused'"
WEAK_SUBJECT_THRESHOLD = float(os.environ.get("EDUNEX_WEAK_SUBJECT_THRESHOLD", "50"))
RISK_EXAM_THRESHOLD = float(os.environ.get("EDUNEX_RISK_EXAM_THRESHOLD", "40"))


def _fq() -> str:
    s = get_settings()
    return f"{s.catalog}.{s.schema}"


def _target() -> float:
    return get_settings().attendance_target


def _rows(sql: str, params: tuple | list) -> list:
    """Run one parameterized query; rows as dicts with explicit aliases."""
    raw = db.execute(sql, params)
    if not raw:
        return []
    keys = re.findall(r"(?:AS|as)\s+(\w+)", sql)
    if len(keys) != len(raw[0]):
        keys = [f"c{i}" for i in range(len(raw[0]))]
    out = []
    for row in raw:
        out.append({k: (str(v) if v is not None else None) for k, v in zip(keys, row)})
    return out


def _num(v):
    try:
        return round(float(v), 2)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- target math
def classes_needed(attended: int, total: int, target: float):
    """Minimum consecutive FUTURE classes to attend so that
    (attended + x) / (total + x) >= target/100. None when no classes yet.
    Computed exactly here — never by the LLM."""
    if total <= 0:
        return None
    if 100.0 * attended / total >= target:
        return 0
    x = (target * total - 100.0 * attended) / (100.0 - target)
    return math.ceil(x)


def max_missable(attended: int, total: int, target: float):
    """Maximum future classes that can be missed while still holding
    attended / (total + m) >= target/100."""
    if total <= 0:
        return None
    m = (100.0 * attended / target) - total
    return max(0, math.floor(m))


def sanitize(data, _depth: int = 0):
    """Deep-cap a data snapshot for API responses: lists trimmed to 100
    entries, long strings truncated — Gemini already saw the full block."""
    if _depth > 8:
        return None
    if isinstance(data, dict):
        return {str(k)[:80]: sanitize(v, _depth + 1) for k, v in data.items()}
    if isinstance(data, (list, tuple)):
        return [sanitize(v, _depth + 1) for v in list(data)[:100]]
    if isinstance(data, str):
        return data[:500]
    return data


# =========================================================== student analytics

def _student_attendance_per_course(student_id: str) -> list:
    sql = (
        f"SELECT course_id AS course_id, "
        f"SUM(CASE WHEN attendance_status IN ({ATTENDED_STATUSES}) THEN 1 ELSE 0 END) AS attended, "
        "COUNT(*) AS total_classes "
        f"FROM {_fq()}.silver_attendance "
        f"WHERE upper(student_id) = upper(?) AND attendance_status IN ({VALID_STATUSES}) "
        "GROUP BY course_id ORDER BY course_id"
    )
    out = []
    for r in _rows(sql, (student_id,)):
        attended = int(float(r["attended"] or 0))
        total = int(float(r["total_classes"] or 0))
        out.append({
            "course_id": r["course_id"],
            "attended": attended,
            "total_classes": total,
            "percentage": _num(100.0 * attended / total) if total else None,
        })
    return out


def attendance_summary(student_id: str) -> dict:
    per_course = _student_attendance_per_course(student_id)
    attended = sum(c["attended"] for c in per_course)
    total = sum(c["total_classes"] for c in per_course)
    target = _target()
    pct = _num(100.0 * attended / total) if total else None
    return {
        "student_id": student_id,
        "scope": "own records only",
        "attendance_target_percentage": target,
        "calculation": "(Present + Late) / (Present + Late + Absent + Excused), conflict rows excluded",
        "overall": {
            "attended": attended,
            "total_classes": total,
            "percentage": pct,
            "meets_target": (pct is not None and pct >= target),
            "classes_needed_to_reach_target": classes_needed(attended, total, target),
            "max_classes_can_miss": max_missable(attended, total, target),
        },
        "per_course": per_course,
    }


def performance_summary(student_id: str) -> dict:
    fq = _fq()
    exam_rows = _rows(
        f"SELECT e.exam_name AS exam_name, e.exam_type AS exam_type, "
        f"e.semester AS semester, e.exam_date AS exam_date, "
        f"er.course_id AS course_id, er.marks_obtained AS marks_obtained, "
        f"er.maximum_marks AS maximum_marks, er.percentage AS percentage, "
        f"er.grade AS grade, er.result_status AS result_status, "
        f"er.evaluation_date AS evaluation_date "
        f"FROM {fq}.silver_exam_results er JOIN {fq}.silver_exams e "
        "ON er.exam_id = e.exam_id WHERE upper(er.student_id) = upper(?) "
        "ORDER BY er.evaluation_date",
        (student_id,),
    )
    by_course = {}
    by_semester = {}
    for r in exam_rows:
        pct = _num(r["percentage"])
        if pct is None and r["marks_obtained"] and r["maximum_marks"]:
            try:
                pct = _num(100.0 * float(r["marks_obtained"]) / float(r["maximum_marks"]))
                r["percentage"] = pct
            except (TypeError, ValueError, ZeroDivisionError):
                pct = None
        if pct is not None and r["course_id"]:
            by_course.setdefault(r["course_id"], []).append(pct)
            by_semester.setdefault(r["semester"] or "unknown", []).append(pct)
    course_avg = {c: _num(sum(v) / len(v)) for c, v in by_course.items()}
    semester_avg = {s: _num(sum(v) / len(v)) for s, v in by_semester.items()}
    weak = sorted([c for c, a in course_avg.items() if a is not None and a < WEAK_SUBJECT_THRESHOLD])
    strong = sorted(
        [c for c, a in course_avg.items() if a is not None and a >= WEAK_SUBJECT_THRESHOLD],
        key=lambda c: course_avg[c], reverse=True,
    )
    return {
        "student_id": student_id,
        "scope": "own records only",
        "exam_results": exam_rows,
        "course_averages": course_avg,
        "semester_averages": semester_avg,
        "weak_subjects_below_threshold": {
            "threshold_percentage": WEAK_SUBJECT_THRESHOLD,
            "courses": weak,
        },
        "strongest_subjects": strong,
        "pending_assignments": student_pending_assignments(student_id),
        "upcoming_exams": upcoming_exams(student_id),
    }


def student_pending_assignments(student_id: str) -> dict:
    fq = _fq()
    rows = _rows(
        f"SELECT a.assignment_id AS assignment_id, a.assignment_name AS assignment_name, "
        f"a.course_id AS course_id, a.due_date AS due_date, "
        f"a.assignment_status AS assignment_status "
        f"FROM {fq}.silver_assignments a "
        f"JOIN {fq}.silver_enrollments en ON upper(en.course_id) = upper(a.course_id) "
        "AND upper(en.student_id) = upper(?) "
        "AND en.enrollment_status IN ('Enrolled', 'Completed') "
        f"LEFT JOIN {fq}.silver_assignment_submissions s "
        "ON upper(s.assignment_id) = upper(a.assignment_id) AND upper(s.student_id) = upper(?) "
        "WHERE s.submission_id IS NULL OR upper(s.submission_status) = 'MISSING' "
        "ORDER BY a.due_date",
        (student_id, student_id),
    )
    return {
        "student_id": student_id,
        "count": len(rows),
        "pending": rows,
    }


def upcoming_exams(student_id: str) -> list:
    fq = _fq()
    return _rows(
        f"SELECT e.exam_name AS exam_name, e.exam_type AS exam_type, "
        f"e.course_id AS course_id, e.exam_date AS exam_date "
        f"FROM {fq}.silver_exams e "
        f"JOIN {fq}.silver_enrollments en ON upper(en.course_id) = upper(e.course_id) "
        "AND upper(en.student_id) = upper(?) "
        "AND en.enrollment_status IN ('Enrolled', 'Completed') "
        "WHERE upper(e.exam_status) = 'SCHEDULED' AND e.exam_date >= current_date() "
        "ORDER BY e.exam_date",
        (student_id,),
    )


def _enrollments(student_id: str) -> list:
    fq = _fq()
    return _rows(
        f"SELECT en.course_id AS course_id, c.course_name AS course_name, "
        f"en.semester AS semester, en.academic_year AS academic_year, "
        f"en.enrollment_status AS enrollment_status, "
        f"en.completion_percentage AS completion_percentage, "
        f"en.final_grade AS final_grade "
        f"FROM {fq}.silver_enrollments en LEFT JOIN {fq}.silver_courses c "
        "ON upper(c.course_id) = upper(en.course_id) "
        "WHERE upper(en.student_id) = upper(?) "
        "ORDER BY en.academic_year, en.semester",
        (student_id,),
    )


def full_snapshot(student_id: str) -> dict:
    """Everything the student is authorized to see about themselves.
    Data sent to Gemini is minimised: IDs and figures only — no names,
    emails or phone numbers are included."""
    att = attendance_summary(student_id)
    perf = performance_summary(student_id)
    fq = _fq()
    calendar = _rows(
        f"SELECT event_name AS event_name, event_type AS event_type, "
        f"event_date AS event_date, description AS description "
        f"FROM {fq}.silver_academic_calendar WHERE event_date >= current_date() "
        "ORDER BY event_date LIMIT 10",
        (),
    )
    risk = []
    if att["overall"]["percentage"] is not None and att["overall"]["percentage"] < _target():
        risk.append(
            f"overall attendance {att['overall']['percentage']}% is below the {_target()}% target"
        )
    for c, a in perf["course_averages"].items():
        if a is not None and a < RISK_EXAM_THRESHOLD:
            risk.append(f"average {a}% in {c} is below {RISK_EXAM_THRESHOLD}%")
    pending_count = perf["pending_assignments"]["count"]
    if pending_count:
        risk.append(f"{pending_count} pending assignment(s)")
    return {
        "student_id": student_id,
        "scope": "own records only",
        "enrollments": _enrollments(student_id),
        "attendance": att,
        "performance": perf,
        "upcoming_calendar_events": calendar,
        "risk_indicators": {
            "note": "indicators computed from the student's own records; they are flags, not predictions",
            "flags": risk,
        },
    }


# =========================================================== faculty analytics

def taught_courses(faculty_id: str) -> list:
    fq = _fq()
    return _rows(
        f"SELECT en.course_id AS course_id, c.course_name AS course_name, "
        f"COUNT(DISTINCT en.student_id) AS students "
        f"FROM {fq}.silver_enrollments en LEFT JOIN {fq}.silver_courses c "
        "ON upper(c.course_id) = upper(en.course_id) "
        "WHERE upper(en.faculty_id) = upper(?) "
        "AND en.enrollment_status IN ('Enrolled', 'Completed') "
        "GROUP BY en.course_id, c.course_name ORDER BY en.course_id",
        (faculty_id,),
    )


def _course_scope_guard(faculty_id: str, course_id: str | None) -> None:
    """Verify the faculty member teaches the requested course (403 otherwise)."""
    if not course_id:
        return
    from fastapi import HTTPException

    if not any(c["course_id"] and c["course_id"].upper() == course_id.upper()
               for c in taught_courses(faculty_id)):
        raise HTTPException(
            status_code=403, detail="You do not teach this course."
        )


def _faculty_student_attendance(faculty_id: str) -> list:
    fq = _fq()
    return _rows(
        f"SELECT a.course_id AS course_id, a.student_id AS student_id, "
        f"SUM(CASE WHEN a.attendance_status IN ({ATTENDED_STATUSES}) THEN 1 ELSE 0 END) AS attended, "
        "COUNT(*) AS total_classes "
        f"FROM {fq}.silver_attendance a "
        "WHERE upper(a.faculty_id) = upper(?) "
        f"AND a.attendance_status IN ({VALID_STATUSES}) "
        "GROUP BY a.course_id, a.student_id",
        (faculty_id,),
    )


def _faculty_student_exams(faculty_id: str) -> list:
    fq = _fq()
    return _rows(
        f"SELECT er.course_id AS course_id, er.student_id AS student_id, "
        f"AVG(er.percentage) AS avg_percentage, COUNT(*) AS exams_taken "
        f"FROM {fq}.silver_exam_results er "
        "WHERE upper(er.faculty_id) = upper(?) "
        "GROUP BY er.course_id, er.student_id",
        (faculty_id,),
    )


def class_attendance(faculty_id: str, course_id: str | None = None) -> dict:
    _course_scope_guard(faculty_id, course_id)
    rows = _faculty_student_attendance(faculty_id)
    if course_id:
        rows = [r for r in rows if r["course_id"] and r["course_id"].upper() == course_id.upper()]
    target = _target()
    per_course = {}
    low_students = []
    for r in rows:
        attended = int(float(r["attended"] or 0))
        total = int(float(r["total_classes"] or 0))
        pct = _num(100.0 * attended / total) if total else None
        cid = r["course_id"] or "unknown"
        agg = per_course.setdefault(cid, {"attended": 0, "total_classes": 0})
        agg["attended"] += attended
        agg["total_classes"] += total
        if pct is not None and pct < target:
            low_students.append({
                "course_id": cid,
                "student_id": r["student_id"],
                "percentage": pct,
                "attended": attended,
                "total_classes": total,
            })
    per_course_out = {
        c: {
            "attended": v["attended"],
            "total_classes": v["total_classes"],
            "percentage": _num(100.0 * v["attended"] / v["total_classes"]) if v["total_classes"] else None,
        }
        for c, v in per_course.items()
    }
    return {
        "faculty_id": faculty_id,
        "scope": "courses this faculty member teaches",
        "attendance_target_percentage": target,
        "calculation": "(Present + Late) / (Present + Late + Absent + Excused), conflict rows excluded",
        "per_course": per_course_out,
        "students_below_target": {
            "threshold_percentage": target,
            "students": low_students,
        },
    }


def class_performance(faculty_id: str, course_id: str | None = None) -> dict:
    _course_scope_guard(faculty_id, course_id)
    fq = _fq()
    rows = _faculty_student_exams(faculty_id)
    if course_id:
        rows = [r for r in rows if r["course_id"] and r["course_id"].upper() == course_id.upper()]
    by_course = {}
    for r in rows:
        avg = _num(r["avg_percentage"])
        if avg is None:
            continue
        by_course.setdefault(r["course_id"] or "unknown", []).append(
            {"student_id": r["student_id"], "avg_percentage": avg,
             "exams_taken": int(float(r["exams_taken"] or 0))}
        )
    course_out = {}
    for cid, students in by_course.items():
        avgs = [s["avg_percentage"] for s in students]
        ranked = sorted(students, key=lambda s: s["avg_percentage"], reverse=True)
        course_out[cid] = {
            "class_average": _num(sum(avgs) / len(avgs)),
            "students_assessed": len(students),
            "top_performers": ranked[:5],
            "lowest_performers": ranked[-5:],
            "below_threshold": {
                "threshold_percentage": WEAK_SUBJECT_THRESHOLD,
                "students": [s for s in students if s["avg_percentage"] < WEAK_SUBJECT_THRESHOLD],
            },
        }
    semester_trend = _rows(
        f"SELECT e.semester AS semester, AVG(er.percentage) AS avg_percentage "
        f"FROM {fq}.silver_exam_results er JOIN {fq}.silver_exams e ON er.exam_id = e.exam_id "
        "WHERE upper(er.faculty_id) = upper(?) GROUP BY e.semester ORDER BY e.semester",
        (faculty_id,),
    )
    return {
        "faculty_id": faculty_id,
        "scope": "courses this faculty member teaches",
        "per_course": course_out,
        "semester_trend": semester_trend,
    }


def at_risk_students(faculty_id: str, course_id: str | None = None) -> dict:
    """Attendance + performance indicators, faculty-scoped. Indicators are
    flags computed in backend code — never presented as failure predictions."""
    _course_scope_guard(faculty_id, course_id)
    target = _target()
    att_rows = _faculty_student_attendance(faculty_id)
    exam_rows = _faculty_student_exams(faculty_id)
    if course_id:
        cu = course_id.upper()
        att_rows = [r for r in att_rows if r["course_id"] and r["course_id"].upper() == cu]
        exam_rows = [r for r in exam_rows if r["course_id"] and r["course_id"].upper() == cu]
    flags = {}
    for r in att_rows:
        total = int(float(r["total_classes"] or 0))
        if not total:
            continue
        pct = _num(100.0 * int(float(r["attended"] or 0)) / total)
        if pct < target:
            key = (r["course_id"], r["student_id"])
            flags.setdefault(key, {})["attendance_percentage"] = pct
    for r in exam_rows:
        avg = _num(r["avg_percentage"])
        if avg is not None and avg < RISK_EXAM_THRESHOLD:
            key = (r["course_id"], r["student_id"])
            flags.setdefault(key, {})["avg_exam_percentage"] = avg
    students = [
        {"course_id": k[0], "student_id": k[1], **v}
        for k, v in sorted(flags.items())
    ]
    return {
        "faculty_id": faculty_id,
        "scope": "courses this faculty member teaches",
        "thresholds": {
            "attendance_below": target,
            "exam_average_below": RISK_EXAM_THRESHOLD,
        },
        "note": "indicators computed from attendance and exam averages; low attendance alone does not prove a student will fail",
        "students_flagged": students,
        "count": len(students),
    }


def class_assignments(faculty_id: str, course_id: str | None = None) -> dict:
    _course_scope_guard(faculty_id, course_id)
    fq = _fq()
    sql = (
        f"SELECT a.assignment_id AS assignment_id, a.assignment_name AS assignment_name, "
        f"a.course_id AS course_id, a.due_date AS due_date, "
        f"a.assignment_status AS assignment_status, "
        f"COUNT(DISTINCT en.student_id) AS assigned_students, "
        f"SUM(CASE WHEN s.submission_id IS NOT NULL AND upper(s.submission_status) <> 'MISSING' "
        "THEN 1 ELSE 0 END) AS submitted_count "
        f"FROM {fq}.silver_assignments a "
        f"JOIN {fq}.silver_enrollments en ON upper(en.course_id) = upper(a.course_id) "
        "AND upper(en.faculty_id) = upper(?) "
        "AND en.enrollment_status IN ('Enrolled', 'Completed') "
        f"LEFT JOIN {fq}.silver_assignment_submissions s "
        "ON upper(s.assignment_id) = upper(a.assignment_id) "
        "AND upper(s.student_id) = upper(en.student_id) "
        "WHERE upper(a.faculty_id) = upper(?) "
        "GROUP BY a.assignment_id, a.assignment_name, a.course_id, a.due_date, a.assignment_status "
        "ORDER BY a.due_date"
    )
    rows = _rows(sql, (faculty_id, faculty_id))
    if course_id:
        rows = [r for r in rows if r["course_id"] and r["course_id"].upper() == course_id.upper()]
    for r in rows:
        assigned = int(float(r["assigned_students"] or 0))
        submitted = int(float(r["submitted_count"] or 0))
        r["assigned_students"] = assigned
        r["submitted_count"] = submitted
        r["missing_count"] = assigned - submitted
        r["submission_rate"] = _num(100.0 * submitted / assigned) if assigned else None
    return {
        "faculty_id": faculty_id,
        "scope": "assignments in courses this faculty member teaches",
        "assignments": rows,
        "count": len(rows),
    }


def subject_comparison(faculty_id: str) -> dict:
    att = class_attendance(faculty_id)["per_course"]
    perf = class_performance(faculty_id)["per_course"]
    courses = taught_courses(faculty_id)
    rows = []
    for c in courses:
        cid = c["course_id"]
        rows.append({
            "course_id": cid,
            "course_name": c["course_name"],
            "students": int(float(c["students"] or 0)),
            "avg_attendance_percentage": att.get(cid, {}).get("percentage"),
            "avg_exam_percentage": perf.get(cid, {}).get("class_average"),
            "below_threshold_students": perf.get(cid, {}).get("below_threshold", {}).get("students", []),
        })
    return {
        "faculty_id": faculty_id,
        "scope": "courses this faculty member teaches",
        "comparison": rows,
    }


def class_snapshot(faculty_id: str, course_id: str | None = None) -> dict:
    """Combined faculty-scoped snapshot for general questions, reports and
    teaching recommendations. Students are referred to by ID only."""
    _course_scope_guard(faculty_id, course_id)
    return {
        "faculty_id": faculty_id,
        "scope": "courses this faculty member teaches",
        "courses_taught": taught_courses(faculty_id),
        "attendance": class_attendance(faculty_id, course_id),
        "performance": class_performance(faculty_id, course_id),
        "at_risk_students": at_risk_students(faculty_id, course_id),
        "assignments": class_assignments(faculty_id, course_id),
    }


