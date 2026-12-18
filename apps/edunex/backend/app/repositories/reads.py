"""Read repositories over the EXISTING silver and gold tables.

Lists/detail pages read silver (current, cleaned state); dashboards and
analytics read gold. All SQL is built from fixed, allowlisted table/column
identifiers — user input only ever enters as bound parameters (?). Row-level
security: STUDENT is hard-scoped to their student_id, FACULTY to their
faculty_id's courses.
"""

from __future__ import annotations

import math
from typing import Any

from app.core import db
from app.core.security import CurrentUser

C = "smart_education"
S = "education"


def rows_as_dicts(columns: list[str], rows: list[tuple]) -> list[dict]:
    out = []
    for r in rows:
        d = {}
        for k, v in zip(columns, r):
            if isinstance(v, bool) or v is None or isinstance(v, (int, float, str)):
                d[k] = v
            else:
                d[k] = str(v)  # dates/timestamps -> ISO strings for JSON
        out.append(d)
    return out


def query(
    sql: str,
    params: tuple | list,
    columns: list[str],
    page: int | None = None,
    page_size: int | None = None,
) -> dict:
    """Run a SELECT with optional pagination envelope."""
    rows = db.execute(sql, params)
    total = len(rows)
    if page is not None and page_size:
        start = max(0, (page - 1) * page_size)
        rows = rows[start : start + page_size]
    return {
        "rows": rows_as_dicts(columns, rows),
        "total": total,
        "page": page or 1,
        "page_size": page_size or total,
        "pages": math.ceil(total / page_size) if page_size else 1,
    }


