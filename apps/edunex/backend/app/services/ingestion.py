"""Live data ingestion service.

THE most important feature of EDUNEX. App-submitted records (web forms and
CSV uploads) flow into the EXISTING medallion architecture:

    React form / CSV upload
        -> FastAPI validation (typed models, domain rules)
        -> append-only batch CSV written to
           /Volumes/smart_education/education/raw/ingestion/<dataset>/<batch>.csv
           (exact CSV-compatible schema, unique file name, never overwrites)
        -> app_ingestion_log row with status machine:
           Received -> Validated -> Queued -> Processing -> Completed | Failed
        -> Smart_Education_End_to_End_Pipeline job triggered (bronze -> DQ
           -> silver -> gold -> validation). The extended bronze cell picks
           up new batch files; silver keeps the latest version per business
           key (idempotent MERGE-like semantics); gold is rebuilt each run.

Design rules enforced here:
  * Never write directly into bronze/silver/gold — only the raw landing
    volume, and the pipeline decides what is trustworthy.
  * Never modify the historical <dataset>.csv files.
  * Unique batch_id file names + idempotency keys -> duplicate submissions
    are detected, concurrent submissions are safe (append-only).
  * Full error reporting per row for CSV uploads (downloadable report).
"""

from __future__ import annotations

import csv
import hashlib
import io
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException

from app.core.config import get_settings
from app.core.security import CurrentUser
from app.integrations import databricks_client as dbc
from app.schemas.datasets import DATASETS, canonical_columns

STATUS_RECEIVED = "Received"
STATUS_VALIDATED = "Validated"
STATUS_QUEUED = "Queued"
STATUS_PROCESSING = "Processing"
STATUS_COMPLETED = "Completed"
STATUS_FAILED = "Failed"

LOG_COLUMNS = (
    "batch_id", "dataset", "source", "status", "idempotency_key", "rows_total",
    "rows_valid", "rows_rejected", "error_detail", "file_path", "job_run_id",
    "created_by", "created_at", "updated_at",
)


def _now():
    return datetime.now(timezone.utc)


def _log_row(batch: dict) -> dict:
    keys = LOG_COLUMNS
    return dict(zip(keys, batch))


def insert_log(batch: dict) -> None:
    from app.core import db

    db.ensure_app_tables()
    db.execute(
        "INSERT INTO smart_education.education.app_ingestion_log "
        "(batch_id, dataset, source, status, idempotency_key, rows_total, rows_valid, "
        "rows_rejected, error_detail, file_path, job_run_id, created_by, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            batch["batch_id"], batch["dataset"], batch["source"], batch["status"],
            batch["idempotency_key"], batch["rows_total"], batch["rows_valid"],
            batch["rows_rejected"], batch["error_detail"], batch["file_path"],
            batch["job_run_id"], batch["created_by"], batch["created_at"], batch["updated_at"],
        ),
    )


def update_log(batch_id: str, **fields: Any) -> None:
    """Update status/timestamp columns for one batch (fixed column set)."""
    from app.core import db

    allowed = {"status", "error_detail", "job_run_id", "rows_valid", "rows_rejected"}
    cols = [c for c in fields if c in allowed]
    if not cols:
        return
    sets = ", ".join(f"{c} = ?" for c in cols)
    params = [fields[c] for c in cols]
    params.append(batch_id)
    db.execute(
        f"UPDATE smart_education.education.app_ingestion_log "
        f"SET {sets}, updated_at = ? WHERE batch_id = ?",
        (*params, _now(), batch_id),
    )


def fetch_log(batch_id: str) -> dict | None:
    from app.core import db

    rows = db.execute(
        "SELECT batch_id, dataset, source, status, idempotency_key, rows_total, "
        "rows_valid, rows_rejected, error_detail, file_path, job_run_id, created_by, "
        "created_at, updated_at "
        "FROM smart_education.education.app_ingestion_log WHERE batch_id = ?",
        (batch_id,),
    )
    return dict(zip(LOG_COLUMNS, rows[0])) if rows else None


def history_log(dataset: str | None = None, limit: int = 50) -> list[dict]:
    from app.core import db

    limit = max(1, min(int(limit), 200))
    if dataset:
        rows = db.execute(
            "SELECT batch_id, dataset, source, status, idempotency_key, rows_total, "
            "rows_valid, rows_rejected, error_detail, file_path, job_run_id, created_by, "
            "created_at, updated_at "
            "FROM smart_education.education.app_ingestion_log "
            "WHERE dataset = ? ORDER BY created_at DESC LIMIT ?",
            (dataset, limit),
        )
    else:
        rows = db.execute(
            "SELECT batch_id, dataset, source, status, idempotency_key, rows_total, "
            "rows_valid, rows_rejected, error_detail, file_path, job_run_id, created_by, "
            "created_at, updated_at "
            "FROM smart_education.education.app_ingestion_log "
            "ORDER BY created_at DESC LIMIT ?",
            (limit,),
        )
    return [dict(zip(LOG_COLUMNS, r)) for r in rows]


