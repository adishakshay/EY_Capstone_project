"""Append-only audit trail.

Every security-relevant event (logins, writes, pipeline triggers, AI asks)
lands in smart_education.education.app_audit_log. Audit failures must never
break the user flow — they are logged and swallowed (best effort).
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

log = logging.getLogger("edunex.audit")


def audit(
    user_id: str,
    role: str,
    action: str,
    resource: str = "",
    allowed: bool = True,
    detail: str = "",
) -> None:
    """Append one audit row (best effort, never raises)."""
    try:
        from app.core import db

        db.ensure_app_tables()
        db.execute(
            "INSERT INTO smart_education.education.app_audit_log "
            "(user_id, role, action, resource, allowed, detail, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                user_id,
                role,
                action,
                resource,
                allowed,
                detail[:2000],
                datetime.now(timezone.utc),
            ),
        )
    except Exception:  # pragma: no cover — audit must never break requests
        log.exception("Audit write failed (action=%s user=%s)", action, user_id)


def recent_audit(limit: int = 100, action: str = "") -> list[dict]:
    """Read the most recent audit rows (admin view), optionally filtered
    by exact action or action prefix (e.g. "users:", "ingestion:")."""
    from app.core import db

    limit = max(1, min(int(limit), 500))
    if action:
        rows = db.execute(
            "SELECT user_id, role, action, resource, allowed, detail, created_at "
            "FROM smart_education.education.app_audit_log "
            "WHERE action = ? OR action LIKE ? "
            "ORDER BY created_at DESC LIMIT ?",
            (action, action.rstrip(":") + ":%", limit),
        )
    else:
        rows = db.execute(
            "SELECT user_id, role, action, resource, allowed, detail, created_at "
            "FROM smart_education.education.app_audit_log "
            "ORDER BY created_at DESC LIMIT ?",
            (limit,),
        )
    keys = ("user_id", "role", "action", "resource", "allowed", "detail", "created_at")
    return [dict(zip(keys, r)) for r in rows]