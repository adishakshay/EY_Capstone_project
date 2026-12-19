"""REST API for the AI Student & Faculty Assistants.

Student endpoints (prefix /student/assistant, STUDENT role only):
  POST /chat            ask a natural-language question (rate-limited)
  GET  /history         the caller's own conversation thread
  DELETE /history       clear the caller's own thread
  GET  /insights        full personal academic snapshot (insight cards)
  GET  /attendance      backend-computed attendance + target math
  GET  /performance    exam results, course/semester averages, pending work
  POST /study-plan      weekly study plan grounded in real records

Faculty endpoints (prefix /faculty/assistant, FACULTY role only):
  POST /chat            ask a natural-language question (rate-limited)
  GET  /history         the caller's own conversation thread
  DELETE /history       clear the caller's own thread
  GET  /insights        class-level snapshot of taught courses
  GET  /attendance      class attendance + below-target students
  GET  /performance    class performance, trends, top/low performers
  POST /report          shareable class report

Security (spec section 11):
  * Every endpoint resolves the caller from the JWT (require_any_role);
    a client-supplied student_id/faculty_id is never accepted.
  * Rate limiting: sliding-window per user (EDUNEX_ASSISTANT_RATE_LIMIT,
    default 12 requests / 60s window) — protects the Gemini quota.
  * Input validation: bounded question/course/focus fields via pydantic.
  * Audit logging: every assistant action lands in app_audit_log.
  * Unexpected internal errors never leak internals (generic 502 detail).
"""

from __future__ import annotations

import logging
import time
from collections import deque
from threading import Lock

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.core import audit
from app.core.config import get_settings
from app.core.rbac import require_any_role
from app.core.security import CurrentUser
from app.services import assistant_analytics as analytics
from app.services import assistant_conversation as conversation
from app.services.assistant_agent import (
    FACULTY_PERSONA,
    STUDENT_PERSONA,
    FacultyAgentOrchestrator,
    StudentAgentOrchestrator,
)

log = logging.getLogger("edunex.assistant.api")

RATE_WINDOW_SECONDS = 60
_hits: dict = {}
_rate_lock = Lock()


def _check_rate_limit(user: CurrentUser) -> None:
    """Sliding-window rate limit per user; 429 with retry hint on breach."""
    limit = max(3, get_settings().assistant_rate_limit)
    now = time.time()
    with _rate_lock:
        hits = _hits.setdefault(user.user_id, deque())
        cutoff = now - RATE_WINDOW_SECONDS
        while hits and hits[0] <= cutoff:
            hits.popleft()
        if len(hits) >= limit:
            raise HTTPException(
                status_code=429,
                detail="You are sending requests too quickly. Please wait a moment and try again.",
            )
        hits.append(now)


def _run(fn, *args, **kwargs):
    """Execute an orchestrator/analytics call; internal failures never leak."""
    try:
        return fn(*args, **kwargs)
    except HTTPException:
        raise
    except Exception:
        log.exception("Assistant request failed")
        raise HTTPException(
            status_code=502,
            detail="The assistant could not complete this request. Please try again.",
        ) from None


class ChatRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    course_id: str | None = Field(default=None, max_length=20)


class StudyPlanRequest(BaseModel):
    focus: str | None = Field(default=None, max_length=500)


class ReportRequest(BaseModel):
    course_id: str | None = Field(default=None, max_length=20)


# ============================================================================
# Student Assistant
# ============================================================================

student_router = APIRouter(prefix="/student/assistant", tags=["student-assistant"])


@student_router.post("/chat")
def student_chat(
    body: ChatRequest,
    user: CurrentUser = Depends(require_any_role("STUDENT")),
):
    _check_rate_limit(user)
    result = _run(StudentAgentOrchestrator.chat, user, body.question, body.course_id)
    audit.audit(
        user.user_id, user.role, "assistant:chat",
        detail=f"persona=STUDENT category={result.get('category')}",
    )
    return result


@student_router.get("/history")
def student_history(
    limit: int = Query(default=50, ge=1, le=200),
    user: CurrentUser = Depends(require_any_role("STUDENT")),
):
    return {"history": conversation.read_history(user.user_id, STUDENT_PERSONA, limit)}