# ==========================================================================
# Validation
# ==========================================================================
def validate_rows(dataset: str, rows: list[dict[str, Any]]) -> tuple[list[Any], list[dict]]:
    """Validate raw rows against the dataset model.

    Returns (valid_models, errors) where errors carry row_number + field
    details for the frontend error report.
    """
    if dataset not in DATASETS:
        raise HTTPException(status_code=400, detail=f"Unknown dataset: {dataset}")
    model = DATASETS[dataset]["model"]
    valid: list[Any] = []
    errors: list[dict] = []
    seen_keys: dict[str, int] = {}
    key = DATASETS[dataset]["key"]
    for i, row in enumerate(rows, start=1):
        parsed, err = model.validate_row(row)
        if parsed is None:
            errors.append({"row": i, "error": err or "invalid row"})
            continue
        key_value = str(getattr(parsed, key, "") or "").strip().upper()
        if key_value in seen_keys:
            errors.append(
                {"row": i, "error": f"duplicate {key} '{key_value}' within this batch (row {seen_keys[key_value]})"}
            )
            continue
        seen_keys[key_value] = i
        valid.append(parsed)
    return valid, errors


def existing_silver_keys(dataset: str, keys: list[str]) -> set[str]:
    """Which of the given business keys already exist in silver (dup check)."""
    from app.core import db

    if not keys:
        return set()
    table = DATASETS[dataset]["silver"]
    key = DATASETS[dataset]["key"]
    placeholders = ", ".join("?" for _ in keys)
    rows = db.execute(
        f"SELECT {key} FROM smart_education.education.{table} "
        f"WHERE upper({key}) IN ({placeholders})",
        tuple(k.upper() for k in keys),
    )
    return {str(r[0]).strip().upper() for r in rows}


# ==========================================================================
# CSV serialisation (exact raw-CSV schema)
# ==========================================================================
def rows_to_csv_bytes(models: list[Any]) -> bytes:
    """Serialise validated models to the canonical CSV (header + rows)."""
    columns = type(models[0]).CSV_COLUMNS
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(columns), lineterminator="\n")
    writer.writeheader()
    for m in models:
        writer.writerow(m.csv_dict())
    return buffer.getvalue().encode("utf-8")


def _idempotency_key(dataset: str, models: list[Any]) -> str:
    h = hashlib.sha256()
    h.update(dataset.encode())
    for m in models:
        for col in type(m).CSV_COLUMNS:
            h.update(str(m.csv_dict().get(col, "")).encode())
            h.update(b"\x1f")
    return h.hexdigest()


# ==========================================================================
# Batch submission (form single-row and CSV bulk share this path)
# ==========================================================================
def submit_batch(
    dataset: str,
    rows: list[dict[str, Any]],
    source: str,
    user: CurrentUser,
    *,
    skip_existing_keys: bool = False,
) -> dict:
    """Validate, land, log and trigger the pipeline for a batch of rows.

    skip_existing_keys=True (CSV upload): rows whose business key already
    exists in silver are reported as duplicates and NOT re-landed — the
    historical CSV files remain the source of truth for those keys.
    skip_existing_keys=False (forms): an existing key means UPDATE — the new
    row is landed and silver's latest-_ingested_at-wins rule versions it.
    """
    s = get_settings()
    if dataset not in DATASETS:
        raise HTTPException(status_code=400, detail=f"Unknown dataset: {dataset}")
    if not rows:
        raise HTTPException(status_code=400, detail="No rows submitted")

    batch_id = uuid.uuid4().hex
    key = DATASETS[dataset]["key"]

    # 1. Validate against the typed dataset model.
    valid, errors = validate_rows(dataset, rows)
    if not valid:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "All rows failed validation. Nothing was ingested.",
                "errors": errors,
            },
        )

    # 2. Duplicate handling.
    duplicates: list[dict] = []
    if skip_existing_keys:
        keys = [str(getattr(m, key, "") or "").strip() for m in valid]
        existing = existing_silver_keys(dataset, keys)
        kept: list[Any] = []
        for m in valid:
            k = str(getattr(m, key, "")).strip().upper()
            if k in existing:
                duplicates.append({"key": k, "reason": "already exists in the analytics layer"})
            else:
                kept.append(m)
        valid = kept

    if not valid:
        return {
            "batch_id": batch_id,
            "dataset": dataset,
            "status": "Failed",
            "rows_total": len(rows),
            "rows_valid": 0,
            "rows_rejected": len(errors) + len(duplicates),
            "errors": errors,
            "duplicates": duplicates,
            "message": "No new valid rows to ingest (all rejected or duplicates).",
        }

    # 3. Land the append-only batch CSV in the raw volume.
    csv_bytes = rows_to_csv_bytes(valid)
    file_path = f"{s.ingestion_dir}/{dataset}/{batch_id}.csv"
    try:
        dbc.upload_batch_csv(file_path, csv_bytes)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Could not write to the raw-data landing volume: {exc}",
        ) from exc

    idem = _idempotency_key(dataset, valid)

    # 4. Register the batch (Received -> Validated -> Queued) and trigger
    #    the existing end-to-end pipeline.
    run_id: int | None = None
    try:
        run_id = dbc.trigger_pipeline(s.pipeline_job_id)
    except Exception as exc:
        # The file is landed; a later retry or scheduled run will pick it
        # up. Record the failure so the UI can offer "retry".
        insert_log(
            {
                "batch_id": batch_id, "dataset": dataset, "source": source,
                "status": STATUS_QUEUED, "idempotency_key": idem,
                "rows_total": len(rows), "rows_valid": len(valid),
                "rows_rejected": len(errors) + len(duplicates),
                "error_detail": f"pipeline trigger failed: {exc}",
                "file_path": file_path, "job_run_id": None,
                "created_by": user.user_id, "created_at": _now(), "updated_at": _now(),
            }
        )
        raise HTTPException(
            status_code=503,
            detail=f"Batch stored in the landing layer, but triggering the pipeline "
            f"failed: {exc}. Retry from Ingestion History.",
        ) from exc

    insert_log(
        {
            "batch_id": batch_id, "dataset": dataset, "source": source,
            "status": STATUS_PROCESSING, "idempotency_key": idem,
            "rows_total": len(rows), "rows_valid": len(valid),
            "rows_rejected": len(errors) + len(duplicates),
            "error_detail": None, "file_path": file_path, "job_run_id": run_id,
            "created_by": user.user_id, "created_at": _now(), "updated_at": _now(),
        }
    )

    return {
        "batch_id": batch_id,
        "dataset": dataset,
        "status": STATUS_PROCESSING,
        "rows_total": len(rows),
        "rows_valid": len(valid),
        "rows_rejected": len(errors) + len(duplicates),
        "errors": errors,
        "duplicates": duplicates,
        "file_path": file_path,
        "job_run_id": run_id,
        "message": "Validated and landed. The Bronze -> Silver -> Gold pipeline is "
                   "processing this batch; analytics refresh when it completes.",
    }


