"""Seed sample platform logins — 3 accounts per role.

Creates 12 demo users (3 x SUPER_ADMIN, ADMIN, FACULTY, STUDENT) in
smart_education.education.users with bcrypt hashes. FACULTY/STUDENT users
are linked to the first existing faculty/student ids in the silver layer
when available, so row-scoping works out of the box.

Roles are stored LOWERCASE (the users table CHECK constraint allows
'student','faculty','admin','super_admin'; login normalises via upper()).
NOTE: SUPER_ADMIN accounts require the constraint to include 'super_admin'
first:  ALTER TABLE smart_education.education.users DROP CONSTRAINT
role_is_valid;  then re-add with super_admin in the allowed list.

Usage (from backend/ with the app environment loaded, e.g. inside the
Databricks App container or locally with .env set):

    python -m scripts.seed_users            # create missing sample users
    python -m scripts.seed_users --dry-run  # show what would be created

Sample credentials (also in the README):
    admin@edunex.com / Admin@1234        (ADMIN — prefilled on the login page)
    faculty1@edunex.com / Faculty@1234   (FACULTY — linked to FAC001)
    student001@edunex.com / Student@1234 (STUDENT — linked to STU0001)
    superadmin1 / edunexSuperAdmin1!   superadmin2 / edunexSuperAdmin2!
    superadmin3 / edunexSuperAdmin3!
    admin1 / edunexAdmin1!             admin2 / edunexAdmin2!   admin3 / edunexAdmin3!
    faculty1 / edunexFaculty1!         faculty2 / edunexFaculty2! faculty3 / edunexFaculty3!
    student1 / edunexStudent1!        student2 / edunexStudent2! student3 / edunexStudent3!
"""

from __future__ import annotations

import sys

from app.core import db
from app.repositories import users

SAMPLE_USERS: list[dict] = [
    # Primary demo accounts — prefilled on the login page by role.
    {"user_id": "admin@edunex.com", "password": "Admin@1234", "role": "ADMIN"},
    {"user_id": "faculty1@edunex.com", "password": "Faculty@1234", "role": "FACULTY",
     "faculty_id": "FAC001"},
    {"user_id": "student001@edunex.com", "password": "Student@1234", "role": "STUDENT",
     "student_id": "STU0001"},
    {"user_id": "superadmin1", "password": "edunexSuperAdmin1!", "role": "SUPER_ADMIN"},
    {"user_id": "superadmin2", "password": "edunexSuperAdmin2!", "role": "SUPER_ADMIN"},
    {"user_id": "superadmin3", "password": "edunexSuperAdmin3!", "role": "SUPER_ADMIN"},
    {"user_id": "admin1", "password": "edunexAdmin1!", "role": "ADMIN"},
    {"user_id": "admin2", "password": "edunexAdmin2!", "role": "ADMIN"},
    {"user_id": "admin3", "password": "edunexAdmin3!", "role": "ADMIN"},
    {"user_id": "faculty1", "password": "edunexFaculty1!", "role": "FACULTY"},
    {"user_id": "faculty2", "password": "edunexFaculty2!", "role": "FACULTY"},
    {"user_id": "faculty3", "password": "edunexFaculty3!", "role": "FACULTY"},
    {"user_id": "student1", "password": "edunexStudent1!", "role": "STUDENT"},
    {"user_id": "student2", "password": "edunexStudent2!", "role": "STUDENT"},
    {"user_id": "student3", "password": "edunexStudent3!", "role": "STUDENT"},
]


def _first_ids(table: str, key: str, limit: int) -> list[str | None]:
    """First `limit` business keys from a silver table (None-padded)."""
    try:
        rows = db.execute(
            f"SELECT {key} FROM smart_education.education.{table} "
            f"ORDER BY {key} LIMIT {limit}"
        )
        ids = [str(r[0]) for r in rows]
    except Exception:
        ids = []
    while len(ids) < limit:
        ids.append(None)
    return ids


def main() -> int:
    dry_run = "--dry-run" in sys.argv
    faculty_ids = _first_ids("silver_faculty", "faculty_id", 3)
    student_ids = _first_ids("silver_students", "student_id", 3)

    created, skipped = [], []
    for u in SAMPLE_USERS:
        if users.get_user(u["user_id"]):
            skipped.append(u["user_id"])
            continue
        link = {k: u[k] for k in ("student_id", "faculty_id") if u.get(k)}
        if not link:
            if u["role"] == "FACULTY":
                link["faculty_id"] = faculty_ids.pop(0)
            elif u["role"] == "STUDENT":
                link["student_id"] = student_ids.pop(0)
        print(f"+ {u['user_id']:<12} {u['role']:<12} {link or '-'}")
        created.append(u["user_id"])
        if not dry_run:
            users.create_user(u["user_id"], u["password"], u["role"], **link)

    print(f"\nCreated: {len(created)}  Skipped (already exist): {len(skipped)}")
    print("Log in at /login with e.g. admin1 / edunexAdmin1!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
