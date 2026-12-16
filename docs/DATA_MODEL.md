# SIGMA — Canonical Data Model

All operational tables carry `tenant_id` (UUID FK to `tenants.id`) and enforce server-side tenant scoping.

| Table | Purpose | Key Constraints / Idempotency |
|---|---|---|
| `tenants` | Retail business workspace | PK `id` |
| `users` | Authenticated workspace users & roles | Unique `email`, FK `tenant_id` |
| `outlets` | Physical retail stores | Unique `(tenant_id, outlet_code)` |
| `products` | Canonical SKU catalogue | Unique `(tenant_id, sku)` |
| `sales_transactions` | POS/billing transaction headers | Unique `(tenant_id, outlet_id, source_system, source_transaction_id)` |
| `sales_transaction_items` | Line items per transaction | Unique `(tenant_id, transaction_id, product_id)` |
| `inventory_snapshots` | Outlet×SKU stock-on-hand snapshots | Unique `(tenant_id, outlet_id, product_id, snapshot_timestamp, source_system)` |
| `data_sources` | Configured ingestion channels | FK `tenant_id` |
| `import_jobs` | Upload metadata, SHA-256, counts, timing | Index `(tenant_id, file_sha256)` |
| `import_staged_rows` | Staged raw & normalised rows prior to confirm | Index `(tenant_id, import_job_id, row_number)` |
| `import_errors` | Row-level validation errors, warnings, duplicates | Index `(tenant_id, import_job_id)` |
| `audit_events` | Immutable workspace & import audit log | Index `(tenant_id, created_at)` |
