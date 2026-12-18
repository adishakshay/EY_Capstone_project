"""User management repository over the existing users table.

smart_education.education.users already stores the platform logins
(user_id, password_hash, role, student_id, faculty_id, is_active).
    The users table stores roles lowercase (delta CHECK constraint:
    role IN ('student','faculty','admin')); EDUNEX normalises to
    uppercase (SUPER_ADMIN / ADMIN / FACULTY / STUDENT) on read via
    upper(role) in the security layer. Only SUPER_ADMIN may manage
    SUPER_ADMIN accounts (enforced in the API layer).
"""

from __future__ import annotations

from datetime import datetime, timezone

from app.core import db
from app.core.security import hash_password

USER_COLUMNS = ("user_id", "role", "student_id", "faculty_id", "is_active", "created_at")


def list_users(search: str = "", role: str = "") -> list[dict]:
    where = []
    params: list = []
    if search:
        where.append("(lower(user_id) LIKE ? OR lower(coalesce(student_id, '')) LIKE ? OR lower(coalesce(faculty_id, '')) LIKE ?)")
        like = f"%{search.lower()}%"
        params.extend([like, like, like])
    if role:
        where.append("upper(role) = ?")
        params.append(role.upper())
    sql = (
        "SELECT user_id, upper(role), student_id, faculty_id, is_active, created_at "
        "FROM smart_education.education.users"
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
        "SELECT user_id, upper(role), student_id, faculty_id, is_active, created_at "
        "FROM smart_education.education.users WHERE user_id = ?",
        (user_id,),
    )
    return dict(zip(USER_COLUMNS, rows[0])) if rows else None


def create_user(
    user_id: str,
    password: str,
    role: str,
    student_id: str | None = None,
    faculty_id: str | None = None,
) -> None:
    if get_user(user_id):
        raise ValueError(f"User '{user_id}' already exists")
    db.execute(
        "INSERT INTO smart_education.education.users "
        "(user_id, password_hash, role, student_id, faculty_id, is_active, created_at) "
        "VALUES (?, ?, ?, ?, ?, true, ?)",
        (user_id, hash_password(password), role.lower(), student_id, faculty_id,
         datetime.now(timezone.utc)),
    )


def update_user(
    user_id: str,
    role: str | None = None,
    is_active: bool | None = None,
    student_id: str | None = None,
    faculty_id: str | None = None,
    password: str | None = None,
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
    if not sets:
        return True
    params.append(user_id)
    db.execute(
        f"UPDATE smart_education.education.users SET {', '.join(sets)} WHERE user_id = ?",
        tuple(params),
    )
    return True