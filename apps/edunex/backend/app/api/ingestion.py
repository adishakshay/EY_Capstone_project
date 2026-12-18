"""CSV Upload Center + ingestion tracking endpoints.

POST /api/ingestion/upload   — multipart CSV upload for any of the 12
                              datasets (schema validation, duplicate
                              detection, error report)
GET  /api/ingestion/history  — recent ingestion batches + statuses
GET  /api/ingestion/{id}/status — live status of one batch
GET  /api/ingestion/{id}/errors  — downloadable error report
POST /api/ingestion/{id}/retry  — admin: re-trigger the pipeline
"""

from __future__ import annotations

import csv
import io
import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse

from app.core import audit
from app.core.rbac import require_permission
from app.core.security import CurrentUser
from app.schemas.datasets import dataset_names
from app.services import ingestion

router = APIRouter(prefix="/ingestion", tags=["ingestion"])

MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MB


@router.post("/upload")
async def upload_csv(
    file: UploadFile = File(...),
    dataset: str = Form(...),
    user: CurrentUser = Depends(require_permission("ingestion:create")),
):
    """Validate + land an uploaded CSV; trigger the medallion pipeline."""
    if dataset not in dataset_names():
        raise HTTPException(
            status_code=400,
            detail=f"Unknown dataset '{dataset}'. Valid: {', '.join(dataset_names())}",
        )
    raw = await file.read()
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File larger than 20 MB")
    if not raw:
        raise HTTPException(status_code=400, detail="Empty file")

    rows, header = ingestion.parse_csv_upload(dataset, raw)
    result = ingestion.submit_batch(
        dataset, rows, source=f"csv_upload:{file.filename}", user=user,
        skip_existing_keys=True,
    )
    result["header"] = header
    audit.audit(
        user.user_id, user.role, "ingestion:upload",
        resource=dataset, detail=f"file={file.filename} batch={result.get('batch_id')}",
    )
    return result


@router.get("/history")
def history(
    dataset: str | None = None,
    limit: int = 50,
    user: CurrentUser = Depends(require_permission("ingestion:read")),
):
    return {"batches": ingestion.history_log(dataset=dataset, limit=limit)}


@router.get("/{batch_id}/status")
def status(batch_id: str, user: CurrentUser = Depends(require_permission("ingestion:read"))):
    return ingestion.batch_status(batch_id)


@router.get("/{batch_id}/errors")
def errors_report(batch_id: str, user: CurrentUser = Depends(require_permission("ingestion:read"))):
    """Downloadable CSV error report for a batch (validation errors and
    duplicates), for the Upload Center's error download feature."""
    batch = ingestion.batch_status(batch_id)
    detail = batch.get("error_detail")

    def generate():
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["batch_id", "dataset", "status", "rows_total",
                         "rows_valid", "rows_rejected", "detail"])
        writer.writerow([
            batch.get("batch_id"), batch.get("dataset"), batch.get("status"),
            batch.get("rows_total"), batch.get("rows_valid"), batch.get("rows_rejected"),
            str(detail or ""),
        ])
        yield buffer.getvalue()

    return StreamingResponse(
        generate(),
        media_type="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=ingestion_errors_{batch_id}.csv"
        },
    )


@router.post("/{batch_id}/retry")
def retry(batch_id: str, user: CurrentUser = Depends(require_permission("ingestion:retry"))):
    """Re-trigger the pipeline for a failed batch (admin only)."""
    result = ingestion.retry_batch(batch_id, user)
    audit.audit(
        user.user_id, user.role, "ingestion:retry",
        resource=batch_id, detail=f"run={result.get('job_run_id')}",
    )
    return result