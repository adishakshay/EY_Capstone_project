"""Databricks SDK / control-plane client for EDUNEX.

Wraps the three control-plane integrations the app needs:
  * Files API        — append-only batch CSV upload into the UC volume
  * Jobs 2.1 API     — trigger + monitor Smart_Education_End_to_End_Pipeline
  * AI Search client — reuse the existing PDF RAG vector index

Authentication is server-side (app service principal OAuth M2M, or PAT for
local dev). Credentials never reach the browser.
"""

from __future__ import annotations

import io
import logging
from functools import lru_cache

from app.core.config import get_settings

log = logging.getLogger("edunex.databricks")


@lru_cache(maxsize=1)
def workspace_client():
    """Cached WorkspaceClient bound to the server-side credentials."""
    from databricks.sdk import WorkspaceClient

    s = get_settings()
    kwargs = {"host": s.databricks_host} if s.databricks_host else {}
    if s.client_id and s.client_secret:
        kwargs.update(
            client_id=s.client_id, client_secret=s.client_secret, auth_type="oauth-m2m"
        )
    elif s.token:
        kwargs.update(token=s.token)
    else:
        raise RuntimeError(
            "No server-side Databricks credentials. Set DATABRICKS_CLIENT_ID/"
            "DATABRICKS_CLIENT_SECRET (app) or DATABRICKS_TOKEN (local dev)."
        )
    return WorkspaceClient(**kwargs)


# ---------------------------------------------------------------- volumes --
def upload_batch_csv(path: str, data: bytes) -> str:
    """Write one uniquely-named batch CSV into the raw landing volume.

    Never overwrites existing files: the caller passes a unique batch_id
    filename. Creates parent directories when needed.
    """
    w = workspace_client()
    # Files API understands /Volumes/... paths and auto-creates directories.
    w.files.upload(file_path=path, contents=io.BytesIO(data), overwrite=False)
    return path


# ------------------------------------------------------------------ jobs ---
def trigger_pipeline(job_id: int) -> int:
    """Run the existing medallion pipeline job; return the run_id."""
    w = workspace_client()
    response = w.jobs.run_now(job_id=job_id)
    run_id = response.response.run_id if hasattr(response, "response") else response.run_id
    log.info("Triggered pipeline job %s -> run_id %s", job_id, run_id)
    return int(run_id)


def run_state(run_id: int) -> dict:
    """Latest state of one job run: {state, result_state, error} (best effort)."""
    w = workspace_client()
    run = w.jobs.get_run(run_id=run_id)
    life = run.state.life_cycle_state.value if run.state else ""
    result = run.state.result_state.value if run.state and run.state.result_state else None
    error = None
    if run.state and getattr(run.state, "state_message", None):
        error = run.state.state_message
    return {"state": life, "result_state": result, "error": error}


def recent_runs(job_id: int, limit: int = 10) -> list[dict]:
    """Recent executions of the pipeline job for the monitoring page."""
    w = workspace_client()
    out: list[dict] = []
    try:
        runs = w.jobs.list_runs(job_id=job_id, limit=max(1, min(limit, 20)))
        for r in runs:
            out.append(
                {
                    "run_id": r.run_id,
                    "state": r.state.life_cycle_state.value if r.state else "",
                    "result_state": (
                        r.state.result_state.value
                        if r.state and r.state.result_state
                        else None
                    ),
                    "start_time": r.start_time,
                    "end_time": r.end_time,
                    "duration_ms": (r.end_time - r.start_time) if (r.start_time and r.end_time) else None,
                    "trigger": r.trigger.json() if getattr(r, "trigger", None) else None,
                }
            )
    except Exception:
        log.exception("list_runs failed for job %s", job_id)
    return out