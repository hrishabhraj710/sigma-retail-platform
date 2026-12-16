# SIGMA — Production Deployment, Migration & Rollback Guide

## 1. Environment Variables
| Variable | Required | Description |
|---|---|---|
| `APP_ENV` | Yes | `production` (enforces strong `SECRET_KEY`, disables demo seed) |
| `SECRET_KEY` | Yes | Random >=32-character secret for JWT signing |
| `DATABASE_URL` | Yes | `postgresql+psycopg://USER:PASS@HOST:5432/DB` (or Supabase connection string) |
| `CORS_ORIGINS` | Yes | Comma-separated allowed frontend origins |
| `MAX_UPLOAD_SIZE_BYTES` | No | Default `10485760` (10 MiB) |
| `MAX_IMPORT_ROWS` | No | Default `50000` |
| `UPLOAD_STORAGE_DIR` | No | Persistent volume path for raw uploaded files |
| `VITE_API_BASE_URL` | Frontend | Public URL of FastAPI backend (e.g. `https://api.sigma.example.com`) |

## 2. Database Setup & Migrations (PostgreSQL)
```bash
cd backend
alembic upgrade head
```
- **Health check:** `GET /health` returns `{"status":"ok","service":"sigma-api","env":"production"}`.
- **Backup:** Schedule daily `pg_dump -Fc "$DATABASE_URL" -f sigma_backup_$(date +%F).dump`.
- **Restore:** `pg_restore --clean --if-exists -d "$DATABASE_URL" sigma_backup_YYYY-MM-DD.dump`.

## 3. Backend Deployment (Render / Docker)
- **Render:** Use `render.yaml` Blueprint (`buildCommand` installs dependencies, `startCommand` runs `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`).
- **Docker:** `docker build -t sigma-api ./backend && docker run -p 8000:8000 --env-file .env sigma-api`.

## 4. Frontend Deployment (Vercel)
- Root directory: `frontend/`
- Build command: `npm run build`
- Output directory: `dist`
- `frontend/vercel.json` handles SPA client-side routing rewrites.
- Set `VITE_API_BASE_URL` in Vercel project environment variables.

## 5. Rollback Procedure
1. **Application rollback:** Re-deploy previous Render/Vercel release tag.
2. **Schema rollback (if needed):** `alembic downgrade -1` (or restore latest `pg_dump` snapshot before re-deploying previous release).
