"""EDUNEX — AI-Powered Smart Education Platform. FastAPI backend.

Runs as a Databricks App (`deployment/app.yaml`). Serves:
  * /api/*          — authenticated REST API (backend is the security boundary)
  * /health         — liveness probe
  * static frontend — the production React build (frontend/dist), if present

All Databricks access (Unity Catalog, SQL warehouse, Jobs, Vector Search,
Genie) happens server-side with the app service principal. The React app
never holds Databricks credentials.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import get_settings

logging.basicConfig(
    level=logging.INFO,
    format='{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":%(message)s}',
)
log = logging.getLogger("edunex")

settings = get_settings()

app = FastAPI(
    title="EDUNEX — Smart Education Platform API",
    version="1.0.0",
    description="React frontend + FastAPI backend over the existing Databricks "
    "medallion architecture (smart_education.education), PDF RAG and Genie.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=r"^https://.*\.databricksapps\.com$",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def structured_logging(request: Request, call_next):
    """One structured log line per request (no payloads, no PII)."""
    start = time.perf_counter()
    user = getattr(getattr(request.state, "user", None), "user_id", None)
    try:
        response = await call_next(request)
    except Exception:
        log.exception(
            '"%s %s" user=%s failed', request.method, request.url.path, user
        )
        raise
    log.info(
        '"%s %s" user=%s status=%s duration_ms=%.1f',
        request.method,
        request.url.path,
        user,
        response.status_code,
        (time.perf_counter() - start) * 1000,
    )
    return response


# --- routers ---------------------------------------------------------------
from app.api import (  # noqa: E402
    academics,
    admin,
    ai,
    analytics,
    assistant,
    auth,
    dashboard,
    ingestion,
    materials,
    operations,
    pipelines,
)

# Router order matters: academics registers catch-all routes
# (/{dataset} and /{dataset}/{key}) which would shadow any later
# single/double-segment route — operations, analytics, ingestion,
# pipelines, ai and admin all live at /api/<name>/... — so academics
# MUST be registered last.
app.include_router(auth.router, prefix="/api")
app.include_router(dashboard.router, prefix="/api")
app.include_router(operations.router, prefix="/api")
app.include_router(materials.router, prefix="/api")
app.include_router(analytics.router, prefix="/api")
app.include_router(ingestion.router, prefix="/api")
app.include_router(pipelines.router, prefix="/api")
app.include_router(ai.router, prefix="/api")
app.include_router(admin.router, prefix="/api")
app.include_router(assistant.student_router, prefix="/api")
app.include_router(assistant.faculty_router, prefix="/api")
app.include_router(academics.router, prefix="/api")


@app.get("/health")
def health() -> dict:
    missing = settings.validate_runtime()
    return {
        "status": "ok" if not missing else "degraded",
        "missing_config": missing,
    }


# --- static frontend (production build) ------------------------------------
# When the React app has been built (npm run build -> frontend/dist), the
# same Databricks App serves it — single origin, no CORS in production.
_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if settings.serve_static and _dist.is_dir():
    app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        """SPA fallback: serve index.html for any non-API route."""
        if full_path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        candidate = _dist / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(_dist / "index.html")