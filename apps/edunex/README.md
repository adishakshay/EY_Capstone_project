# EDUNEX — AI-Powered Smart Education Platform

React (Vite + TypeScript) frontend + FastAPI backend, deployed as a
**Databricks App** over the existing smart education medallion data
(`smart_education.education`), PDF RAG (Vector Search) and Genie.

## Architecture

* **Frontend** — React 18, TanStack Query, react-hook-form + zod, Tailwind,
  Recharts. Built to `frontend/dist` and served by the backend (single
  origin in production).
* **Backend** — FastAPI (`backend/app`), JWT auth (bcrypt against
  `smart_education.education.users`), RBAC with 4 roles, server-side
  parameterised SQL on the SQL warehouse.
* **Data** — every write goes through pydantic-validated async ingestion
  (batch CSVs in `/Volumes/smart_education/education/raw/ingestion`), then
  the existing end-to-end pipeline job (bronze → silver → gold).
* **AI** — Gemini RAG learning assistant (`/api/ai/ask`) and Genie analytics
  assistant (`/api/genie/ask`); SQL shown to admins only.

## Roles (RBAC)

| Role | Scope |
| --- | --- |
| SUPER_ADMIN | Everything, incl. user/settings management |
| ADMIN | All academic + ops surfaces (users, audit, pipeline, ingestion) |
| FACULTY | Own courses: attendance, exams, results, assignments, materials |
| STUDENT | Own records: profile, progress, materials (approved), submissions |

The backend is the security boundary — the frontend only hides UI.

## Sample login accounts

The login page prefills one demo account per role (role selector on the
login screen enforces the match server-side):

| Role | Login (username / password) |
| --- | --- |
| ADMIN | `admin@edunex.com` / `Admin@1234` |
| FACULTY | `faculty1@edunex.com` / `Faculty@1234` (linked to FAC001) |
| STUDENT | `student001@edunex.com` / `Student@1234` (linked to STU0001) |

User management: **ADMIN** can create faculty and student logins
(Users page); **FACULTY** can create student logins only.

Additional seeded accounts (3 per role, same script, bcrypt hashes,
idempotent):

| Role | Logins (username / password) |
| --- | --- |
| SUPER_ADMIN | `superadmin1` / `edunexSuperAdmin1!` · `superadmin2` / `edunexSuperAdmin2!` · `superadmin3` / `edunexSuperAdmin3!` |
| ADMIN | `admin1` / `edunexAdmin1!` · `admin2` / `edunexAdmin2!` · `admin3` / `edunexAdmin3!` |
| FACULTY | `faculty1` / `edunexFaculty1!` · `faculty2` / `edunexFaculty2!` · `faculty3` / `edunexFaculty3!` |
| STUDENT | `student1` / `edunexStudent1!` · `student2` / `edunexStudent2!` · `student3` / `edunexStudent3!` |

FACULTY/STUDENT accounts are linked to the first existing faculty/student
records in the silver layer, so row-scoping works immediately. **Change or
remove these accounts before any real deployment.**

Seed them:

```bash
cd backend && python -m scripts.seed_users   # or --dry-run first
```

## Local development

```bash
# Backend (uvicorn --reload, reads backend/.env)
cd backend && pip install -r requirements.txt
cp .env.example .env   # fill in real values
uvicorn app.main:app --reload --port 8000

# Frontend (Vite dev server, proxies /api)
cd frontend && npm install && npm run dev   # http://localhost:5173

# Tests (pure unit tests, no Databricks needed)
cd backend && pytest tests -q
```

## Production build & deploy (Databricks Apps)

```bash
# 1. Build the frontend
cd frontend && npm run build          # -> frontend/dist

# 2. Deploy the app (secrets come from pdf-rag-secrets scope)
databricks apps deploy edunex --source-file-path deployment/app.yaml
```

`deployment/app.yaml` injects `JWT_SECRET` (secret `pdf-rag-secrets/jwt-secret`)
and `GEMINI_API_KEY` (secret `pdf-rag-secrets/gemini-api-key`); the app
service principal's OAuth M2M credentials are injected by the platform.

## Configuration

All settings are environment variables — see `backend/.env.example`.
Key ones: `JWT_SECRET`, `DB_HTTP_PATH`, `DATABRICKS_HOST` (auto in Apps),
`EDUNEX_PIPELINE_JOB_ID`, `EDUNEX_RAG_INDEX`, `EDUNEX_GENIE_SPACE_ID`,
`GEMINI_API_KEY`.

## Tests

`backend/tests/` — pure pytest suites: RBAC matrix locks (per-role grants
and denials), auth/JWT (round-trip, expiry, wrong secret, lockout), and
dataset-model validation (marks bounds, grade derivation, date rules,
category enums). Run with `pytest tests -q`; no Databricks connection needed.


## Deployment & CI/CD

The app deploys from the `main` branch of this repository (`apps/edunex`).
A GitHub Actions workflow (`.github/workflows/deploy.yml`) runs
`databricks apps deploy edunex --git-branch main --git-source-code-path apps/edunex --mode SNAPSHOT`
on every push to `main` that touches `apps/edunex/**`, using the repo
secrets `DATABRICKS_HOST` and `DATABRICKS_TOKEN`.
The `backup-previous` branch preserves the prior live state (commit d40b6aa)
for rollback.

## Health & observability

`GET /health` reports config readiness; every request is logged as one
structured JSON line (user, path, status, duration — no payloads, no PII).

CI/CD Test