# ==========================================================================
# Generic list readers (silver layer)
# ==========================================================================
_LIST_SPECS: dict[str, dict[str, Any]] = {
    "students": {
        "table": f"{C}.{S}.silver_students",
        "columns": [
            "student_id", "first_name", "last_name", "full_name", "email", "gender",
            "date_of_birth", "phone_number", "department_id", "department_name",
            "year_of_study", "admission_date", "student_status", "city", "created_at",
        ],
        "key": "student_id",
        "search": ["student_id", "full_name", "email", "city", "department_name"],
        "filters": {
            "department": "department_name",
            "status": "student_status",
            "year": "year_of_study",
            "search": "__search__",
        },
    },
    "courses": {
        "table": f"{C}.{S}.silver_courses",
        "columns": [
            "course_id", "course_name", "course_code", "department_id", "course_category",
            "credits", "semester", "duration_weeks", "total_classes", "total_marks",
            "passing_marks", "course_level", "course_status", "created_at",
        ],
        "key": "course_id",
        "search": ["course_id", "course_name", "course_code"],
        "filters": {"department": "department_id", "status": "course_status", "search": "__search__"},
    },
    "faculty": {
        "table": f"{C}.{S}.silver_faculty",
        "columns": [
            "faculty_id", "faculty_name", "email", "phone_number", "department_id",
            "department_name", "designation", "specialization", "joining_date",
            "employment_status", "experience_years",
        ],
        "key": "faculty_id",
        "search": ["faculty_id", "faculty_name", "email", "department_name"],
        "filters": {"department": "department_id", "status": "employment_status", "search": "__search__"},
    },
    "enrollments": {
        "table": f"{C}.{S}.silver_enrollments",
        "columns": [
            "enrollment_id", "student_id", "course_id", "faculty_id", "semester",
            "academic_year", "enrollment_date", "enrollment_status",
            "completion_percentage", "final_grade", "completion_date", "created_at",
        ],
        "key": "enrollment_id",
        "search": ["enrollment_id", "student_id", "course_id"],
        "filters": {
            "student_id": "student_id", "course_id": "course_id",
            "semester": "semester", "academic_year": "academic_year",
            "status": "enrollment_status", "search": "__search__",
        },
    },
    "exams": {
        "table": f"{C}.{S}.silver_exams",
        "columns": [
            "exam_id", "exam_name", "course_id", "faculty_id", "exam_type", "exam_date",
            "semester", "maximum_marks", "passing_marks", "exam_duration_minutes",
            "academic_year", "exam_status",
        ],
        "key": "exam_id",
        "search": ["exam_id", "exam_name", "course_id"],
        "filters": {
            "course_id": "course_id", "faculty_id": "faculty_id",
            "semester": "semester", "status": "exam_status", "search": "__search__",
        },
    },
    "exam_results": {
        "table": f"{C}.{S}.silver_exam_results_corrected",
        "columns": [
            "result_id", "exam_id", "student_id", "course_id", "marks_obtained",
            "maximum_marks", "percentage", "grade", "result_status", "attempt_number",
            "evaluation_date", "faculty_id", "remarks",
        ],
        "key": "result_id",
        "search": ["result_id", "exam_id", "student_id", "course_id"],
        "filters": {
            "student_id": "student_id", "course_id": "course_id", "exam_id": "exam_id",
            "grade": "grade", "search": "__search__",
        },
    },
    "assignments": {
        "table": f"{C}.{S}.silver_assignments",
        "columns": [
            "assignment_id", "assignment_name", "course_id", "faculty_id",
            "assignment_description", "assigned_date", "due_date", "maximum_marks",
            "assignment_type", "difficulty_level", "assignment_status",
        ],
        "key": "assignment_id",
        "search": ["assignment_id", "assignment_name", "course_id"],
        "filters": {
            "course_id": "course_id", "faculty_id": "faculty_id",
            "status": "assignment_status", "search": "__search__",
        },
    },
    "assignment_submissions": {
        "table": f"{C}.{S}.silver_assignment_submissions",
        "columns": [
            "submission_id", "assignment_id", "student_id", "course_id", "submission_date",
            "submission_status", "marks_obtained", "maximum_marks", "feedback",
            "plagiarism_percentage", "attempt_number", "evaluated_by", "evaluation_date",
        ],
        "key": "submission_id",
        "search": ["submission_id", "assignment_id", "student_id", "course_id"],
        "filters": {
            "student_id": "student_id", "course_id": "course_id",
            "assignment_id": "assignment_id", "status": "submission_status",
            "search": "__search__",
        },
    },
    "attendance": {
        "table": f"{C}.{S}.silver_attendance",
        "columns": [
            "attendance_id", "student_id", "course_id", "faculty_id", "class_date",
            "class_start_time", "class_end_time", "attendance_status",
            "total_class_duration", "attended_duration", "attendance_percentage",
            "semester", "academic_year", "recorded_at",
        ],
        "key": "attendance_id",
        "search": ["attendance_id", "student_id", "course_id"],
        "filters": {
            "student_id": "student_id", "course_id": "course_id",
            "faculty_id": "faculty_id", "class_date": "class_date",
            "status": "attendance_status", "search": "__search__",
        },
    },
    "lms_activity": {
        "table": f"{C}.{S}.silver_lms_activity",
        "columns": [
            "activity_id", "student_id", "course_id", "activity_type", "activity_name",
            "activity_date", "login_time", "logout_time", "duration_minutes",
            "pages_viewed", "videos_watched", "quiz_attempts", "quiz_score",
            "resource_downloads", "engagement_score",
        ],
        "key": "activity_id",
        "search": ["activity_id", "student_id", "course_id", "activity_name"],
        "filters": {
            "student_id": "student_id", "course_id": "course_id",
            "activity_type": "activity_type", "search": "__search__",
        },
    },
    "course_materials_metadata": {
        "table": f"{C}.{S}.silver_course_materials_metadata",
        "columns": [
            "material_id", "course_id", "faculty_id", "material_title", "material_type",
            "file_name", "file_path", "subject", "topic", "chapter", "version",
            "upload_date", "approval_status", "approved_by", "document_status",
        ],
        "key": "material_id",
        "search": ["material_id", "material_title", "file_name", "subject", "topic"],
        "filters": {
            "course_id": "course_id", "material_type": "material_type",
            "approval_status": "approval_status", "search": "__search__",
        },
    },
    "academic_calendar": {
        "table": f"{C}.{S}.silver_academic_calendar",
        "columns": [
            "calendar_id", "academic_year", "semester", "start_date", "end_date",
            "event_date", "event_name", "event_type", "is_holiday", "is_working_day",
            "description",
        ],
        "key": "calendar_id",
        "search": ["event_name", "description"],
        "filters": {
            "academic_year": "academic_year", "semester": "semester",
            "event_type": "event_type", "search": "__search__",
        },
    },
}


