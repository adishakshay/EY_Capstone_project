"""Make the backend package importable for tests regardless of invocation
directory (pytest adds the tests dir to sys.path; the app package lives one
level up). Loads backend/.env when present so JWT_SECRET etc. are set."""

from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

# Optional local .env (never required by the tests).
try:
    from dotenv import load_dotenv
    load_dotenv(BACKEND / ".env")
except ImportError:
    pass

# Tests must never pick up a real workspace accidentally.
os.environ.setdefault("JWT_SECRET", "test-secret-only")