@student_router.delete("/history")
def student_clear_history(user: CurrentUser = Depends(require_any_role("STUDENT"))):
    conversation.clear_history(user.user_id, STUDENT_PERSONA)
    audit.audit(user.user_id, user.role, "assistant:clear", detail="persona=STUDENT")
    return {"status": "cleared"}


@student_router.get("/insights")
def student_insights(user: CurrentUser = Depends(require_any_role("STUDENT"))):
    _check_rate_limit(user)
    return _run(analytics.sanitize, _run(analytics.full_snapshot, user.student_id or ""))


@student_router.get("/attendance")
def student_attendance(user: CurrentUser = Depends(require_any_role("STUDENT"))):
    _check_rate_limit(user)
    return _run(analytics.attendance_summary, user.student_id or "")


@student_router.get("/performance")
def student_performance(user: CurrentUser = Depends(require_any_role("STUDENT"))):
    _check_rate_limit(user)
    return _run(analytics.performance_summary, user.student_id or "")

@student_router.post("/study-plan")
def student_study_plan(
    body: StudyPlanRequest,
    user: CurrentUser = Depends(require_any_role("STUDENT")),
):
    _check_rate_limit(user)
    result = _run(StudentAgentOrchestrator.study_plan, user, body.focus)
    audit.audit(user.user_id, user.role, "assistant:study-plan", detail="persona=STUDENT")
    return result


# ============================================================================
# Faculty Assistant
# ============================================================================

faculty_router = APIRouter(prefix="/faculty/assistant", tags=["faculty-assistant"])


@faculty_router.post("/chat")
def faculty_chat(
    body: ChatRequest,
    user: CurrentUser = Depends(require_any_role("FACULTY")),
):
    _check_rate_limit(user)
    result = _run(FacultyAgentOrchestrator.chat, user, body.question, body.course_id)
    audit.audit(
        user.user_id, user.role, "assistant:chat",
        detail=f"persona=FACULTY category={result.get('category')}",
    )
    return result


@faculty_router.get("/history")
def faculty_history(
    limit: int = Query(default=50, ge=1, le=200),
    user: CurrentUser = Depends(require_any_role("FACULTY")),
):
    return {"history": conversation.read_history(user.user_id, FACULTY_PERSONA, limit)}


@faculty_router.delete("/history")
def faculty_clear_history(user: CurrentUser = Depends(require_any_role("FACULTY"))):
    conversation.clear_history(user.user_id, FACULTY_PERSONA)
    audit.audit(user.user_id, user.role, "assistant:clear", detail="persona=FACULTY")
    return {"status": "cleared"}


@faculty_router.get("/insights")
def faculty_insights(
    course_id: str | None = Query(default=None, max_length=20),
    user: CurrentUser = Depends(require_any_role("FACULTY")),
):
    _check_rate_limit(user)
    return _run(
        analytics.sanitize,
        _run(analytics.class_snapshot, user.faculty_id or "", course_id=course_id),
    )


@faculty_router.get("/attendance")
def faculty_attendance(
    course_id: str | None = Query(default=None, max_length=20),
    user: CurrentUser = Depends(require_any_role("FACULTY")),
):
    _check_rate_limit(user)
    return _run(analytics.class_attendance, user.faculty_id or "", course_id=course_id)


@faculty_router.get("/performance")
def faculty_performance(
    course_id: str | None = Query(default=None, max_length=20),
    user: CurrentUser = Depends(require_any_role("FACULTY")),
):
    _check_rate_limit(user)
    return _run(analytics.class_performance, user.faculty_id or "", course_id=course_id)


@faculty_router.post("/report")
def faculty_report(
    body: ReportRequest,
    user: CurrentUser = Depends(require_any_role("FACULTY")),
):
    _check_rate_limit(user)
    result = _run(FacultyAgentOrchestrator.report, user, body.course_id)
    audit.audit(
        user.user_id, user.role, "assistant:report",
        detail=f"persona=FACULTY course={body.course_id}",
    )
    return result
