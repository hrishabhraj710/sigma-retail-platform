# SIGMA — Architecture

SIGMA is implemented as a **modular monolith** aligned with `ADR-001`–`ADR-014` from the historical LEANSIX baseline.

## Backend (`backend/app/`)
- `core/`: Settings (`pydantic-settings`), SQLAlchemy 2.x engine/session with dialect-agnostic `GUID` and `JSONType`, JWT/bcrypt security, structured logging.
- `models/`: `tenants`, `users`, `outlets`, `products`, `sales_transactions`, `sales_transaction_items`, `inventory_snapshots`, `data_sources`, `import_jobs`, `import_errors`, `import_staged_rows`, `audit_events`.
- `api/routes/`: Versioned HTTP/JSON endpoints under `/api/v1` (`auth`, `tenants`, `outlets`, `products`, `imports`, `dashboard`, `integrations`).
- `ingestion/`: Reusable pipeline separated into `parsers/` (CSV/XLSX), `mappers/` (canonical schema & synonyms), `validators/` (row-level rules & idempotency checks), and `processors/` (atomic commit & CSV error export).

## Frontend (`frontend/src/`)
- React 18 + Vite + TypeScript + Tailwind CSS + React Router v6 + TanStack Query + Zod.
- Protected routes via `AuthProvider` and `ProtectedRoute`.
- Dedicated pages: `OverviewPage`, `OutletsPage`, `ProductsPage`, `DataCentrePage`, `ImportHistoryPage`, `SettingsPage`.