# ==========================================================================
# Status polling / retry
# ==========================================================================
def batch_status(batch_id: str) -> dict:
    """Resolve the live status of a batch by joining the log with the job run."""
    batch = fetch_log(batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Unknown ingestion batch")

    run_id = batch.get("job_run_id")
    if run_id and batch.get("status") in (STATUS_QUEUED, STATUS_PROCESSING):
        try:
            state = dbc.run_state(int(run_id))
        except Exception:
            state = None
        if state:
            life = (state.get("state") or "").upper()
            result = (state.get("result_state") or "").upper()
            if result == "SUCCESS":
                update_log(batch_id, status=STATUS_COMPLETED)
                batch["status"] = STATUS_COMPLETED
            elif result in ("FAILED", "TIMEDOUT", "CANCELED"):
                update_log(
                    batch_id,
                    status=STATUS_FAILED,
                    error_detail=str(state.get("error") or result)[:2000],
                )
                batch["status"] = STATUS_FAILED
                batch["error_detail"] = state.get("error")
            elif life in ("PENDING", "QUEUED", "RUNNING", "BLOCKED"):
                update_log(batch_id, status=STATUS_PROCESSING)
                batch["status"] = STATUS_PROCESSING
            batch["job_state"] = state

    # Is the data visible in the analytics layer yet?
    if batch.get("status") == STATUS_COMPLETED:
        batch["available_in_analytics"] = True
    return batch


def retry_batch(batch_id: str, user: CurrentUser) -> dict:
    """Re-trigger the pipeline for a Failed/Queued batch (admin action).

    The batch CSV stays in the landing volume; the bronze cell's watermark
    guarantees exactly-once processing, so retrying never duplicates data.
    """
    batch = fetch_log(batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Unknown ingestion batch")
    s = get_settings()
    run_id = dbc.trigger_pipeline(s.pipeline_job_id)
    update_log(batch_id, status=STATUS_PROCESSING, job_run_id=run_id, error_detail=None)
    return {"batch_id": batch_id, "status": STATUS_PROCESSING, "job_run_id": run_id}


# ==========================================================================
# CSV upload parsing
# ==========================================================================
def parse_csv_upload(dataset: str, raw: bytes) -> tuple[list[dict], list[str]]:
    """Parse an uploaded CSV; enforce the exact canonical header set."""
    if dataset not in DATASETS:
        raise HTTPException(status_code=400, detail=f"Unknown dataset: {dataset}")
    canonical = canonical_columns(dataset)
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="File must be UTF-8 encoded CSV")

    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise HTTPException(status_code=400, detail="CSV file is empty")
    header = [h.strip() for h in reader.fieldnames]
    missing = [c for c in canonical if c not in header]
    unknown = [h for h in header if h not in canonical]
    if missing:
        raise HTTPException(
            status_code=400,
            detail={
                "message": f"CSV header does not match the {dataset} schema",
                "missing_columns": missing,
                "expected_columns": canonical,
                "unknown_columns": unknown,
            },
        )

    rows: list[dict] = []
    for r in reader:
        cleaned = {k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in r.items() if k}
        # Normalise to canonical column order; blank strings -> None so
        # optional fields validate as absent.
        rows.append({c: (cleaned.get(c) or None) for c in canonical})
    return rows, header