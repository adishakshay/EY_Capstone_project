#!/usr/bin/env python3
"""npm audit gate for the EDUNEX CI security job.

Reads `npm audit --package-lock-only --json` output plus the project's
package-lock.json, computes the PRODUCTION dependency closure from the
lockfile, and fails ONLY when a HIGH/CRITICAL vulnerability affects a
production dependency. Dev-only and low/moderate findings are reported as
informational warnings and never fail the gate.

Why this exists: npm's --omit=dev is unreliable with --package-lock-only
(the whole lockfile tree can be audited regardless), which made the gate
fail on dev-toolchain findings. The prod/dev split is therefore computed
here, from the lockfile itself.

Usage (from apps/edunex/frontend):
    npm audit --package-lock-only --json --no-fund > npm-audit.json || true
    python3 ../../../scripts/npm_audit_gate.py \
        --audit npm-audit.json --lock package-lock.json

Exit codes: 0 = no HIGH/CRITICAL in production deps, 1 = gate tripped
(a package name + advisory links are printed, never any secret).
"""
from __future__ import annotations

import argparse
import json
import sys

FAIL_SEVERITIES = {"high", "critical"}


def resolve(packages: dict, name: str) -> dict | None:
    """Resolve a package name to its lockfile entry (nearest-wins nesting)."""
    if f"node_modules/{name}" in packages:
        return packages[f"node_modules/{name}"]
    cands = sorted(
        (k for k in packages if k.endswith(f"/node_modules/{name}")), key=len
    )
    return packages[cands[0]] if cands else None


def prod_closure(lock: dict) -> set:
    """All package names transitively reachable from the root's
    (non-dev) dependencies, following each entry's own 'dependencies'.
    Unknown/unresolvable names are included (fail-closed classification)."""
    packages = lock.get("packages", {})
    root = packages.get("", {})
    closure: set = set()
    queue = list(root.get("dependencies", {}))
    while queue:
        name = queue.pop()
        if name in closure:
            continue
        closure.add(name)  # counted as prod even if entry missing (fail-closed)
        entry = resolve(packages, name)
        if entry:
            for dep in entry.get("dependencies", {}):
                if dep not in closure:
                    queue.append(dep)
    return closure


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--audit", required=True, help="npm audit JSON output")
    ap.add_argument("--lock", required=True, help="package-lock.json")
    a = ap.parse_args()

    lock = json.load(open(a.lock))
    closure = prod_closure(lock)
    print("Production dependency closure: %d packages." % len(closure))

    audit = json.load(open(a.audit))
    vulns = audit.get("vulnerabilities", {}) or {}
    if not vulns:
        print("npm audit: no vulnerabilities reported. Gate passed.")
        return 0

    prod_hits, dev_hits, low_hits = [], [], []
    for name, v in vulns.items():
        sev = (v.get("severity") or "").lower()
        advisory = v.get("via", [])
        links = [
            x.get("url") for x in advisory if isinstance(x, dict) and x.get("url")
        ]
        fix = v.get("fixAvailable")
        if sev in FAIL_SEVERITIES:
            if name in closure:
                prod_hits.append((name, sev, links, fix))
            else:
                dev_hits.append((name, sev, links, fix))
        else:
            low_hits.append((name, sev, links, fix))

    for name, sev, links, fix in low_hits:
        print("::warning::[npm] %s (%s, dev/prod: %s) — fix available: %s" % (
            name, sev, "prod" if name in closure else "dev-only", bool(fix)))
    for name, sev, links, fix in dev_hits:
        print("::warning::[npm] DEV-ONLY %s vulnerability: %s — not deployed to "
              "users (build tooling). Fix available: %s. Recommended: "
              "npm update locally." % (sev.upper(), name, bool(fix)))
        for l in links:
            print("::warning::[npm] advisory: %s" % l)

    if prod_hits:
        print("::error::[npm] HIGH/CRITICAL vulnerabilities in PRODUCTION dependencies:")
        for name, sev, links, fix in prod_hits:
            print("::error::[npm] %s — severity %s — fix available: %s" % (name, sev.upper(), bool(fix)))
            for l in links:
                print("::error::[npm] advisory: %s" % l)
        print("::error::[npm] Gate tripped: %d production HIGH/CRITICAL finding(s). "
              "Bump the affected package(s) and regenerate package-lock.json." % len(prod_hits))
        return 1

    print("npm audit gate PASSED: no HIGH/CRITICAL vulnerabilities in the production "
          "dependency tree (%d informational findings, %d dev-only high/critical)." % (len(low_hits), len(dev_hits)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
