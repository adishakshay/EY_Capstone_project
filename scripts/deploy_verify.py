#!/usr/bin/env python3
"""Wait for a Databricks Apps deployment to complete, then verify it.

Usage (deploy job):
    python3 scripts/deploy_verify.py --app-name "$DATABRICKS_APP_NAME" \
        --expect-source "/Workspace/Users/${DATABRICKS_CLIENT_ID}/edunex-ci/source-${GITHUB_SHA}"

Expects the `databricks` CLI on PATH, authenticated via environment
(DATABRICKS_HOST / DATABRICKS_CLIENT_ID / DATABRICKS_CLIENT_SECRET).
Never prints credentials. Appends a summary to $GITHUB_STEP_SUMMARY.

The expected deployment is identified by its workspace SOURCE PATH (which
embeds the commit SHA), NOT by creation time: `databricks apps deploy`
already waits for SUCCEEDED before returning, so the deployment's
create_time is always before this script starts — a time-window match would
dead-loop until the timeout.

Exit codes: 0 = expected deployment active + app reachable, 1 = failed / timed out.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

TERMINAL_OK = "SUCCEEDED"
TERMINAL_BAD = {"FAILED", "CANCELED"}
# A login-gated Databricks App is healthy if the platform serves it (2xx) or
# asks for authentication (3xx redirect / 401 / 403). 5xx or unreachable = bad.
REACHABLE = {200, 201, 204, 301, 302, 303, 307, 308, 401, 403}
POLL_SECONDS = 10
HEALTH_ATTEMPTS = 6
HEALTH_INTERVAL = 10


def sh_json(*args: str) -> dict:
    r = subprocess.run(["databricks", *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(
            "databricks %s failed (rc=%d): %s"
            % (" ".join(args), r.returncode, r.stderr.strip()[:400])
        )
    return json.loads(r.stdout)


def matches(cand: dict, expect_source: str) -> bool:
    """True when the deployment object is the one this run created."""
    if not cand:
        return False
    if expect_source:
        return cand.get("source_code_path") == expect_source
    return True  # no expectation: any active deployment


def health_check(url: str) -> tuple[bool, str]:
    """Bounded readiness probe; accepts login-gated responses."""
    last = "n/a"
    for attempt in range(1, HEALTH_ATTEMPTS + 1):
        try:
            req = urllib.request.Request(
                url, method="GET", headers={"User-Agent": "edunex-ci-healthcheck"}
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                last = resp.status
        except urllib.error.HTTPError as e:
            last = e.code
        except Exception as e:
            print("  health attempt %d/%d could not reach %s: %s" % (attempt, HEALTH_ATTEMPTS, url, e))
            time.sleep(HEALTH_INTERVAL)
            continue
        if last in REACHABLE:
            return True, "OK (HTTP %d — app reachable; login-gated responses accepted)" % last
        print("  health attempt %d/%d got HTTP %s from %s" % (attempt, HEALTH_ATTEMPTS, last, url))
        time.sleep(HEALTH_INTERVAL)
    return False, "unreachable (last HTTP %s)" % last


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--app-name", required=True)
    ap.add_argument(
        "--expect-source",
        default="",
        help="workspace source path of the deployment this run created (embeds $GITHUB_SHA)",
    )
    ap.add_argument("--timeout-minutes", type=int, default=10)
    a = ap.parse_args()

    start = dt.datetime.now(dt.timezone.utc)
    deadline = start + dt.timedelta(minutes=a.timeout_minutes)
    active = None
    label = a.expect_source or "any active deployment"
    print(
        "Waiting up to %d min for deployment of '%s' from source: %s"
        % (a.timeout_minutes, a.app_name, label)
    )
    while dt.datetime.now(dt.timezone.utc) < deadline:
        app = sh_json("apps", "get", a.app_name, "--output", "JSON")
        pending = app.get("pending_deployment")
        cand = app.get("active_deployment") or {}

        if matches(cand, a.expect_source):
            state = ((cand.get("status") or {}).get("state")) or ""
            print("  active deployment %s -> %s" % (cand.get("deployment_id"), state))
            if state == TERMINAL_OK:
                active = cand
                break
            if state in TERMINAL_BAD:
                print("::error::Deployment %s state: %s" % (cand.get("deployment_id"), state))
                return 1
        elif pending and matches(pending, a.expect_source):
            print(
                "  pending deployment %s -> %s ..."
                % (
                    pending.get("deployment_id"),
                    ((pending.get("status") or {}).get("state")) or "PENDING",
                )
            )
        elif pending:
            print(
                "  other deployment pending (%s); waiting for our deployment ..."
                % pending.get("source_code_path")
            )
        else:
            print("  expected deployment not active yet ...")
        time.sleep(POLL_SECONDS)

    if active is None:
        print(
            "::error::Timed out after %d minutes waiting for the expected deployment "
            "(source: %s). Check the app's deployment history in the Databricks workspace UI."
            % (a.timeout_minutes, label)
        )
        return 1

    url = sh_json("apps", "get", a.app_name, "--output", "JSON").get("url", "")
    health = "skipped (no URL returned)"
    if url:
        ok, health = health_check(url)
        if not ok:
            print("::error::Health check failed: %s (%s)" % (health, url))
            return 1

    summary = [
        "## EDUNEX deployment",
        "",
        "- **App**: `%s`" % a.app_name,
        "- **Deployment**: `%s` — **%s**" % (active.get("deployment_id"), TERMINAL_OK),
        "- **Source path**: `%s`" % active.get("source_code_path"),
        "- **App URL**: %s" % url,
        "- **Health check**: %s" % health,
        "- **Commit**: `%s`" % os.environ.get("GITHUB_SHA", "n/a"),
    ]
    print("\n" + "\n".join(summary))
    sf = os.environ.get("GITHUB_STEP_SUMMARY")
    if sf:
        with open(sf, "a") as f:
            f.write("\n".join(summary) + "\n")
    print("\n✅ Deployment SUCCEEDED — application URL: %s" % url)
    return 0


if __name__ == "__main__":
    sys.exit(main())
