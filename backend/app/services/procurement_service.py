import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.catalog import Product
from app.models.intelligence import ReplenishmentRecommendation
from app.models.operations import InventoryBatch, InventorySnapshot
from app.models.procurement import (
    GoodsReceivedItem,
    GoodsReceivedNote,
    InventoryMovement,
    PurchaseOrder,
    PurchaseOrderItem,
    Supplier,
    SupplierProduct,
)
from app.models.tenant import Outlet, User
from app.services.audit import record_audit_event


def _recompute_po_totals(po: PurchaseOrder) -> None:
    subtotal = sum((Decimal(item.line_total) for item in po.items), Decimal("0.00"))
    tax_rate = Decimal(po.tax_rate_percent or Decimal("0.00"))
    tax = (subtotal * tax_rate / Decimal("100")).quantize(Decimal("0.01"))
    po.subtotal_amount = subtotal
    po.tax_amount = tax
    po.total_amount = subtotal + tax


def create_purchase_order(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    outlet_id: uuid.UUID,
    supplier_id: uuid.UUID,
    items: List[Dict[str, Any]],
    expected_delivery_date: Optional[date] = None,
    tax_rate_percent: Decimal = Decimal("0.00"),
    notes: Optional[str] = None,
) -> PurchaseOrder:
    outlet = (
        db.query(Outlet)
        .filter(Outlet.id == outlet_id, Outlet.tenant_id == tenant_id)
        .first()
    )
    if not outlet:
        raise ValueError("Outlet not found in this workspace.")

    supplier = (
        db.query(Supplier)
        .filter(
            Supplier.id == supplier_id,
            Supplier.tenant_id == tenant_id,
            Supplier.status == "active",
        )
        .first()
    )
    if not supplier:
        raise ValueError("Active supplier not found in this workspace.")

    if not items:
        raise ValueError("Purchase order must include at least one line item.")

    po_count = db.query(PurchaseOrder).filter(PurchaseOrder.tenant_id == tenant_id).count()
    po_number = f"PO-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{po_count + 1:04d}"

    po = PurchaseOrder(
        tenant_id=tenant_id,
        outlet_id=outlet.id,
        supplier_id=supplier.id,
        po_number=po_number,
        status="draft",
        expected_delivery_date=expected_delivery_date
        or (datetime.now(timezone.utc).date() + timedelta(days=supplier.default_lead_time_days)),
        tax_rate_percent=tax_rate_percent,
        notes=notes,
        created_by_user_id=user_id,
    )
    db.add(po)
    db.flush()

    for line in items:
        pid = uuid.UUID(str(line["product_id"]))
        product = (
            db.query(Product)
            .filter(Product.id == pid, Product.tenant_id == tenant_id)
            .first()
        )
        if not product:
            raise ValueError(f"Product {pid} not found in this workspace.")
        qty = Decimal(str(line["ordered_qty"]))
        unit_cost = Decimal(str(line["unit_cost"]))
        if qty <= 0 or unit_cost < 0:
            raise ValueError("Ordered quantity must be > 0 and unit cost >= 0.")

        po_item = PurchaseOrderItem(
            tenant_id=tenant_id,
            purchase_order_id=po.id,
            product_id=product.id,
            replenishment_recommendation_id=line.get("replenishment_recommendation_id"),
            ordered_qty=qty,
            received_qty=Decimal("0.00"),
            unit_cost=unit_cost,
            line_total=(qty * unit_cost).quantize(Decimal("0.01")),
        )
        db.add(po_item)
        po.items.append(po_item)

    _recompute_po_totals(po)
    record_audit_event(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        action="po.created",
        entity_type="purchase_order",
        entity_id=str(po.id),
        metadata={"po_number": po.po_number, "total_amount": str(po.total_amount)},
    )
    db.commit()
    db.refresh(po)
    return po


