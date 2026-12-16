# SIGMA — AI-Powered Retail Operations Intelligence Platform

Phase 1 Foundation & Retail Data Ingestion for organised mini-marts and small supermarket chains (2–20 outlets).

## Quick Start (Local Development)

### 1. Environment
Copy `.env.example` to `.env` if you want to customize settings (defaults work out of the box with local SQLite when PostgreSQL is not running).

### 2. Backend (FastAPI + Alembic)
```powershell
cd backend
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.seed
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```
API docs: http://127.0.0.1:8000/docs

### 3. Frontend (React + Vite + TypeScript)
```powershell
cd frontend
npm run dev
```
App URL: http://localhost:5173

### 4. PostgreSQL (Optional / Production)
```powershell
docker compose up -d postgres
# Set DATABASE_URL=postgresql+psycopg://sigma:sigma_dev_password@localhost:5432/sigma in .env
cd backend
.\.venv\Scripts\alembic.exe upgrade head
```

### 5. Running Tests
```powershell
# Backend
cd backend
.\.venv\Scripts\pytest.exe -v

# Frontend
cd frontend
npm run build
npm test
```
