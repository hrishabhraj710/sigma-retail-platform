# SIGMA — Agent Handover (Phase 1 → Phase 2)

## Current State
Phase 1 Foundation & Retail Data Ingestion is implemented and tested in `C:\Users\hrish\.gemini\antigravity\scratch\sigma`.

## Recommended Phase 2 Starting Point
1. **Provision PostgreSQL / Supabase** using `docker-compose.yml` or managed Supabase Postgres and run `alembic upgrade head` against it.
2. **SKU & Store Matching Enhancement (Workflow 3):** Add supplier-item mappings and human-review queue for uncertain SKU matches.
3. **Demand Forecasting (Workflow 5 / `D4`):** Implement `StatsForecast` / `Scikit-learn` SKU×outlet baseline forecast jobs using `sales_transactions` + `sales_transaction_items`, keeping observed actuals strictly separated from estimates/forecasts.
4. **Inventory Risk Detection & Smart Replenishment (Workflows 6–7 / `D5–D7`):** Build deterministic stockout/overstock detection and explainable reorder recommendations routed through human-only approval (`D9–D10`).