def list_dataset(
    dataset: str,
    filters: dict[str, str] | None = None,
    page: int = 1,
    page_size: int = 25,
    user: CurrentUser | None = None,
) -> dict:
    """Paginated, filtered list over a silver table with role scoping."""
    spec = _LIST_SPECS[dataset]
    cols = spec["columns"]
    where: list[str] = []
    params: list[Any] = []

    filters = {k: v for k, v in (filters or {}).items() if v not in (None, "", "all")}
    for name, value in filters.items():
        col = spec["filters"].get(name)
        if col is None or value is None or value == "":
            continue
        if col == "__search__":
            like = " OR ".join(f"lower({c}) LIKE ?" for c in spec["search"])
            where.append(f"({like})")
            params.extend(f"%{str(value).lower()}%" for _ in spec["search"])
        else:
            where.append(f"{col} = ?")
            params.append(value)

    # Row-level security: STUDENT sees only their own rows; FACULTY only rows
    # linked to their faculty_id where such a column exists.
    if user is not None:
        if user.role == "STUDENT" and user.student_id and "student_id" in cols:
            where.append("student_id = ?")
            params.append(user.student_id)
        if user.role == "STUDENT" and dataset == "course_materials_metadata":
            # Students only see approved materials.
            where.append("upper(approval_status) = 'APPROVED'")
        if user.role == "FACULTY" and user.faculty_id and "faculty_id" in cols:
            where.append("faculty_id = ?")
            params.append(user.faculty_id)

    sql = f"SELECT {', '.join(cols)} FROM {spec['table']}"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += f" ORDER BY {spec['key']} ASC"
    return query(sql, tuple(params), cols, page=page, page_size=page_size)


def get_record(dataset: str, key: str) -> dict | None:
    spec = _LIST_SPECS[dataset]
    rows = db.execute(
        f"SELECT {', '.join(spec['columns'])} FROM {spec['table']} "
        f"WHERE upper({spec['key']}) = upper(?)",
        (key,),
    )
    return rows_as_dicts(spec["columns"], rows)[0] if rows else None


# ==========================================================================
# Student profile (360-degree view)
# ==========================================================================
def student_profile(student_id: str) -> dict | None:
    student = get_record("students", student_id)
    if student is None:
        return None

    def run(sql: str, params: tuple, columns: list[str]) -> list[dict]:
        return rows_as_dicts(columns, db.execute(sql, params))

    profile = {"student": student}
    profile["enrollments"] = run(
        "SELECT enrollment_id, course_id, faculty_id, semester, academic_year, "
        "enrollment_status, completion_percentage, final_grade, completion_date "
        f"FROM {C}.{S}.silver_enrollments WHERE upper(student_id) = upper(?) "
        "ORDER BY enrollment_date DESC",
        (student_id,),
        ["enrollment_id", "course_id", "faculty_id", "semester", "academic_year",
         "enrollment_status", "completion_percentage", "final_grade", "completion_date"],
    )
    profile["attendance"] = run(
        "SELECT course_id, COUNT(*) classes_recorded, "
        "ROUND(AVG(attendance_percentage), 1) average_attendance_percentage, "
        "SUM(CASE WHEN attendance_status = 'Absent' THEN 1 ELSE 0 END) absent_classes "
        f"FROM {C}.{S}.silver_attendance WHERE upper(student_id) = upper(?) "
        "GROUP BY course_id ORDER BY course_id",
        (student_id,),
        ["course_id", "classes_recorded", "average_attendance_percentage", "absent_classes"],
    )
    profile["exam_results"] = run(
        "SELECT result_id, exam_id, course_id, marks_obtained, maximum_marks, "
        "percentage, grade, result_status, evaluation_date "
        f"FROM {C}.{S}.silver_exam_results_corrected WHERE upper(student_id) = upper(?) "
        "ORDER BY evaluation_date DESC",
        (student_id,),
        ["result_id", "exam_id", "course_id", "marks_obtained", "maximum_marks",
         "percentage", "grade", "result_status", "evaluation_date"],
    )
    profile["submissions"] = run(
        "SELECT submission_id, assignment_id, course_id, submission_status, "
        "marks_obtained, maximum_marks, feedback, evaluation_date "
        f"FROM {C}.{S}.silver_assignment_submissions WHERE upper(student_id) = upper(?) "
        "ORDER BY submission_date DESC",
        (student_id,),
        ["submission_id", "assignment_id", "course_id", "submission_status",
         "marks_obtained", "maximum_marks", "feedback", "evaluation_date"],
    )

    # Gold-layer rollups
    gold = db.execute(
        f"SELECT p.avg_course_completion, p.avg_attendance, p.avg_engagement, "
        f"d.risk_level, e.exam_avg, e.exams_taken, e.assignment_avg, "
        f"g.activities, g.total_learning_minutes, g.average_engagement_score "
        f"FROM {C}.{S}.gold_student_progress p "
        f"LEFT JOIN {C}.{S}.gold_dropout_risk_features d ON p.student_id = d.student_id "
        f"LEFT JOIN {C}.{S}.gold_student_performance e ON p.student_id = e.student_id "
        f"LEFT JOIN {C}.{S}.gold_student_engagement g ON p.student_id = g.student_id "
        "WHERE upper(p.student_id) = upper(?)",
        (student_id,),
    )
    gold_cols = [
        "avg_course_completion", "avg_attendance", "avg_engagement", "risk_level",
        "exam_avg", "exams_taken", "assignment_avg", "activities",
        "total_learning_minutes", "average_engagement_score",
    ]
    profile["gold"] = rows_as_dicts(gold_cols, gold)[0] if gold else {}
    return profile


