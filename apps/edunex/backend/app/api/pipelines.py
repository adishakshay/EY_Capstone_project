"""Pipeline monitoring endpoints.

GET  /api/pipelines/status — Smart_Education_End_to_End_Pipeline runs +
                             bronze data-quality counts + app batch counts
POST /api/pipelines/trigger — ADMIN/SUPER_ADMIN only: run the pipeline now
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core import audit, db
from app.core.config import get_settings
from app.core.rbac import require_permission
from app.core.security import CurrentUser
from app.integrations import databricks_client as dbc

router = APIRouter(prefix="/pipelines", tags=["pipelines"])


def _dq_counts() -> list[dict]:
    """Records processed/rejected per bronze table from the DQ summary."""
    try:
        rows = db.execute(
            "SELECT table_name, row_count, null_cells, exact_duplicate_rows, "
            "duplicate_business_keys "
            "FROM smart_education.education.bronze_data_quality_summary "
            "ORDER BY table_name"
        )
        cols = ["table_name", "rows_processed", "null_cells",
                "exact_duplicate_rows", "duplicate_business_keys"]
        return [dict(zip(cols, r)) for r in rows]
    except Exception:
        return []


@router.get("/status")
def status(user: CurrentUser = Depends(require_permission("pipeline:read"))):
    s = get_settings()
    runs = dbc.recent_runs(s.pipeline_job_id, limit=10)
    batches = []
    try:
        rows = db.execute(
            "SELECT status, COUNT(*), SUM(rows_valid) "
            "FROM smart_education.education.app_ingestion_log GROUP BY status"
        )
        batches = [
            {"status": r[0], "batches": r[1], "rows_validated": r[2] or 0} for r in rows
        ]
    except Exception:
        pass
    return {
        "pipeline": {
            "job_id": s.pipeline_job_id,
            "name": "Smart_Education_End_to_End_Pipeline",
            "stages": ["bronze_ingestion", "bronze_quality_report",
                       "silver_cleaning", "gold_analytics", "final_validation"],
            "runs": runs,
        },
        "data_quality": _dq_counts(),
        "ingestion_batches": batches,
    }


@router.post("/trigger")
def trigger(user: CurrentUser = Depends(require_permission("pipeline:trigger"))):
    s = get_settings()
    run_id = dbc.trigger_pipeline(s.pipeline_job_id)
    audit.audit(
        user.user_id, user.role, "pipeline:trigger", detail=f"run={run_id}"
    )
    return {"job_id": s.pipeline_job_id, "run_id": run_id, "status": "PENDING"}