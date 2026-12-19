"""Per-user conversation history for the AI Student & Faculty Assistants.

Stored in smart_education.education.app_assistant_history — lazily created
and idempotent, exactly like app_audit_log (additive to the medallion
schema; bronze/silver/gold are never touched).

Security model:
 * The table is keyed by the authenticated user_id taken from the JWT.
   No endpoint ever accepts a user id from the client, so one user can
   never read another user's conversations.
 * Revalidation happens on every turn: the orchestrator resolves the
   identity from the token again before each write/read.
 * Rows carry the persona (STUDENT / FACULTY) so the two assistants keep
   separate threads for the same user.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from app.core import db
from app.core.config import get_settings

log = logging.getLogger("edunex.assistant.conversation")

HISTORY_DDL = """
CREATE TABLE IF NOT EXISTS {fq}.app_assistant_history (
    user_id      STRING NOT NULL,
    persona      STRING NOT NULL,
    role         STRING NOT NULL,
    message_text STRING,
    created_at   TIMESTAMP
)
"""

MAX_MESSAGE_CHARS = 8000
MAX_CONTEXT_TURNS = 12

_table_ready = False


def _ensure_table() -> None:
    """Idempotently create the history table. Safe to call often."""
    global _table_ready
    if _table_ready:
        return
    s = get_settings()
    db.execute_all([(HISTORY_DDL.format(fq=s.fq), ())])
    _table_ready = True
    log.info("Assistant history table ready in %s", s.fq)


def _fq() -> str:
    s = get_settings()
    return f"{s.catalog}.{s.schema}.app_assistant_history"


def append_turn(user_id: str, persona: str, role: str, text: str) -> None:
    """Persist one conversation turn (user or assistant)."""
    _ensure_table()
    db.execute(
        f"INSERT INTO {_fq()} (user_id, persona, role, message_text, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (
            user_id,
            persona,
            role,
            text[:MAX_MESSAGE_CHARS],
            datetime.now(timezone.utc),
        ),
    )


def read_history(user_id: str, persona: str, limit: int = 50) -> list[dict]:
    """Most recent turns, oldest first — strictly scoped to user_id."""
    _ensure_table()
    limit = max(1, min(int(limit), 200))
    rows = db.execute(
        f"SELECT role, message_text, created_at FROM {_fq()} "
        "WHERE user_id = ? AND persona = ? ORDER BY created_at DESC LIMIT ?",
        (user_id, persona, limit),
    )
    history = [
        {"role": str(r[0]), "text": str(r[1] or ""), "created_at": str(r[2])}
        for r in reversed(rows)
    ]
    return history


def recent_context(user_id: str, persona: str, turns: int = MAX_CONTEXT_TURNS) -> list[dict]:
    """Capped context window handed to Gemini for follow-up questions."""
    history = read_history(user_id, persona, limit=turns)
    return history[-turns:]


def clear_history(user_id: str, persona: str) -> None:
    """Delete the caller's own conversation thread (self-service only)."""
    _ensure_table()
    db.execute(
        f"DELETE FROM {_fq()} WHERE user_id = ? AND persona = ?",
        (user_id, persona),
    )