def create_draft_po_from_recommendation(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    recommendation_id: uuid.UUID,
    supplier_id: Optional[uuid.UUID] = None,
    tax_rate_percent: Decimal = Decimal("0.00"),
) -> PurchaseOrder:
    rec = (
        db.query(ReplenishmentRecommendation)
        .filter(
            ReplenishmentRecommendation.id == recommendation_id,
            ReplenishmentRecommendation.tenant_id == tenant_id,
        )
        .first()
    )
    if not rec:
        raise ValueError("Replenishment recommendation not found.")
    if rec.status != "approved":
        raise ValueError("Only approved replenishment recommendations can generate a draft PO.")

    sp: Optional[SupplierProduct] = None
    if supplier_id:
        sp = (
            db.query(SupplierProduct)
            .filter(
                SupplierProduct.tenant_id == tenant_id,
                SupplierProduct.supplier_id == supplier_id,
                SupplierProduct.product_id == rec.product_id,
            )
            .first()
        )
    else:
        sp = (
            db.query(SupplierProduct)
            .filter(
                SupplierProduct.tenant_id == tenant_id,
                SupplierProduct.product_id == rec.product_id,
            )
            .order_by(SupplierProduct.is_preferred.desc())
            .first()
        )
        if sp:
            supplier_id = sp.supplier_id

    if not supplier_id:
        raise ValueError("No supplier specified or mapped for this product.")

    product = db.query(Product).filter(Product.id == rec.product_id).first()
    unit_cost = sp.unit_cost if sp else (product.cost_price if product else Decimal("0.00"))
    lead_days = sp.lead_time_days if sp else rec.lead_time_days

    return create_purchase_order(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        outlet_id=rec.outlet_id,
        supplier_id=supplier_id,
        items=[
            {
                "product_id": rec.product_id,
                "replenishment_recommendation_id": rec.id,
                "ordered_qty": rec.suggested_reorder_qty,
                "unit_cost": unit_cost,
            }
        ],
        expected_delivery_date=datetime.now(timezone.utc).date() + timedelta(days=lead_days),
        tax_rate_percent=tax_rate_percent,
        notes=f"Draft PO from approved replenishment recommendation {rec.id}",
    )


def record_goods_receipt(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    user: User,
    purchase_order_id: uuid.UUID,
    idempotency_key: str,
    items: List[Dict[str, Any]],
    allow_over_receipt: bool = False,
    notes: Optional[str] = None,
) -> GoodsReceivedNote:
    existing_grn = (
        db.query(GoodsReceivedNote)
        .filter(
            GoodsReceivedNote.tenant_id == tenant_id,
            GoodsReceivedNote.idempotency_key == idempotency_key,
        )
        .first()
    )
    if existing_grn:
        raise FileExistsError("Duplicate goods receipt detected (idempotency key already used).")

    po = (
        db.query(PurchaseOrder)
        .filter(
            PurchaseOrder.id == purchase_order_id,
            PurchaseOrder.tenant_id == tenant_id,
        )
        .first()
    )
    if not po:
        raise ValueError("Purchase order not found.")
    if po.status not in ("approved", "sent", "partially_received"):
        raise ValueError(f"Cannot receive goods for PO in '{po.status}' status.")

    if allow_over_receipt and user.role not in ("owner", "admin"):
        raise PermissionError("Only Owner or Admin can authorize over-receipt.")

    po_items = {item.id: item for item in po.items}
    grn_count = db.query(GoodsReceivedNote).filter(GoodsReceivedNote.tenant_id == tenant_id).count()
    grn_number = f"GRN-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{grn_count + 1:04d}"
    now = datetime.now(timezone.utc)

    with db.begin_nested():
        grn = GoodsReceivedNote(
            tenant_id=tenant_id,
            outlet_id=po.outlet_id,
            purchase_order_id=po.id,
            grn_number=grn_number,
            idempotency_key=idempotency_key,
            received_by_user_id=user.id,
            received_at=now,
            notes=notes,
        )
        db.add(grn)
        db.flush()

        for line in items:
            po_item_id = uuid.UUID(str(line["po_item_id"]))
            po_item = po_items.get(po_item_id)
            if not po_item:
                raise ValueError(f"PO item {po_item_id} does not belong to this PO.")

            accepted = Decimal(str(line.get("accepted_qty", 0)))
            damaged = Decimal(str(line.get("damaged_qty", 0)))
            missing = Decimal(str(line.get("missing_qty", 0)))
            rejected = Decimal(str(line.get("rejected_qty", 0)))
            if any(q < 0 for q in (accepted, damaged, missing, rejected)):
                raise ValueError("Receipt quantities cannot be negative.")
            if accepted + damaged + missing + rejected == 0:
                raise ValueError("At least one receipt quantity must be greater than zero.")

            new_total_received = Decimal(po_item.received_qty) + accepted
            if new_total_received > Decimal(po_item.ordered_qty) and not allow_over_receipt:
                raise ValueError(
                    f"Accepted quantity ({new_total_received}) exceeds ordered quantity ({po_item.ordered_qty}) without authorized override."
                )

            grn_item = GoodsReceivedItem(
                tenant_id=tenant_id,
                grn_id=grn.id,
                po_item_id=po_item.id,
                product_id=po_item.product_id,
                accepted_qty=accepted,
                damaged_qty=damaged,
                missing_qty=missing,
                rejected_qty=rejected,
            )
            db.add(grn_item)
            po_item.received_qty = new_total_received

            if accepted > 0:
                latest_snap = (
                    db.query(InventorySnapshot)
                    .filter(
                        InventorySnapshot.tenant_id == tenant_id,
                        InventorySnapshot.outlet_id == po.outlet_id,
                        InventorySnapshot.product_id == po_item.product_id,
                    )
                    .order_by(InventorySnapshot.snapshot_timestamp.desc())
                    .first()
                )
                prev_qty = Decimal(latest_snap.quantity_on_hand) if latest_snap else Decimal("0.0000")
                new_qty = prev_qty + accepted

                # Preserve previous snapshots by inserting a new timestamped snapshot
                new_snap = InventorySnapshot(
                    tenant_id=tenant_id,
                    outlet_id=po.outlet_id,
                    product_id=po_item.product_id,
                    quantity_on_hand=new_qty,
                    snapshot_timestamp=now,
                    source_system="grn_receipt",
                )
                db.add(new_snap)

                mov = InventoryMovement(
                    tenant_id=tenant_id,
                    outlet_id=po.outlet_id,
                    product_id=po_item.product_id,
                    movement_type="grn_receipt",
                    quantity_delta=accepted,
                    previous_stock_qty=prev_qty,
                    new_stock_qty=new_qty,
                    reference_type="grn",
                    reference_id=str(grn.id),
                    created_by_user_id=user.id,
                )
                db.add(mov)

                batch_code = (line.get("batch_code") or "").strip() or None
                expiry_date = line.get("expiry_date")
                existing_batch = None
                if batch_code or expiry_date:
                    bq = db.query(InventoryBatch).filter(
                        InventoryBatch.tenant_id == tenant_id,
                        InventoryBatch.outlet_id == po.outlet_id,
                        InventoryBatch.product_id == po_item.product_id,
                        InventoryBatch.is_active == True,
                    )
                    if batch_code:
                        bq = bq.filter(InventoryBatch.batch_code == batch_code)
                    if expiry_date:
                        bq = bq.filter(InventoryBatch.expiry_date == expiry_date)
                    existing_batch = bq.first()
                if existing_batch:
                    existing_batch.quantity_on_hand = Decimal(existing_batch.quantity_on_hand) + accepted
                    existing_batch.updated_at = now
                else:
                    db.add(InventoryBatch(
                        tenant_id=tenant_id,
                        outlet_id=po.outlet_id,
                        product_id=po_item.product_id,
                        batch_code=batch_code,
                        expiry_date=expiry_date,
                        quantity_on_hand=accepted,
                        received_at=now,
                        source_system="grn",
                        is_active=True,
                    ))

        all_fulfilled = all(Decimal(i.received_qty) >= Decimal(i.ordered_qty) for i in po.items)
        po.status = "completed" if all_fulfilled else "partially_received"

        record_audit_event(
            db,
            tenant_id=tenant_id,
            user_id=user.id,
            action="grn.confirmed",
            entity_type="goods_received_note",
            entity_id=str(grn.id),
            metadata={"grn_number": grn.grn_number, "po_number": po.po_number, "po_status": po.status},
        )

    db.commit()
    db.refresh(grn)
    return grn


