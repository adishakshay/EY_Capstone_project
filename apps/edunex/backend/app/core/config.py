"""EDUNEX backend configuration.

Every value comes from environment variables (12-factor style) so the same
image runs locally, in CI, and as a Databricks App. Secrets (JWT secret,
Gemini key, service-principal credentials) are injected by the Databricks
App environment (`app.yaml` `valueFrom`) or a local `.env` file — they are
NEVER hardcoded and never shipped to the React frontend.
"""

from __future__ import annotations

import os
from functools import lru_cache


class Settings:
    """Immutable, env-driven settings. Loaded once and cached."""

    def __init__(self) -> None:
        # --- Databricks workspace / SQL warehouse -----------------------------
        # In a Databricks App, DATABRICKS_HOST is injected automatically.
        self.databricks_host: str = os.environ.get("DATABRICKS_HOST", "").rstrip("/")
        self.warehouse_http_path: str = os.environ.get("DB_HTTP_PATH", "")

        # Server-side authentication. Preferred: app service principal OAuth
        # M2M (DATABRICKS_CLIENT_ID/SECRET). Local dev fallback: PAT token.
        self.client_id: str = os.environ.get("DATABRICKS_CLIENT_ID", "")
        self.client_secret: str = os.environ.get("DATABRICKS_CLIENT_SECRET", "")
        self.token: str = os.environ.get("DATABRICKS_TOKEN", "")

        # --- Unity Catalog data plane ----------------------------------------
        self.catalog: str = os.environ.get("EDUNEX_CATALOG", "smart_education")
        self.schema: str = os.environ.get("EDUNEX_SCHEMA", "education")
        # Existing raw-data landing volume of the medallion pipeline.
        self.raw_volume: str = os.environ.get(
            "EDUNEX_RAW_VOLUME", f"/Volumes/{self.catalog}/{self.schema}/raw"
        )
        # Append-only batch directory consumed by the extended bronze notebook.
        self.ingestion_dir: str = f"{self.raw_volume}/ingestion"

        # Existing orchestration job (bronze -> DQ -> silver -> gold -> validate)
        self.pipeline_job_id: int = int(
            os.environ.get("EDUNEX_PIPELINE_JOB_ID", "225832331241335")
        )

        # --- Authentication ---------------------------------------------------
        self.jwt_secret: str = os.environ.get("JWT_SECRET", "")
        self.jwt_expire_minutes: int = int(os.environ.get("JWT_EXPIRE_MINUTES", "480"))

        # --- AI integrations ---------------------------------------------------
        # Existing vector index built by the RAG_test notebooks.
        self.rag_index_name: str = os.environ.get(
            "EDUNEX_RAG_INDEX", "rag_catalog.documents.document_index"
        )
        self.gemini_api_key: str = os.environ.get("GEMINI_API_KEY", "")
        self.gemini_model: str = os.environ.get("EDUNEX_GEMINI_MODEL", "gemini-3.5-flash-lite")
        # Genie space over the gold analytics tables.
        self.genie_space_id: str = os.environ.get(
            "EDUNEX_GENIE_SPACE_ID", "01f1fab032e01b808cc4eaaa16ce53fc"
        )

        # --- AI assistants (student performance / faculty teaching) --------
        # Institutional attendance target (%) used for the "how many more
        # classes do I need" math. Always computed in backend code from
        # real attendance rows — never by the LLM. Configurable per env.
        self.attendance_target: float = float(
            os.environ.get("EDUNEX_ATTENDANCE_TARGET", "75")
        )
        # Sliding-window rate limit for the assistant chat endpoints
        # (requests per user per 60s window).
        self.assistant_rate_limit: int = int(
            os.environ.get("EDUNEX_ASSISTANT_RATE_LIMIT", "12")
        )

        # --- App --------------------------------------------------------------
        self.cors_origins: list[str] = [
            o.strip()
            for o in os.environ.get("EDUNEX_CORS_ORIGINS", "http://localhost:5173").split(",")
            if o.strip()
        ]
        # Databricks Apps serve the app on *.databricksapps.com — allow same
        # scheme/host dynamically by echoing the request origin when it ends
        # with the app host.
        self.serve_static: bool = os.environ.get("EDUNEX_SERVE_STATIC", "true") == "true"

    # --- derived helpers ----------------------------------------------------
    @property
    def fq(self) -> str:
        """Fully-qualified schema name, e.g. smart_education.education."""
        return f"{self.catalog}.{self.schema}"

    def validate_runtime(self) -> list[str]:
        """Return the list of missing critical settings (empty == ready)."""
        missing = []
        if not self.jwt_secret:
            missing.append("JWT_SECRET")
        if not self.databricks_host:
            missing.append("DATABRICKS_HOST")
        if not self.warehouse_http_path:
            missing.append("DB_HTTP_PATH")
        return missing

    def has_sql_credentials(self) -> bool:
        return bool((self.client_id and self.client_secret) or self.token)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached settings accessor (FastAPI dependency elsewhere)."""
    return Settings()