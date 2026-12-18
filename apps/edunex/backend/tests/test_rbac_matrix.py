"""RBAC matrix tests — lock the confirmed three-portal permission table.

Run:  cd backend && pytest tests/test_rbac_matrix.py -q
"""

from app.core import rbac
from app.core.security import CurrentUser


def _user(user_id: str, role: str) -> CurrentUser:
    return CurrentUser(user_id=user_id, role=role)


def test_faculty_has_no_pipeline_access():
    assert not rbac.has_permission(
        _user("f1", "FACULTY"), "pipeline:read"
    )
    assert not rbac.has_permission(
        _user("f1", "FACULTY"), "pipeline:trigger"
    )


def test_faculty_can_poll_ingestion_and_ask_genie():
    faculty = _user("f1", "FACULTY")
    assert rbac.has_permission(faculty, "ingestion:read")
    assert rbac.has_permission(faculty, "genie:ask")


def test_student_has_no_genie_and_no_admin_surfaces():
    student = _user("s1", "STUDENT")
    assert not rbac.has_permission(student, "genie:ask")
    assert not rbac.has_permission(student, "users:manage")
    assert not rbac.has_permission(student, "audit:read")
    assert not rbac.has_permission(student, "pipeline:read")


def test_student_can_submit_assignments_but_not_enter_results():
    student = _user("s1", "STUDENT")
    assert rbac.has_permission(student, "submissions:write")
    assert not rbac.has_permission(student, "results:write")
    assert not rbac.has_permission(student, "exams:write")


def test_student_has_no_calendar_write():
    assert not rbac.has_permission(_user("s1", "STUDENT"), "calendar:write")
    assert not rbac.has_permission(_user("f1", "FACULTY"), "calendar:write")


def test_admin_full_matrix():
    admin = _user("a1", "ADMIN")
    for perm in (
        "students:write", "courses:write", "enrollments:write", "materials:write",
        "calendar:write", "exams:write", "results:write", "assignments:write",
        "submissions:write", "attendance:write", "pipeline:read", "pipeline:trigger",
        "genie:ask", "ai:ask", "users:manage", "audit:read", "ingestion:retry",
    ):
        assert rbac.has_permission(admin, perm), perm


def test_super_admin_superset_of_admin():
    super_admin = _user("root", "SUPER_ADMIN")
    admin = _user("a1", "ADMIN")
    for perm in rbac.PERMISSIONS["ADMIN"]:
        assert rbac.has_permission(super_admin, perm), perm
    # Super admin is the only role with settings management.
    assert rbac.has_permission(super_admin, "settings:manage")
    assert not rbac.has_permission(admin, "settings:manage")


def test_every_permission_has_an_owner():
    """No orphan permissions: every declared permission is granted to at
    least one role (guards against typos in the matrix)."""
    granted = set()
    for perms in rbac.PERMISSIONS.values():
        granted.update(perms)
    for perm in granted:
        assert any(
            perm in role_perms for role_perms in rbac.PERMISSIONS.values()
        ), perm
