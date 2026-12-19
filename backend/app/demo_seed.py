"""Realistic synthetic demo environment for SIGMA (105 products, 3 outlets, 4 suppliers, sales, inventory, intelligence, POs & GRNs)."""
import random
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.catalog import Product
from app.models.operations import InventorySnapshot, SalesTransaction, SalesTransactionItem
from app.models.procurement import Supplier, SupplierProduct
from app.models.tenant import Outlet, Tenant, User
from app.services.forecasting_engine import generate_forecasts
from app.services.intelligence_engine import (
    detect_inventory_risks,
    generate_replenishment_recommendations,
)
from app.services.procurement_service import (
    create_draft_po_from_recommendation,
    record_goods_receipt,
)

CATEGORIES = [
    ("Dairy & Eggs", "l", 60, 48),
    ("Staples & Grains", "kg", 110, 85),
    ("Beverages", "bottle", 45, 32),
    ("Snacks & Biscuits", "pack", 30, 22),
    ("Personal Care", "pcs", 95, 70),
    ("Home Care", "bottle", 140, 105),
]


def run_demo_seed() -> None:
    settings = get_settings()
    if settings.environment.lower() == "production" and not settings.SIGMA_SEED_DEMO:
        raise RuntimeError(
            "Refusing to run synthetic demo seed in production unless SIGMA_SEED_DEMO=true."
        )

    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.email == "demo.owner@example.com").first()
        if existing and db.query(Product).filter(Product.tenant_id == existing.tenant_id).count() >= 100:
            print("Demo environment (100+ SKUs) already seeded.")
            return

        if existing:
            tenant = db.query(Tenant).filter(Tenant.id == existing.tenant_id).first()
            user = existing
        else:
            tenant = Tenant(
                business_name="FreshMart Retail Chains (Synthetic Demo)",
                business_type="supermarket",
            )
            db.add(tenant)
            db.flush()
            user = User(
                tenant_id=tenant.id,
                name="Demo Owner",
                email="demo.owner@example.com",
                password_hash=hash_password("SigmaDemo123!"),
                role="owner",
                is_active=True,
            )
            db.add(user)
            db.flush()

        # 3 Outlets
        outlet_specs = [
            ("Andheri Flagship", "STR-01", "Mumbai"),
            ("Bandra Market", "STR-02", "Mumbai"),
            ("Kothrud Express", "STR-03", "Pune"),
        ]
        outlets = []
        for name, code, city in outlet_specs:
            o = (
                db.query(Outlet)
                .filter(Outlet.tenant_id == tenant.id, Outlet.outlet_code == code)
                .first()
            )
            if not o:
                o = Outlet(
                    tenant_id=tenant.id,
                    outlet_name=name,
                    outlet_code=code,
                    city=city,
                    status="active",
                )
                db.add(o)
                db.flush()
            outlets.append(o)

        # 105 Products
        products = []
        for i in range(1, 106):
            sku = f"SYN-{i:04d}"
            p = (
                db.query(Product)
                .filter(Product.tenant_id == tenant.id, Product.sku == sku)
                .first()
            )
            if not p:
                cat, uom, sell, cost = CATEGORIES[i % len(CATEGORIES)]
                p = Product(
                    tenant_id=tenant.id,
                    sku=sku,
                    barcode=f"8900000{i:05d}",
                    product_name=f"Synthetic {cat.split()[0]} Item {i:03d}",
                    category=cat,
                    brand=f"Brand-{(i % 5) + 1}",
                    unit_of_measure=uom,
                    selling_price=Decimal(str(sell + (i % 7) * 5)),
                    cost_price=Decimal(str(cost + (i % 7) * 4)),
                    status="active",
                    source_system="synthetic_seed",
                )
                db.add(p)
            products.append(p)
        db.flush()

        # 4 Suppliers
        sup_specs = [
            ("Sahyadri Agro Distributors", "SUP-01", 3),
            ("Metro FMCG Supply", "SUP-02", 4),
            ("Deccan Beverages Co", "SUP-03", 2),
            ("Apex Care Wholesale", "SUP-04", 5),
        ]
        suppliers = []
        for sname, scode, lead in sup_specs:
            s = (
                db.query(Supplier)
                .filter(Supplier.tenant_id == tenant.id, Supplier.supplier_code == scode)
                .first()
            )
            if not s:
                s = Supplier(
                    tenant_id=tenant.id,
                    supplier_name=sname,
                    supplier_code=scode,
                    payment_terms="Net 30",
                    default_lead_time_days=lead,
                    status="active",
                )
                db.add(s)
                db.flush()
            suppliers.append(s)

        for idx, p in enumerate(products):
            sup = suppliers[idx % len(suppliers)]
            exists_sp = (
                db.query(SupplierProduct)
                .filter(
                    SupplierProduct.tenant_id == tenant.id,
                    SupplierProduct.supplier_id == sup.id,
                    SupplierProduct.product_id == p.id,
                )
                .first()
            )
            if not exists_sp:
                db.add(
                    SupplierProduct(
                        tenant_id=tenant.id,
                        supplier_id=sup.id,
                        product_id=p.id,
                        unit_cost=p.cost_price,
                        lead_time_days=sup.default_lead_time_days,
                        moq=Decimal("5.00"),
                        is_preferred=True,
                    )
                )
        db.flush()

        # 14 days of Historical Sales & Inventory Snapshots across 3 outlets (first 30 SKUs actively traded)
        rng = random.Random(42)
        base_day = datetime.now(timezone.utc).replace(hour=11, minute=0, second=0, microsecond=0) - timedelta(days=15)
        for day_offset in range(14):
            ts = base_day + timedelta(days=day_offset)
            for o in outlets:
                tx_id = f"SYN-TX-{o.outlet_code}-{day_offset:02d}"
                exists_tx = (
                    db.query(SalesTransaction)
                    .filter(
                        SalesTransaction.tenant_id == tenant.id,
                        SalesTransaction.outlet_id == o.id,
                        SalesTransaction.source_transaction_id == tx_id,
                    )
                    .first()
                )
                if exists_tx:
                    continue
                tx = SalesTransaction(
                    tenant_id=tenant.id,
                    outlet_id=o.id,
                    source_system="synthetic_seed",
                    source_transaction_id=tx_id,
                    transaction_timestamp=ts,
                    total_amount=Decimal("0.00"),
                    status="completed",
                )
                db.add(tx)
                db.flush()
                total = Decimal("0.00")
                for p in products[:25]:
                    qty = Decimal(str(rng.randint(2, 12)))
                    lt = (qty * p.selling_price).quantize(Decimal("0.01"))
                    db.add(
                        SalesTransactionItem(
                            tenant_id=tenant.id,
                            transaction_id=tx.id,
                            product_id=p.id,
                            quantity=qty,
                            unit_price=p.selling_price,
                            discount=Decimal("0.00"),
                            line_total=lt,
                        )
                    )
                    total += lt
                tx.total_amount = total

        snap_ts = base_day + timedelta(days=14)
        for o in outlets:
            for idx, p in enumerate(products[:35]):
                exists_snap = (
                    db.query(InventorySnapshot)
                    .filter(
                        InventorySnapshot.tenant_id == tenant.id,
                        InventorySnapshot.outlet_id == o.id,
                        InventorySnapshot.product_id == p.id,
                        InventorySnapshot.snapshot_timestamp == snap_ts,
                    )
                    .first()
                )
                if not exists_snap:
                    qty = Decimal("6.00") if idx < 10 else (Decimal("500.00") if idx >= 25 else Decimal("45.00"))
                    db.add(
                        InventorySnapshot(
                            tenant_id=tenant.id,
                            outlet_id=o.id,
                            product_id=p.id,
                            quantity_on_hand=qty,
                            snapshot_timestamp=snap_ts,
                            source_system="synthetic_seed",
                        )
                    )
        db.commit()

        # Run Intelligence Engine + 1 Sample PO & GRN
        generate_forecasts(db, tenant_id=tenant.id, user_id=user.id, method="moving_average", horizon_days=14)
        detect_inventory_risks(db, tenant_id=tenant.id, user_id=user.id)
        recs = generate_replenishment_recommendations(db, tenant_id=tenant.id, user_id=user.id)
        if recs:
            from app.models.intelligence import ReplenishmentRecommendation
            import uuid
            rec = db.query(ReplenishmentRecommendation).filter(ReplenishmentRecommendation.id == uuid.UUID(recs[0]["id"])).first()
            if rec and rec.status == "pending":
                rec.status = "approved"
                db.commit()
                po = create_draft_po_from_recommendation(db, tenant_id=tenant.id, user_id=user.id, recommendation_id=rec.id)
                po.status = "approved"
                db.commit()
                record_goods_receipt(
                    db,
                    tenant_id=tenant.id,
                    user=user,
                    purchase_order_id=po.id,
                    idempotency_key=f"seed-grn-{po.id}",
                    items=[{"po_item_id": po.items[0].id, "accepted_qty": po.items[0].ordered_qty}],
                )
        print("Seeded synthetic SIGMA demo environment: 3 outlets, 105 products, 4 suppliers, sales, inventory, intelligence & PO/GRN.")
    finally:
        db.close()


if __name__ == "__main__":
    run_demo_seed()

