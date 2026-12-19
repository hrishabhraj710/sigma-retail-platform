"""Lock down Supabase public schema tables.

Revision ID: e3b9a7d2c1f4
Revises: c8f2a1b3d4e5
Create Date: 2026-12-19 02:00:00.000000

FastAPI connects with the owner/postgres role, so it keeps full access.
The anon/authenticated PostgREST roles lose direct table access. Only the two
global catalogue tables remain publicly readable, with explicit RLS policies.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "e3b9a7d2c1f4"
down_revision: Union[str, None] = "c8f2a1b3d4e5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TENANT_TABLES = [
    "audit_events",
    "automation_rules",
    "automation_run_logs",
    "data_sources",
    "demand_forecasts",
    "goods_received_items",
    "goods_received_notes",
    "import_errors",
    "import_jobs",
    "import_staged_rows",
    "inventory_batches",
    "inventory_movements",
    "inventory_risks",
    "inventory_snapshots",
    "outlets",
    "product_images",
    "products",
    "purchase_order_items",
    "purchase_orders",
    "replenishment_recommendations",
    "sales_transaction_items",
    "sales_transactions",
    "sku_mappings",
    "supplier_products",
    "suppliers",
    "tenants",
    "users",
]

CATALOG_TABLES = ["catalog_products", "catalog_product_images"]


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    tenant_sql = ", ".join("'" + t + "'" for t in TENANT_TABLES)
    catalog_sql = ", ".join("'" + t + "'" for t in CATALOG_TABLES)
    op.execute(f"""
    DO $$
    DECLARE
        t text;
        has_anon boolean;
        has_auth boolean;
    BEGIN
        SELECT to_regrole('anon') IS NOT NULL, to_regrole('authenticated') IS NOT NULL
        INTO has_anon, has_auth;

        FOR t IN SELECT unnest(ARRAY[{tenant_sql}]) LOOP
            IF to_regclass('public.' || t) IS NOT NULL THEN
                EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t);
                EXECUTE format('REVOKE ALL ON TABLE public.%I FROM PUBLIC', t);
                IF has_anon THEN
                    EXECUTE format('REVOKE ALL ON TABLE public.%I FROM anon', t);
                END IF;
                IF has_auth THEN
                    EXECUTE format('REVOKE ALL ON TABLE public.%I FROM authenticated', t);
                END IF;
            END IF;
        END LOOP;

        FOR t IN SELECT unnest(ARRAY[{catalog_sql}]) LOOP
            IF to_regclass('public.' || t) IS NOT NULL THEN
                EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t);
                EXECUTE format('REVOKE ALL ON TABLE public.%I FROM PUBLIC', t);
                IF has_anon THEN
                    EXECUTE format('REVOKE ALL ON TABLE public.%I FROM anon', t);
                    EXECUTE format('GRANT SELECT ON TABLE public.%I TO anon', t);
                END IF;
                IF has_auth THEN
                    EXECUTE format('REVOKE ALL ON TABLE public.%I FROM authenticated', t);
                    EXECUTE format('GRANT SELECT ON TABLE public.%I TO authenticated', t);
                END IF;
                IF NOT EXISTS (
                    SELECT 1 FROM pg_policies
                    WHERE schemaname = 'public' AND tablename = t AND policyname = 'sigma_catalog_public_read'
                ) THEN
                    EXECUTE format(
                        'CREATE POLICY sigma_catalog_public_read ON public.%I FOR SELECT TO anon, authenticated USING (true)',
                        t
                    );
                END IF;
            END IF;
        END LOOP;
    END $$;
    """)
    op.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM PUBLIC")
    op.execute("DO $$ BEGIN IF to_regrole('anon') IS NOT NULL THEN ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM anon; END IF; END $$;")
    op.execute("DO $$ BEGIN IF to_regrole('authenticated') IS NOT NULL THEN ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM authenticated; END IF; END $$;")


def downgrade() -> None:
    # Re-enabling public access is intentionally not automatic: restoring the
    # pre-hardening exposure would be unsafe. Re-run upgrade() to re-apply.
    return None
