"""User management repository over the EDUNEX account catalog.

edunex_users.accounts.users is the dedicated application user catalog
(user_id, display_name, role, password_hash, student_id, faculty_id,
is_active, must_change_password).
    Roles are stored lowercase and normalised to uppercase (SUPER_ADMIN /
    ADMIN / FACULTY / STUDENT) on read via upper(role). Only SUPER_ADMIN
    may manage SUPER_ADMIN accounts (enforced in the API layer).
"""

from __future__ import annotations

from datetime import datetime, timezone

from app.core import db
from app.core.security import hash_password

USERS_TABLE = "edunex_users.accounts.users"
USER_COLUMNS = (
    "user_id", "role", "student_id", "faculty_id", "is_active",
    "created_at", "display_name",
)


def list_users(search: str = "", role: str = "") -> list[dict]:
    where = []
    params: list = []
    if search:
        where.append(
            "(lower(user_id) LIKE ? OR lower(coalesce(display_name, '')) LIKE ? "
            "OR lower(coalesce(student_id, '')) LIKE ? OR lower(coalesce(faculty_id, '')) LIKE ?)"
        )
        like = f"%{search.lower()}%"
        params.extend([like, like, like, like])
    if role:
        where.append("upper(role) = ?")
        params.append(role.upper())
    sql = (
        "SELECT user_id, upper(role), student_id, faculty_id, is_active, "
        "created_at, display_name "
        f"FROM {USERS_TABLE}"
    )
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY user_id LIMIT 500"
    rows = db.execute(sql, tuple(params))
    out = []
    for r in rows:
        d = dict(zip(USER_COLUMNS, r))
        d["has_password"] = True
        out.append(d)
    return out


def get_user(user_id: str) -> dict | None:
    rows = db.execute(
        "SELECT user_id, upper(role), student_id, faculty_id, is_active, "
        "created_at, display_name "
        f"FROM {USERS_TABLE} WHERE user_id = ?",
        (user_id,),
    )
    return dict(zip(USER_COLUMNS, rows[0])) if rows else None


def create_user(
    user_id: str,
    password: str,
    role: str,
    student_id: str | None = None,
    faculty_id: str | None = None,
    display_name: str | None = None,
    must_change_password: bool = False,
) -> None:
    if get_user(user_id):
        raise ValueError(f"User '{user_id}' already exists")
    now = datetime.now(timezone.utc)
    db.execute(
        f"INSERT INTO {USERS_TABLE} "
        "(user_id, password_hash, role, student_id, faculty_id, is_active, "
        "must_change_password, display_name, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, true, ?, ?, ?, ?)",
        (user_id, hash_password(password), role.lower(), student_id, faculty_id,
         bool(must_change_password), display_name, now, now),
    )


def set_password(user_id: str, password_hash: str,
                 must_change_password: bool = False) -> bool:
    """Write a pre-hashed password (self-service change or admin reset)."""
    db.execute(
        f"UPDATE {USERS_TABLE} SET password_hash = ?, must_change_password = ?, "
        "updated_at = ? WHERE user_id = ?",
        (password_hash, bool(must_change_password),
         datetime.now(timezone.utc), user_id),
    )
    return True


def update_user(
    user_id: str,
    role: str | None = None,
    is_active: bool | None = None,
    student_id: str | None = None,
    faculty_id: str | None = None,
    password: str | None = None,
    display_name: str | None = None,
) -> bool:
    """Update selected fields; returns False when the user does not exist."""
    if not get_user(user_id):
        return False
    sets, params = [], []
    if role is not None:
        sets.append("role = ?")
        params.append(role.lower())
    if is_active is not None:
        sets.append("is_active = ?")
        params.append(bool(is_active))
    if student_id is not None:
        sets.append("student_id = ?")
        params.append(student_id or None)
    if faculty_id is not None:
        sets.append("faculty_id = ?")
        params.append(faculty_id or None)
    if password:
        sets.append("password_hash = ?")
        params.append(hash_password(password))
        sets.append("must_change_password = ?")
        params.append(True)
    if display_name is not None:
        sets.append("display_name = ?")
        params.append(display_name)
    if not sets:
        return True
    sets.append("updated_at = ?")
    params.append(datetime.now(timezone.utc))
    params.append(user_id)
    db.execute(
        f"UPDATE {USERS_TABLE} SET {', '.join(sets)} WHERE user_id = ?",
        tuple(params),
    )
    return True


def delete_user(user_id: str) -> bool:
    """Remove an account row; returns False when the user does not exist.

    Deleting an account removes sign-in access only — academic records
    (students/faculty datasets) are keyed by student_id/faculty_id and stay.
    """
    if not get_user(user_id):
        return False
    db.execute(
        f"DELETE FROM {USERS_TABLE} WHERE user_id = ?",
        (user_id,),
    )
    return True