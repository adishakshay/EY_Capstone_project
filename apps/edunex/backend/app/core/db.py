"""Databricks SQL connectivity for EDUNEX.

All data-plane access goes through the Databricks SQL Statement Execution
API over the warehouse, authenticated server-side with the app service
principal (OAuth M2M) or, for local development, a PAT. The React frontend
never sees Databricks credentials.

Two application-managed Delta tables (lazily created, idempotent) live in
the existing `smart_education.education` schema:
  * app_ingestion_log  — live-data ingestion batch tracking (status machine)
  * app_audit_log      — append-only security audit trail
They are additive to the existing medallion tables and never touch
bronze/silver/gold directly.
"""

from __future__ import annotations

import logging
import os
from contextlib import contextmanager
from typing import Any, Iterator

from app.core.config import get_settings

log = logging.getLogger("edunex.db")

INGESTION_LOG_DDL = """
CREATE TABLE IF NOT EXISTS {fq}.app_ingestion_log (
    batch_id         STRING NOT NULL,
    dataset          STRING NOT NULL,
    source           STRING NOT NULL,
    status           STRING NOT NULL,
    idempotency_key  STRING,
    rows_total       BIGINT,
    rows_valid       BIGINT,
    rows_rejected    BIGINT,
    error_detail     STRING,
    file_path        STRING,
    job_run_id       BIGINT,
    created_by       STRING,
    created_at        TIMESTAMP,
    updated_at       TIMESTAMP
)
"""

AUDIT_LOG_DDL = """
CREATE TABLE IF NOT EXISTS {fq}.app_audit_log (
    user_id    STRING,
    role      STRING,
    action    STRING,
    resource  STRING,
    allowed   BOOLEAN,
    detail    STRING,
    created_at TIMESTAMP
)
"""

_tables_ready = False


def _connect_kwargs() -> dict[str, Any]:
    """Build databricks-sql connection kwargs for the current environment."""
    s = get_settings()
    if not s.databricks_host or not s.warehouse_http_path:
        raise RuntimeError(
            "SQL warehouse not configured. Set DATABRICKS_HOST and DB_HTTP_PATH."
        )
    kwargs: dict[str, Any] = {
        "server_hostname": s.databricks_host.replace("https://", ""),
        "http_path": s.warehouse_http_path,
    }
    if s.token:
        kwargs["access_token"] = s.token
        log.info("SQL auth mode: PAT token.")
    else:
        # Databricks Apps runtime (or anywhere without a PAT): use the SDK's
        # unified authentication, which picks up the app service principal
        # OAuth M2M credentials the platform injects into the environment
        # (DATABRICKS_CLIENT_ID / DATABRICKS_CLIENT_SECRET).
        # NB: databricks-sql-connector has NO auth_type="oauth-m2m" — its only
        # OAuth modes (databricks-oauth / azure-oauth) are interactive browser
        # flows. An unrecognized auth_type is silently ignored and the
        # connector falls back to the browser flow, which hangs forever in a
        # headless app container (observed: POST /api/auth/login -> 502).
        # Never log secret values — only their presence.
        from databricks.sdk.core import Config

        cfg = Config()
        kwargs["credentials_provider"] = lambda: cfg.authenticate
        log.info(
            "SQL auth mode: SDK unified auth (client_id_env_present=%s, "
            "client_secret_env_present=%s, token_env_present=%s).",
            bool(os.environ.get("DATABRICKS_CLIENT_ID")),
            bool(os.environ.get("DATABRICKS_CLIENT_SECRET")),
            bool(os.environ.get("DATABRICKS_TOKEN")),
        )
    return kwargs


@contextmanager
def sql_connection() -> Iterator[Any]:
    """Context-managed Databricks SQL connection."""
    import databricks.sql  # lazy import keeps tests light

    conn = databricks.sql.connect(**_connect_kwargs())
    try:
        yield conn
    finally:
        try:
            conn.close()
        except Exception:  # pragma: no cover
            log.warning("Error closing SQL connection", exc_info=True)


def execute(sql: str, params: tuple | list = ()) -> list[tuple]:
    """Run one statement, fetch all rows. Caller owns transaction shape."""
    with sql_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            if cur.description:
                return cur.fetchall()
            return []


def execute_all(statements: list[tuple[str, tuple | list]]) -> None:
    """Run multiple statements on one connection (single session)."""
    with sql_connection() as conn:
        with conn.cursor() as cur:
            for sql, params in statements:
                cur.execute(sql, params or ())


def ensure_app_tables() -> None:
    """Idempotently create the two application tables. Safe to call often."""
    global _tables_ready
    if _tables_ready:
        return
    s = get_settings()
    if not s.has_sql_credentials():
        raise RuntimeError(
            "No server-side Databricks credentials. Set DATABRICKS_CLIENT_ID/"
            "DATABRICKS_CLIENT_SECRET (app) or DATABRICKS_TOKEN (local dev)."
        )
    execute_all(
        [(INGESTION_LOG_DDL.format(fq=s.fq), ()), (AUDIT_LOG_DDL.format(fq=s.fq), ())]
    )
    _tables_ready = True
    log.info("Application tables ready in %s", s.fq)