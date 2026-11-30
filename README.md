# Handoff — No-Code AI Agent Builder Platform

Approval-first AI workflow builder: teams describe a job in plain language, the platform runs it through typed tools, pauses for human approval on risky steps, and logs every action and cost.

## Architecture

```mermaid
flowchart TD
  Web["Next.js App (frontend/)"] --> Api["FastAPI API (backend/)"]
  Api --> Db["Supabase Postgres + Storage"]
  Api --> Queue["Postgres Job Queue (SKIP LOCKED)"]
  Queue --> Worker["Background Worker"]
  Worker --> Runtime["LangGraph Runtime + Postgres Checkpointer"]
  Runtime --> Tools["Typed Tools (Gmail, Sheets, HTTP, Email)"]
  Runtime --> Router["Model Router (OpenRouter + Fallback)"]
  Runtime --> Db
```

## Structure

- `frontend/` — Next.js, TypeScript, Tailwind CSS, shadcn/ui
- `backend/` — FastAPI, SQLModel, Alembic, pytest

## Setup

### 1. Environment variables

Copy the example environment files and fill in your values:

```bash
cp frontend/.env.example frontend/.env.local
cp backend/.env.example backend/.env
```

#### Environment variable reference (names only)

| Side | Variable | Purpose |
| --- | --- | --- |
| Frontend | `NEXT_PUBLIC_API_URL` | Base URL of the FastAPI backend |
| Frontend | `NEXT_PUBLIC_SUPABASE_URL` | Supabase project URL |
| Frontend | `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Supabase public anon key |
| Frontend | `NEXT_PUBLIC_APP_URL` | Public URL used for `sitemap.xml` |
| Backend | `APP_ENV` | Environment name (`development`, `production`) |
| Backend | `DATABASE_URL` | Supabase Postgres pooler connection string |
| Backend | `SUPABASE_URL` | Supabase project URL |
| Backend | `SUPABASE_ANON_KEY` | Supabase anon key |
| Backend | `SUPABASE_SERVICE_ROLE_KEY` | Supabase service role key |
| Backend | `CORS_ORIGINS` | Allowed frontend origins |

### 2. Backend (`backend/`)

```bash
cd backend
uv venv --python 3.14
uv pip install -e ".[dev]"
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8000
```

Run backend tests:

```bash
cd backend
uv run pytest
```

### 3. Frontend (`frontend/`)

```bash
cd frontend
npm install
npm run dev
```

Run frontend checks:

```bash
cd frontend
npx tsc --noEmit
npm run lint
npm run build
```

## Deployment

1. **Database (Supabase Postgres):** Run `alembic upgrade head` against `DATABASE_URL` before starting the API or worker.
2. **Backend API & Worker (Container host):** Deploy two processes from `backend/` using the same image and environment variables:
   - API process: `uvicorn app.main:app --host 0.0.0.0 --port 8000` with health check `GET /health`.
   - Worker process: background worker polling the Postgres job queue.
   - Set `CORS_ORIGINS` to your production Vercel frontend URL.
3. **Frontend (Vercel):** Set the root directory to `frontend/`, configure `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, and `NEXT_PUBLIC_APP_URL`, and deploy.