# ==========================================================================
# Dashboard (gold-driven, never hardcoded)
# ==========================================================================
def dashboard_summary() -> dict:
    def one(sql: str, params: tuple = ()) -> Any:
        r = db.execute(sql, params)
        return r[0][0] if r and r[0] else 0

    summary = {
        "total_students": one(f"SELECT COUNT(*) FROM {C}.{S}.silver_students"),
        "active_students": one(
            f"SELECT COUNT(*) FROM {C}.{S}.silver_students WHERE student_status = 'Active'"
        ),
        "total_courses": one(f"SELECT COUNT(*) FROM {C}.{S}.silver_courses"),
        "total_faculty": one(
            f"SELECT COUNT(*) FROM {C}.{S}.silver_faculty WHERE employment_status = 'Active'"
        ),
        "overall_attendance_percentage": one(
            f"SELECT ROUND(AVG(attendance_percentage), 1) FROM {C}.{S}.silver_attendance"
        ),
        "average_exam_performance": one(
            f"SELECT ROUND(AVG(percentage), 1) FROM {C}.{S}.silver_exam_results_corrected"
        ),
        "course_completion_rate": one(
            f"SELECT ROUND(AVG(average_completion_percentage), 1) "
            f"FROM {C}.{S}.gold_course_completion"
        ),
        "at_risk_students": one(
            f"SELECT COUNT(*) FROM {C}.{S}.gold_dropout_risk_features "
            "WHERE risk_level IN ('High', 'Medium')"
        ),
        "generated_at": None,
    }

    def series(sql: str, params: tuple = ()) -> list[dict]:
        r = db.execute(sql, params)
        return [{"label": str(x[0]), "value": float(x[1]) if x[1] is not None else 0.0} for x in r]

    charts = {
        "enrollment_trend": series(
            f"SELECT date_format(enrollment_date, 'yyyy-MM') m, COUNT(*) "
            f"FROM {C}.{S}.silver_enrollments GROUP BY m ORDER BY m"
        ),
        "department_distribution": series(
            f"SELECT department_name, COUNT(*) FROM {C}.{S}.silver_students "
            "GROUP BY department_name ORDER BY COUNT(*) DESC"
        ),
        "attendance_trend": series(
            f"SELECT date_format(class_date, 'yyyy-MM') m, ROUND(AVG(attendance_percentage), 1) "
            f"FROM {C}.{S}.silver_attendance GROUP BY m ORDER BY m"
        ),
        "grade_distribution": series(
            f"SELECT grade, COUNT(*) FROM {C}.{S}.silver_exam_results_corrected "
            "GROUP BY grade ORDER BY grade"
        ),
        "course_completion": series(
            f"SELECT course_id, ROUND(AVG(average_completion_percentage), 1) "
            f"FROM {C}.{S}.gold_course_completion GROUP BY course_id ORDER BY course_id"
        ),
        "engagement_trend": series(
            f"SELECT date_format(activity_date, 'yyyy-MM') m, ROUND(AVG(engagement_score), 1) "
            f"FROM {C}.{S}.silver_lms_activity GROUP BY m ORDER BY m"
        ),
        "risk_distribution": series(
            f"SELECT risk_level, COUNT(*) FROM {C}.{S}.gold_dropout_risk_features "
            "GROUP BY risk_level"
        ),
        "course_performance": series(
            f"SELECT course_name, ROUND(AVG(average_exam_percentage), 1) "
            f"FROM {C}.{S}.gold_course_performance GROUP BY course_name "
            "ORDER BY ROUND(AVG(average_exam_percentage), 1) DESC"
        ),
    }
    return {"summary": summary, "charts": charts}


