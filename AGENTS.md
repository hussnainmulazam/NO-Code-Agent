# AGENTS.md

## Working Rules

1. **Do only what each prompt asks.** Stay strictly within the scope of the current request; do not add extra features, refactors, or unrequested files.
2. **One step at a time.** Complete the current step and wait for confirmation before starting the next.
3. **Stop after each step.** End every step with:
   - The list of changed files.
   - How to test the changes.
4. **Ask before adding packages.** Do not install or add new dependencies (npm, pip, etc.) without asking first.
5. **Never touch secrets.** Do not read, print, commit, or modify `.env` files, API keys, credentials, or secrets.
6. **No fake data.** Do not hardcode mock/fake data in application code or pretend mocked outputs are real.
7. **Say `BLOCKED` when stuck.** If missing information, permissions, credentials, or an external dependency prevents progress, stop and report `BLOCKED` with the reason.
8. **Never claim untested things work.** Only report tests, builds, or behaviors as passing if you ran them after the final edit and observed them pass.

## Tech Stack

- **Frontend:** Next.js, TypeScript, Tailwind CSS, shadcn/ui
- **Backend API:** FastAPI, SQLModel, Alembic
- **Database & Auth:** Supabase Postgres, Supabase Auth
- **Agent Runtime:** LangGraph

## Added Packages

### Backend (`backend/pyproject.toml`, installed via `uv add`)
- `psycopg[binary]` (`>=3.3.9`) — PostgreSQL driver for SQLModel, Alembic, and LangGraph Postgres checkpointer
- `pyjwt[crypto]` (`>=2.15.1`) — Verify Supabase Auth JWTs (HS256 and JWKS asymmetric keys)
- `langgraph` (`>=1.2.24`) — Stateful agent workflow graph execution and human-approval interrupts
- `langgraph-checkpoint-postgres` (`>=3.2.1`) — Persist paused LangGraph run state in Postgres (`PostgresSaver`)
- `cryptography` (`>=50.0.2`) — Fernet symmetric encryption for stored OAuth tokens and connector secrets
- `httpx` (`>=0.29.0`) — Async HTTP client for OpenRouter model routing, Google OAuth/APIs, and allowlisted HTTP tool calls

### Frontend (`frontend/package.json`, installed via `npm install`)
- `@supabase/supabase-js` (`^2.119.2`) — Supabase client for Auth and session management
- `@supabase/ssr` (`^0.12.7`) — Server/middleware cookie-based Supabase Auth helpers for Next.js App Router
- `@playwright/test` (`^1.59.1` or installed devDependency) — End-to-end browser testing for signup, agent creation, runs, and approvals

