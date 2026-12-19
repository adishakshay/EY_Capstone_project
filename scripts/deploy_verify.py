#!/usr/bin/env python3
"""Wait for a Databricks Apps deployment to complete, then verify it.

Usage (deploy job):
    python3 scripts/deploy_verify.py --app-name "$DATABRICKS_APP_NAME"

Expects the `databricks` CLI on PATH, authenticated via environment
(DATABRICKS_HOST / DATABRICKS_CLIENT_ID / DATABRICKS_CLIENT_SECRET).
Never prints credentials. Appends a summary to $GITHUB_STEP_SUMMARY.

Exit codes: 0 = deployed and reachable, 1 = failed / timed out.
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


def sh_json(*args: str) -> dict:
    r = subprocess.run(["databricks", *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(
            "databricks %s failed (rc=%d): %s"
            % (" ".join(args), r.returncode, r.stderr.strip()[:400])
        )
    return json.loads(r.stdout)


def parse_ts(s: str) -> dt.datetime:
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--app-name", required=True)
    ap.add_argument("--timeout-minutes", type=int, default=15)
    a = ap.parse_args()

    start = dt.datetime.now(dt.timezone.utc)
    deadline = start + dt.timedelta(minutes=a.timeout_minutes)
    window = dt.timedelta(seconds=5)  # clock-skew tolerance

    active = None
    print("Waiting up to %d min for deployment of '%s' ..." % (a.timeout_minutes, a.app_name))
    while dt.datetime.now(dt.timezone.utc) < deadline:
        app = sh_json("apps", "get", a.app_name, "--output", "JSON")
        pending = app.get("pending_deployment")
        cand = app.get("active_deployment") or {}
        ct = cand.get("create_time")
        if pending is None and ct and parse_ts(ct) > start - window:
            state = ((cand.get("status") or {}).get("state")) or ""
            print("  active deployment %s -> %s" % (cand.get("deployment_id"), state))
            if state == TERMINAL_OK:
                active = cand
                break
            if state in TERMINAL_BAD:
                print("::error::Deployment %s state: %s" % (cand.get("deployment_id"), state))
                return 1
        else:
            print("  deployment in progress ...")
        time.sleep(15)

    if active is None:
        print(
            "::error::Timed out after %d minutes waiting for deployment completion. "
            "Check the app's deployment history in the Databricks workspace UI." % a.timeout_minutes
        )
        return 1

    app = sh_json("apps", "get", a.app_name, "--output", "JSON")
    url = app.get("url", "")
    health = "skipped (no URL returned)"
    if url:
        try:
            req = urllib.request.Request(url, method="GET", headers={"User-Agent": "edunex-ci-healthcheck"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                code = resp.status
        except urllib.error.HTTPError as e:
            code = e.code
        except Exception as e:
            print("::error::Health check could not reach %s: %s" % (url, e))
            return 1
        if code in REACHABLE:
            health = "OK (HTTP %d — app reachable; login-gated responses accepted)" % code
        else:
            print("::error::Health check got unexpected HTTP %d from %s" % (code, url))
            return 1

    summary = [
        "## EDUNEX deployment",
        "",
        "- **App**: `%s`" % a.app_name,
        "- **Deployment**: `%s` — **%s**" % (active.get("deployment_id"), TERMINAL_OK),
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