# ==========================================================================
# Analytics endpoints (gold tables)
# ==========================================================================
def analytics(kind: str, filters: dict[str, str] | None = None, user: CurrentUser | None = None) -> dict:
    filters = {k: v for k, v in (filters or {}).items() if v not in (None, "", "all")}

    if kind == "performance":
        cols = ["student_id", "full_name", "department_name", "year_of_study",
                "exam_avg", "exams_taken", "assignment_avg"]
        sql = (f"SELECT {', '.join(cols)} FROM {C}.{S}.gold_student_performance")
        params: list[Any] = []
        where = []
        if filters.get("department"):
            where.append("department_name = ?")
            params.append(filters["department"])
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY exam_avg DESC NULLS LAST"
        return query(sql, tuple(params), cols, page=1, page_size=500)

    if kind == "attendance":
        cols = ["student_id", "course_id", "classes_recorded",
                "average_attendance_percentage", "absent_classes"]
        sql = f"SELECT {', '.join(cols)} FROM {C}.{S}.gold_student_attendance"
        params = []
        where = []
        if filters.get("course_id"):
            where.append("course_id = ?")
            params.append(filters["course_id"])
        if filters.get("below"):
            where.append("average_attendance_percentage < ?")
            params.append(float(filters["below"]))
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY average_attendance_percentage ASC"
        return query(sql, tuple(params), cols, page=1, page_size=500)

    if kind == "engagement":
        cols = ["student_id", "activities", "total_learning_minutes",
                "average_engagement_score", "total_resource_downloads"]
        sql = (f"SELECT {', '.join(cols)} FROM {C}.{S}.gold_student_engagement "
               "ORDER BY average_engagement_score DESC NULLS LAST")
        return query(sql, (), cols, page=1, page_size=500)

    if kind == "dropout-risk":
        cols = ["student_id", "full_name", "avg_course_completion", "avg_attendance",
                "avg_engagement", "risk_level"]
        sql = f"SELECT {', '.join(cols)} FROM {C}.{S}.gold_dropout_risk_features"
        params = []
        where = []
        if filters.get("risk_level"):
            where.append("risk_level = ?")
            params.append(filters["risk_level"])
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY CASE risk_level WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END, avg_attendance ASC"
        return query(sql, tuple(params), cols, page=1, page_size=500)

    if kind == "course-performance":
        cols = ["course_id", "course_name", "result_count",
                "average_exam_percentage", "pass_count"]
        sql = f"SELECT {', '.join(cols)} FROM {C}.{S}.gold_course_performance ORDER BY course_id"
        return query(sql, (), cols, page=1, page_size=200)

    if kind == "course-completion":
        cols = ["course_id", "enrolled_students", "average_completion_percentage",
                "completed_students", "dropped_students"]
        sql = f"SELECT {', '.join(cols)} FROM {C}.{S}.gold_course_completion ORDER BY course_id"
        return query(sql, (), cols, page=1, page_size=200)

    if kind == "faculty-performance":
        cols = ["faculty_id", "faculty_name", "courses_taught",
                "students_enrolled", "average_student_exam_percentage"]
        sql = (f"SELECT {', '.join(cols)} FROM {C}.{S}.gold_faculty_performance "
               "ORDER BY courses_taught DESC")
        return query(sql, (), cols, page=1, page_size=200)

    raise ValueError(f"Unknown analytics kind: {kind}")