def get_procurement_dashboard(db: Session, *, tenant_id: uuid.UUID) -> Dict[str, Any]:
    pos = db.query(PurchaseOrder).filter(PurchaseOrder.tenant_id == tenant_id).all()
    suppliers = {s.id: s for s in db.query(Supplier).filter(Supplier.tenant_id == tenant_id).all()}

    pending_approvals = sum(1 for p in pos if p.status == "pending_approval")
    open_pos = sum(1 for p in pos if p.status in ("draft", "pending_approval", "approved", "sent", "partially_received"))
    partially_received = sum(1 for p in pos if p.status == "partially_received")
    completed_purchases = sum(1 for p in pos if p.status == "completed")

    expected_deliveries = [
        {
            "id": str(p.id),
            "po_number": p.po_number,
            "supplier_name": suppliers[p.supplier_id].supplier_name if p.supplier_id in suppliers else "—",
            "expected_delivery_date": p.expected_delivery_date.isoformat() if p.expected_delivery_date else None,
            "status": p.status,
            "total_amount": float(p.total_amount),
        }
        for p in pos
        if p.status in ("approved", "sent", "partially_received")
    ]

    supplier_totals: Dict[uuid.UUID, Decimal] = defaultdict(lambda: Decimal("0.00"))
    outstanding_qty = Decimal("0.00")
    for p in pos:
        if p.status != "cancelled":
            supplier_totals[p.supplier_id] += Decimal(p.total_amount)
        if p.status in ("approved", "sent", "partially_received"):
            for item in p.items:
                rem = max(Decimal(item.ordered_qty) - Decimal(item.received_qty), Decimal("0.00"))
                outstanding_qty += rem

    return {
        "pending_approvals": pending_approvals,
        "open_purchase_orders": open_pos,
        "partially_received_orders": partially_received,
        "completed_purchases": completed_purchases,
        "outstanding_quantities": float(outstanding_qty),
        "expected_deliveries": expected_deliveries,
        "supplier_totals": [
            {
                "supplier_id": str(sid),
                "supplier_name": suppliers[sid].supplier_name if sid in suppliers else "—",
                "total_amount": float(amt),
            }
            for sid, amt in supplier_totals.items()
        ],
    }
