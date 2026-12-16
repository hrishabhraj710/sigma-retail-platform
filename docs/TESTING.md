# SIGMA — Testing Guide

## 1. Backend Tests (Pytest)
```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
```
6 tests covering Phases 1–3: auth, JWT `token_version` revocation, production `SECRET_KEY` guard, RBAC, CSV/XLSX ingestion, validation, idempotency, SKU matching, analytics, forecasting (`insufficient_history`), risk detection, replenishment, suppliers, POs, approvals, GRN partial/final/duplicate/over-receipt guards, inventory movement ledger, and cross-tenant isolation.

## 2. Frontend Unit/Flow Tests (Vitest)
```powershell
cd frontend
npm run build
npm test
```
5 tests covering unauthenticated redirect, protected routes, dashboard empty/error states, and Data Centre import flow.

## 3. Browser End-to-End Tests (Playwright Chromium)
Start backend (`uvicorn app.main:app --port 8000`) and frontend (`npx vite --port 5173`), then:
```powershell
cd frontend
npx playwright test --reporter=list
```
Runs `e2e/sigma.spec.ts` in headless Chromium across the complete multi-tenant, multi-outlet, ingestion, SKU matching, intelligence, procurement, GRN, and tenant-isolation journey.

## 4. PostgreSQL Note
PostgreSQL/Docker is not installed on the local development host, so local test runs executed against SQLite via SQLAlchemy 2.x. Run `alembic upgrade head` and `pytest -v` against PostgreSQL before production cutover.
