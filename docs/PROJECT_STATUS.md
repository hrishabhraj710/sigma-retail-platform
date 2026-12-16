# SIGMA — Project Status

**Current Phase:** Phase 2 — Working Retail Intelligence Engine (Implemented & Tested)  
**Historical Reference:** `C:\Users\hrish\Documents\LEANSIX\` (preserved read-only)

## Implemented & Verified
- **Phase 1 Foundation & Hardening:**
  - Multi-tenant data model with Alembic migrations `c2b3d3d0085e` and `f051fa256a4a`.
  - JWT auth with `token_version` revocation on signout, bcrypt password hashing, server-side RBAC, production `SECRET_KEY` safety check, security headers, and atomic import confirmation concurrency guard.
  - Multi-outlet & product management + reusable CSV/XLSX ingestion engine (`product_master`, `historical_sales`, `current_inventory`) with idempotent re-imports and CSV error report export.
- **Phase 2 Retail Intelligence Engine:**
  - **SKU Matching & Data Quality (`sku_mappings`):** Captures unmatched SKUs during validation, suggests fuzzy matches, and provides UI review (`approve`/`reject`) while preserving original source records.
  - **Retail Analytics Engine:** Computes daily/weekly SKU sales, outlet totals, avg daily demand, current stock position, days of inventory remaining, and stock indicators from real DB records.
  - **Demand Forecasting:** Moving Average & Simple Exponential Smoothing across 7/14/30-day horizons; explicitly flags `insufficient_history` (<7 active sale days) without fabricating forecasts.
  - **Inventory Risk Detection:** Detects `stockout`, `overstock`, `slow_moving`, `sales_spike`, `sales_drop`, and `insufficient_data` with severity, supporting metrics, and reason.
  - **Replenishment Recommendations:** Explainable reorder quantity calculation using forecast demand, current stock, configurable safety stock, lead time, and MOQ; human-only `approve`/`dismiss` (no autonomous PO or stock mutation).
  - **Intelligence Command Centre UI:** Real DB-backed dashboard, Analytics & Forecasts, Replenishment, and SKU Matching pages.

## Known Limitations / Environment Notes
- **PostgreSQL / Docker unavailable locally:** Local migrations and tests ran against SQLite via SQLAlchemy 2.x dialect-agnostic types (`GUID`, `JSONType`). `docker-compose.yml` and `psycopg` are configured for PostgreSQL/Supabase deployment, and `alembic upgrade head` + `pytest` should be executed against PostgreSQL in CI or a Postgres-enabled host.
- **Browser Playwright E2E:** Backend API E2E (`pytest`) and Frontend Vitest tests passed; live browser Playwright E2E was not run.
