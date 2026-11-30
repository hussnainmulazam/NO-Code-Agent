# Deployment Guide

## 1. Database & Auth (Supabase)

1. Create a Supabase project (or separate `staging` and `production` projects).
2. Enable **Supabase Auth** (email/password) and copy:
   - `SUPABASE_URL`
   - `SUPABASE_ANON_KEY`
   - `SUPABASE_SERVICE_ROLE_KEY`
   - `DATABASE_URL` (use the **Transaction/Session Pooler** URI for serverless/container connections).
3. Run database migrations before starting the API or worker:
   ```bash
   cd backend
   uv run alembic upgrade head
   ```

## 2. Backend API & Worker (Separate Containers)

Use `backend/Dockerfile` on an affordable container host (for example Railway, Render, Fly.io, or a VPS with Docker):

1. **API Container**
   - Build context: `backend/`
   - Start command: `uvicorn app.main:app --host 0.0.0.0 --port 8000`
   - Health check path: `GET /health` (expects HTTP 200 `{"status":"ok"}`)
   - Port: `8000`
   - Env vars: `APP_ENV`, `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `CORS_ORIGINS` (set to your exact frontend domain, e.g. `https://app.yourdomain.com`).
2. **Worker Container**
   - Build context: `backend/` (same image)
   - Start command: `python -m app.worker`
   - Env vars: identical to the API container (except `CORS_ORIGINS` is not needed).
3. **Domain & HTTPS (API)**
   - Attach `api.yourdomain.com` to the API container service in your host dashboard; TLS/HTTPS certificates are provisioned automatically.

## 3. Frontend (Vercel)

1. Import the repository in Vercel and set **Root Directory** to `frontend`.
2. Add environment variables for **Preview (Staging)** and **Production**:
   - `NEXT_PUBLIC_API_URL` (e.g. `https://api.yourdomain.com`)
   - `NEXT_PUBLIC_SUPABASE_URL`
   - `NEXT_PUBLIC_SUPABASE_ANON_KEY`
   - `NEXT_PUBLIC_APP_URL` (e.g. `https://app.yourdomain.com`)
3. Add your custom domain (`app.yourdomain.com`) in Vercel -> Domains and point your DNS `CNAME` / `A` record. Vercel provisions HTTPS automatically.

## 4. GitHub Actions CI/CD Pipeline

Workflow: `.github/workflows/ci-cd.yml`

1. In GitHub -> **Settings -> Environments**, create two environments:
   - `staging`
   - `production` — enable **Required reviewers** and add yourself so production deploys require manual approval.
2. Add Repository Secrets:
   - `VERCEL_TOKEN`, `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID`
   - `STAGING_BACKEND_DEPLOY_HOOK`, `PROD_BACKEND_DEPLOY_HOOK`
3. Every push to `main` runs `test-backend` (`pytest`) and `test-frontend` (`tsc`, `lint`, `build`), deploys to `staging`, and waits for your manual approval before deploying to `production`.

## 5. Uptime Check & Failed-Run Alert

Workflow: `.github/workflows/uptime-and-alerts.yml` (runs every 15 minutes):

1. Set Repository Secrets:
   - `FRONTEND_URL` (e.g. `https://app.yourdomain.com`)
   - `API_HEALTH_URL` (e.g. `https://api.yourdomain.com/health`)
   - `API_FAILED_RUNS_URL` (optional, e.g. `https://api.yourdomain.com/runs?status=failed&since=15m`)
   - `MONITORING_API_KEY` (workspace API key for the failed-runs check)
   - `ALERT_WEBHOOK_URL` (Slack/Discord/webhook URL to receive failure alerts)

## 6. Rollback Plan

If a production deploy introduces a regression:

1. **Frontend (Vercel):** Open Vercel -> Deployments -> select the previous healthy deployment -> click **Promote to Production** (instant rollback).
2. **Backend API & Worker:** Roll back both containers to the previous container image tag / deployment in your container host dashboard (zero-downtime switch).
3. **Database Migrations:**
   - Before running destructive migrations, take a Supabase point-in-time / manual backup.
   - To revert the latest migration:
     ```bash
     cd backend
     uv run alembic downgrade -1
     ```
   - If data was corrupted, restore from the Supabase backup snapshot.
