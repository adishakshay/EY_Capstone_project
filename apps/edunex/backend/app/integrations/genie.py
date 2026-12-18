"""AI Analytics Assistant — Databricks Genie.

Uses the Genie space 'EDUNEX Academic Analytics' (created over the eight
smart_education.education gold tables) through the supported Genie
start-conversation REST API, authenticated as the app service principal.

This is distinct from the PDF RAG learning assistant: Genie answers
natural-language questions over STRUCTURED academic data.

Row/column-level security: the app enforces role scoping BEFORE Genie is
called — STUDENT cannot call this endpoint (RBAC), FACULTY gets analytics
that are already aggregate gold data, and the generated SQL is returned
only to ADMIN/SUPER_ADMIN users.
"""

from __future__ import annotations

import logging
import time

from fastapi import HTTPException

from app.core.config import get_settings

log = logging.getLogger("edunex.genie")

POLL_INTERVAL_SECONDS = 1.5
POLL_TIMEOUT_SECONDS = 120


def _rest(method: str, path: str, body: dict | None = None) -> dict:
    """Call a Databricks REST API through the SDK's runtime-native auth.

    w.api_client.do handles OAuth M2M server-side (app service principal)
    without any manual token handling; paths must include the full
    /api/2.0 prefix.
    """
    from app.integrations.databricks_client import workspace_client

    w = workspace_client()
    return w.api_client.do(method=method, path=path, body=body)


def ask(question: str, user) -> dict:
    """Ask Genie a question; poll until the message completes."""
    s = get_settings()
    base = f"/api/2.0/genie/spaces/{s.genie_space_id}"

    # 1. Start a conversation carrying the question (workspace-verified
    #    shape: POST .../start-conversation with {"content": question}).
    try:
        conv = _rest("POST", f"{base}/start-conversation", {"content": question})
    except Exception as exc:
        log.warning("Genie start-conversation failed", exc_info=True)
        raise HTTPException(
            status_code=502, detail="Genie conversation could not be created."
        ) from exc
    conversation_id = conv.get("conversation_id")
    message_id = conv.get("message_id")
    if not conversation_id or not message_id:
        raise HTTPException(
            status_code=502, detail="Genie conversation could not be created."
        )

    # 2. Poll the message until it leaves RUNNING state.
    deadline = time.time() + POLL_TIMEOUT_SECONDS
    message: dict = {}
    while True:
        try:
            message = _rest(
                "GET", f"{base}/conversations/{conversation_id}/messages/{message_id}"
            )
        except Exception as exc:
            log.warning("Genie message poll failed", exc_info=True)
            raise HTTPException(
                status_code=502, detail="Genie message could not be read."
            ) from exc
        status = str(message.get("status") or "").upper()
        if status in ("COMPLETED", "FAILED", "CANCELLED"):
            break
        if time.time() > deadline:
            raise HTTPException(
                status_code=504, detail="Genie is still thinking — try again shortly."
            )
        time.sleep(POLL_INTERVAL_SECONDS)

    if str(message.get("status") or "").upper() == "FAILED":
        raise HTTPException(
            status_code=502,
            detail="Genie could not answer this question. Try rephrasing it.",
        )

    # 3. Extract the answer + SQL from attachments. In this workspace the
    #    answer text is NOT in the top-level "text" field — it lives in
    #    attachments[].text.content (purpose TEXT_ATTACHMENT_PURPOSE_ANSWER).
    answer = ""
    sql = None
    for att in message.get("attachments") or []:
        text_obj = att.get("text")
        if isinstance(text_obj, dict) and text_obj.get("content") and not answer:
            answer = str(text_obj["content"])
        query_obj = att.get("query")
        if isinstance(query_obj, dict) and query_obj.get("query") and not sql:
            sql = str(query_obj["query"])

    if not answer:
        answer = str(message.get("text") or "") or "Genie returned no answer."

    # Try the query-result endpoint for the generated SQL + result table.
    result_table = None
    try:
        qr = _rest(
            "GET",
            f"{base}/conversations/{conversation_id}/messages/{message_id}/query-result",
        )
        statement = qr.get("statement") or {}
        if statement.get("query"):
            sql = sql or str(statement["query"])
        resp_schema = qr.get("response", {}).get("manifest", {}).get("schema", {})
        col_names = [c.get("name") for c in resp_schema.get("columns", [])]
        data = qr.get("response", {}).get("result", {}).get("data_array", [])
        if col_names:
            result_table = {"columns": col_names, "rows": data[:200]}
    except Exception:
        log.info("No query result available for this Genie message", exc_info=True)

    # SQL is sensitive: only admins may see it.
    if user.role not in ("ADMIN", "SUPER_ADMIN"):
        sql = None

    return {"answer": answer, "sql": sql, "table": result_table, "conversation_id": conversation_id}