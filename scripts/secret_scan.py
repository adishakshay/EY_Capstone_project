#!/usr/bin/env python3
"""EDUNEX repository secret scanner (CI security job).

Stdlib-only pattern scan of all tracked text files. Exits 1 when a potential
secret is detected, 0 when clean. Output is always redacted — file, line and
rule name only; secret values are never printed.

Allowlisted as safe: build artifacts, lockfiles, vendored dependencies,
bcrypt password hashes (one-way), and obvious placeholder/template values.
"""
from __future__ import annotations

import argparse
import os
import re
import sys

RULES = [
    ("jwt-token", re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")),
    ("github-pat", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("github-fine-grained-pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("databricks-pat", re.compile(r"\bdapi[A-Za-z0-9]{20,}\b")),
    ("aws-access-key-id", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}\b")),
    ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{10,}\b")),
    ("openai-style-key", re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}\b")),
    ("private-key-block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    (
        "generic-secret-assignment",
        re.compile(
            r"(?i)\b(?:api[_-]?key|secret|token|passwd|password)\b\s*[:=]\s*['\"]?[A-Za-z0-9_/\.\-=]{24,}"
        ),
    ),
]

SKIP_DIRS = {
    ".git", "node_modules", "__pycache__", ".pytest_cache",
    ".venv", "venv", "dist", "build", "target",
}
SKIP_FILES = {"package-lock.json", "pnpm-lock.yaml", "yarn.lock", "poetry.lock"}
SKIP_SUFFIXES = (
    ".tsbuildinfo", ".pyc", ".map", ".min.js", ".lock", ".zip",
    ".png", ".jpg", ".jpeg", ".gif", ".ico", ".svg",
    ".woff", ".woff2", ".ttf", ".eot", ".pdf",
)
MAX_FILE_BYTES = 2_000_000

SAFE_VALUE_PATTERNS = [
    re.compile(r"^\$2[aby]\$"),  # bcrypt hash — one-way, not a recoverable secret
    re.compile(r"(?i)^(change.?me|your[-_]|placeholder|example|dummy|xxx|sample|test[-_]?secret|not[-_]?a[-_]?secret|localonly)"),
    re.compile(r"<[^>]+>"),  # <placeholder> templates
    re.compile(r"\$\{[^}]*\}"),  # ${VAR} templates
]


def is_safe(value: str) -> bool:
    return any(p.search(value) for p in SAFE_VALUE_PATTERNS)


def scan_file(path: str) -> list:
    findings = []
    try:
        with open(path, "r", errors="ignore") as f:
            text = f.read()
    except OSError:
        return findings
    for name, rx in RULES:
        for m in rx.finditer(text):
            value = m.group(0)
            if is_safe(value):
                continue
            line = text.count("\n", 0, m.start()) + 1
            preview = value[:4] + "…REDACTED"
            findings.append("  %s:%d  [%s]  %s" % (path, line, name, preview))
    return findings


def iter_files(root: str):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fn in sorted(filenames):
            if fn in SKIP_FILES or fn.endswith(SKIP_SUFFIXES):
                continue
            p = os.path.join(dirpath, fn)
            if os.path.isfile(p) and os.path.getsize(p) <= MAX_FILE_BYTES:
                yield os.path.relpath(p, root)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    a = ap.parse_args()
    findings = []
    n = 0
    for p in iter_files(a.root):
        n += 1
        findings += scan_file(os.path.join(a.root, p))
    print("Secret scan: %d files scanned (root: %s)." % (n, a.root))
    if findings:
        print("::error::Potential secrets detected (values redacted):")
        for f in findings:
            print(f)
        print(
            "::error::%d potential secret(s) found. Remove them, rotate any "
            "exposed credentials, then push again." % len(findings)
        )
        return 1
    print("Secret scan: clean — no potential secrets detected.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
