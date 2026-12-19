#!/usr/bin/env python3
"""Emit GitHub Actions annotations for a pip-audit report.

Reads pip-audit's JSON output (and, when the audit could not complete, the
raw log) and prints ::error:: workflow commands naming every vulnerable
package, advisory ID, and fixed versions. Purely a reporter: it never
changes the audit verdict — the CI step exits with pip-audit's own code.

Usage:
    python3 scripts/pip_audit_report.py \
        --json security-reports/pip-audit.json \
        --log security-reports/pip-audit.log
"""
import argparse
import json
import sys


def emit(message: str) -> None:
    # Annotations must be single-line; bound the length defensively.
    print(f"::error::{' '.join(message.split())[:250]}")


def report_vulnerabilities(json_path: str) -> tuple[int, bool]:
    """Print one annotation per vulnerability. Returns (count, parseable)."""
    try:
        with open(json_path) as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return 0, False
    count = 0
    for dep in data.get("dependencies", []):
        for vuln in dep.get("vulns", []):
            fixes = ",".join(vuln.get("fix_versions", []) or []) or "none listed"
            aliases = [a for a in vuln.get("aliases", []) if a != vuln.get("id")]
            alias_note = f" [{aliases[0]}]" if aliases else ""
            emit(
                f"[pip] {dep.get('name')}=={dep.get('version')} — "
                f"{vuln.get('id')}{alias_note} (fix: {fixes})"
            )
            count += 1
    return count, True


def report_log_tail(log_path: str, lines: int = 25) -> None:
    """Surface pip-audit's own output when no report could be produced."""
    try:
        with open(log_path, errors="replace") as handle:
            tail = [ln for ln in (line.rstrip() for line in handle) if ln][-lines:]
    except OSError:
        return
    for ln in tail:
        emit(f"[pip-audit] {ln}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", default="security-reports/pip-audit.json")
    parser.add_argument("--log", default="security-reports/pip-audit.log")
    args = parser.parse_args()

    found, parseable = report_vulnerabilities(args.json)
    if not parseable:
        # pip-audit errored before producing a report; show why.
        report_log_tail(args.log)
    return 0


if __name__ == "__main__":
    sys.exit(main())