# ==========================================================================
# Filter option lists (dashboard dropdowns)
# ==========================================================================
def filter_options() -> dict:
    def distinct(table: str, col: str, order: str | None = None) -> list[str]:
        rows = db.execute(
            f"SELECT DISTINCT {col} FROM {C}.{S}.{table} WHERE {col} IS NOT NULL "
            f"ORDER BY {order or col}"
        )
        return [str(r[0]) for r in rows]

    return {
        "departments": distinct("silver_students", "department_name"),
        "department_ids": distinct("silver_courses", "department_id"),
        "courses": distinct("silver_courses", "course_id"),
        "course_names": distinct("silver_courses", "course_name"),
        "semesters": distinct("silver_enrollments", "semester"),
        "academic_years": distinct("silver_enrollments", "academic_year"),
    }


# ==========================================================================
# Faculty dashboards (scoped)
# ==========================================================================
def faculty_overview(faculty_id: str) -> dict:
    cols = ["course_id", "students", "avg_completion", "avg_attendance", "avg_exam"]
    rows = db.execute(
        "SELECT e.course_id, COUNT(DISTINCT e.student_id), "
        "ROUND(AVG(e.completion_percentage), 1), "
        "COALESCE(ROUND(AVG(a.att_pct), 1), 0), "
        "COALESCE(ROUND(AVG(r.exam_pct), 1), 0) "
        f"FROM {C}.{S}.silver_enrollments e "
        f"LEFT JOIN (SELECT course_id, student_id, AVG(attendance_percentage) att_pct "
        f"FROM {C}.{S}.silver_attendance GROUP BY course_id, student_id) a "
        "ON e.course_id = a.course_id AND e.student_id = a.student_id "
        f"LEFT JOIN (SELECT course_id, student_id, AVG(percentage) exam_pct "
        f"FROM {C}.{S}.silver_exam_results_corrected GROUP BY course_id, student_id) r "
        "ON e.course_id = r.course_id AND e.student_id = r.student_id "
        "WHERE upper(e.faculty_id) = upper(?) GROUP BY e.course_id ORDER BY e.course_id",
        (faculty_id,),
    )
    return {"courses": rows_as_dicts(cols, rows)}


def student_dashboard(student_id: str) -> dict:
    """Personalised STUDENT dashboard — own records only."""
    profile = student_profile(student_id) or {"student": {}}
    upcoming = db.execute(
        "SELECT e.exam_id, e.exam_name, e.course_id, e.exam_date, e.exam_status "
        f"FROM {C}.{S}.silver_exams e WHERE e.exam_status = 'Scheduled' AND e.exam_date >= current_date() "
        f"AND e.course_id IN (SELECT course_id FROM {C}.{S}.silver_enrollments "
        "WHERE upper(student_id) = upper(?) AND enrollment_status = 'Enrolled') "
        "ORDER BY e.exam_date LIMIT 10",
        (student_id,),
    )
    assignments_due = db.execute(
        "SELECT a.assignment_id, a.assignment_name, a.course_id, a.due_date "
        f"FROM {C}.{S}.silver_assignments a WHERE a.assignment_status = 'Active' AND a.due_date >= current_date() "
        f"AND a.course_id IN (SELECT course_id FROM {C}.{S}.silver_enrollments "
        "WHERE upper(student_id) = upper(?) AND enrollment_status = 'Enrolled') "
        "ORDER BY a.due_date LIMIT 10",
        (student_id,),
    )
    events = db.execute(
        "SELECT event_name, event_date, event_type, description "
        f"FROM {C}.{S}.silver_academic_calendar WHERE event_date >= current_date() "
        "ORDER BY event_date LIMIT 10"
    )
    profile["upcoming_exams"] = rows_as_dicts(
        ["exam_id", "exam_name", "course_id", "exam_date", "exam_status"], upcoming
    )
    profile["upcoming_assignments"] = rows_as_dicts(
        ["assignment_id", "assignment_name", "course_id", "due_date"], assignments_due
    )
    profile["calendar"] = rows_as_dicts(
        ["event_name", "event_date", "event_type", "description"], events
    )
    return profile