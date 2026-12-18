"""AI endpoints: PDF RAG learning assistant + Genie analytics assistant."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.core import audit
from app.core.rbac import require_permission
from app.core.security import CurrentUser
from app.integrations import genie, rag

router = APIRouter(prefix="", tags=["ai"])


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    course_id: str | None = None


@router.post("/ai/ask")
def ask_rag(
    body: AskRequest,
    user: CurrentUser = Depends(require_permission("ai:ask")),
):
    """AI Learning Assistant: answers from course documents using the
    EXISTING vector index + Gemini (sources cited with pages)."""
    result = rag.ask(body.question, body.course_id, user)
    audit.audit(
        user.user_id, user.role, "ai:ask",
        detail=f"course={body.course_id} sources={len(result['sources'])}",
    )
    return result


@router.post("/genie/ask")
def ask_genie(
    body: AskRequest,
    user: CurrentUser = Depends(require_permission("genie:ask")),
):
    """AI Analytics Assistant: natural-language answers over the Gold
    analytics tables via Databricks Genie. SQL + result table are returned
    to ADMIN/SUPER_ADMIN only."""
    result = genie.ask(body.question, user)
    audit.audit(user.user_id, user.role, "genie:ask")
    return result