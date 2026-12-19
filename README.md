# SIGMA — AI-Powered Retail Operations Intelligence Platform

SIGMA is a FastAPI + React retail operations platform for inventory, procurement, sales intelligence, imports, and outlet management.

## Stack (free / open-source)
- Frontend: React + Vite + TypeScript + Tailwind CSS
- Backend: FastAPI + SQLAlchemy + Alembic + Pydantic
- Database: PostgreSQL (Supabase free tier suitable)
- Auth: JWT (email/password), tenant isolation, RBAC
- Deployment: Render (backend free web service), Vercel (frontend free project)

## Repository Notes
This repository already contained a more advanced SIGMA Phase 1–5 implementation. The PostgreSQL-only hardening was reconciled on top of that existing history; existing functionality was preserved.

## Local development
PostgreSQL is required for deployment/production. SQLite is allowed only for local tests/development.

Copy .env.example to .env, set a real DATABASE_URL, then:

`powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\alembic upgrade head
.\.venv\Scripts\python -m app.seed
.\.venv\Scripts\uvicorn app.main:app --reload --port 8000
`

Frontend:

`powershell
cd frontend
npm install
npm run dev
`

Set VITE_API_BASE_URL=http://127.0.0.1:8000 for local development; when unset, the dev proxy handles /api.

## Tests
`powershell
cd backend
.\.venv\Scripts\python -m pytest -q
cd frontend
npm run build
`

## Production / deployment

### Database (Supabase free PostgreSQL)
1. Create/select a Supabase project.
2. Use the **Session pooler** connection string (IPv4 friendly) with ?sslmode=require.
3. Set DATABASE_URL in Render; never commit it.

Required backend env vars:
- DATABASE_URL — PostgreSQL connection string (postgresql+psycopg://...)
- SECRET_KEY / JWT_SECRET — strong random secret (>=32 chars)
- APP_ENV=production (or ENVIRONMENT=production)
- ENVIRONMENT=production
- CORS_ORIGINS — comma-separated frontend origin(s)

### Backend (Render free web service)
ender.yaml defines:
- Build: pip install --prefer-binary -r requirements.txt
- Start: lembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 
- Health check: /health
- Health endpoint verifies the API process + PostgreSQL connectivity and never returns credentials.

### Frontend (Vercel free project)
- Root: rontend
- Build: 
pm run build
- Output: dist
- Env var: VITE_API_BASE_URL=https://<render-backend-url>
- rontend/vercel.json provides SPA rewrites.

## Demo data
Production demo seeding is explicit and idempotent (python -m app.demo_seed) to avoid corrupting real data. It creates 100+ outlets/products (synthetic demo data) when run intentionally. The existing seed scripts were preserved.

## API overview
- Auth: /api/v1/auth/signin, /api/v1/auth/signup, /api/v1/auth/me
- Dashboard: /api/v1/dashboard/...
- Products, imports, procurement, intelligence, phase5: /api/v1/...
- Health: /health

## Notes / limits
- No live POS provider integration is configured; integration endpoints are architecture-ready.
- Camera barcode scanning requires HTTPS or localhost and browser permission.
- Secrets are supplied via environment variables/platform secret stores; no .env files are committed.
