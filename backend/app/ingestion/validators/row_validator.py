import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.ingestion.mappers.field_mapper import (
    CANONICAL_SCHEMAS,
    normalize_uom,
    parse_decimal,
    parse_timestamp,
)
from app.models.catalog import Product
from app.models.intelligence import SkuMapping
from app.models.operations import InventorySnapshot, SalesTransaction, SalesTransactionItem
from app.models.tenant import Outlet


@dataclass
class RowIssue:
    row_number: int
    field_name: Optional[str]
    error_code: str
    severity: str  # error | warning | duplicate
    error_message: str
    raw_row: Dict[str, Any]


@dataclass
class ValidatedRow:
    row_number: int
    status: str  # valid | warning | error | duplicate
    raw_data: Dict[str, Any]
    normalized_data: Optional[Dict[str, Any]]
    idempotency_key: Optional[str]
    issues: List[RowIssue] = field(default_factory=list)


def _extract_mapped(raw_row: Dict[str, Any], mapping: Dict[str, Optional[str]]) -> Dict[str, str]:
    extracted: Dict[str, str] = {}
    for canonical, source_col in mapping.items():
        if source_col and source_col in raw_row:
            val = raw_row.get(source_col)
            extracted[canonical] = "" if val is None else str(val).strip()
        else:
            extracted[canonical] = ""
    return extracted


def validate_import_rows(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    import_type: str,
    mapping: Dict[str, Optional[str]],
    staged_rows: List[Tuple[int, Dict[str, Any]]],
    source_system: str = "csv_upload",
) -> Tuple[List[ValidatedRow], List[RowIssue]]:
    schema = CANONICAL_SCHEMAS.get(import_type, [])
    required_fields = [s["field"] for s in schema if s["required"]]

    # Check mandatory column mappings at file level
    missing_mappings = [f for f in required_fields if not mapping.get(f)]
    if missing_mappings:
        issues = [
            RowIssue(
                row_number=0,
                field_name=f,
                error_code="MISSING_REQUIRED_MAPPING",
                severity="error",
                error_message=f"Mandatory canonical field '{f}' is not mapped to any source column.",
                raw_row={},
            )
            for f in missing_mappings
        ]
        results = [
            ValidatedRow(
                row_number=row_num,
                status="error",
                raw_data=raw,
                normalized_data=None,
                idempotency_key=None,
            )
            for row_num, raw in staged_rows
        ]
        return results, issues

    # Preload tenant lookup tables (strictly scoped to tenant_id)
    outlets = db.query(Outlet).filter(Outlet.tenant_id == tenant_id).all()
    outlet_by_code = {o.outlet_code.strip().upper(): o for o in outlets}

    products = db.query(Product).filter(Product.tenant_id == tenant_id).all()
    product_by_id = {p.id: p for p in products}
    product_by_sku = {p.sku.strip().upper(): p for p in products}
    product_by_barcode = {
        p.barcode.strip().upper(): p for p in products if p.barcode and p.barcode.strip()
    }
    approved_mappings = (
        db.query(SkuMapping)
        .filter(
            SkuMapping.tenant_id == tenant_id,
            SkuMapping.status == "approved",
            SkuMapping.approved_product_id.isnot(None),
        )
        .all()
    )
    for m in approved_mappings:
        target_prod = product_by_id.get(m.approved_product_id)
        if target_prod:
            product_by_sku.setdefault(m.source_sku.strip().upper(), target_prod)

    existing_sales_keys: set[tuple[str, str, str, str]] = set()
    if import_type == "historical_sales":
        tx_rows = (
            db.query(
                SalesTransaction.outlet_id,
                SalesTransaction.source_system,
                SalesTransaction.source_transaction_id,
                SalesTransactionItem.product_id,
            )
            .join(
                SalesTransactionItem,
                SalesTransactionItem.transaction_id == SalesTransaction.id,
            )
            .filter(SalesTransaction.tenant_id == tenant_id)
            .all()
        )
        existing_sales_keys = {
            (str(r[0]), r[1], r[2], str(r[3])) for r in tx_rows
        }

    existing_inv_keys: set[tuple[str, str, str, str]] = set()
    if import_type == "current_inventory":
        inv_rows = (
            db.query(
                InventorySnapshot.outlet_id,
                InventorySnapshot.product_id,
                InventorySnapshot.snapshot_timestamp,
                InventorySnapshot.source_system,
            )
            .filter(InventorySnapshot.tenant_id == tenant_id)
            .all()
        )
        existing_inv_keys = {
            (str(r[0]), str(r[1]), r[2].isoformat(), r[3]) for r in inv_rows
        }

    seen_in_file: set[str] = set()
    validated_rows: List[ValidatedRow] = []
    all_issues: List[RowIssue] = []

    for row_num, raw in staged_rows:
        vals = _extract_mapped(raw, mapping)
        row_issues: List[RowIssue] = []
        has_error = False
        has_warning = False
        is_duplicate = False
        norm: Dict[str, Any] = {}
        idem_key: Optional[str] = None

        if import_type == "product_master":
            sku = vals["sku"]
            name = vals["product_name"]
            uom_raw = vals["unit_of_measure"]
            sell_raw = vals["selling_price"]
            cost_raw = vals.get("cost_price", "")
            outlet_raw = vals.get("outlet_code", "")

            if not sku:
                has_error = True
                row_issues.append(RowIssue(row_num, "sku", "MISSING_VALUE", "error", "SKU is required.", raw))
            if not name:
                has_error = True
                row_issues.append(RowIssue(row_num, "product_name", "MISSING_VALUE", "error", "Product name is required.", raw))

            uom = normalize_uom(uom_raw)
            if not uom_raw:
                has_error = True
                row_issues.append(RowIssue(row_num, "unit_of_measure", "MISSING_VALUE", "error", "Unit of measure is required.", raw))
            elif uom is None:
                has_error = True
                row_issues.append(RowIssue(row_num, "unit_of_measure", "UNRECOGNISED_UOM", "error", f"Unrecognised unit '{uom_raw}'.", raw))

            selling_price = parse_decimal(sell_raw)
            if selling_price is None:
                has_error = True
                row_issues.append(RowIssue(row_num, "selling_price", "INVALID_PRICE", "error", f"Invalid selling price '{sell_raw}'.", raw))
            elif selling_price < 0:
                has_error = True
                row_issues.append(RowIssue(row_num, "selling_price", "NEGATIVE_PRICE", "error", "Selling price cannot be negative.", raw))
            elif selling_price == 0:
                has_warning = True
                row_issues.append(RowIssue(row_num, "selling_price", "ZERO_PRICE", "warning", "Selling price is 0.00.", raw))

            cost_price = Decimal("0.00")
            if cost_raw:
                parsed_cost = parse_decimal(cost_raw)
                if parsed_cost is None or parsed_cost < 0:
                    has_error = True
                    row_issues.append(RowIssue(row_num, "cost_price", "INVALID_PRICE", "error", f"Invalid cost price '{cost_raw}'.", raw))
                else:
                    cost_price = parsed_cost
                    if selling_price is not None and cost_price > selling_price:
                        has_warning = True
                        row_issues.append(RowIssue(row_num, "cost_price", "COST_EXCEEDS_SELLING", "warning", "Cost price exceeds selling price.", raw))

            outlet_id: Optional[str] = None
            if outlet_raw:
                outlet = outlet_by_code.get(outlet_raw.upper())
                if not outlet:
                    has_error = True
                    row_issues.append(RowIssue(row_num, "outlet_code", "UNKNOWN_OUTLET", "error", f"Unknown outlet '{outlet_raw}'.", raw))
                else:
                    outlet_id = str(outlet.id)

            if not has_error:
                idem_key = f"product:{tenant_id}:{sku.upper()}"
                if idem_key in seen_in_file or sku.upper() in product_by_sku:
                    is_duplicate = True
                    reason = "Duplicate SKU within uploaded file." if idem_key in seen_in_file else f"SKU '{sku}' already exists in catalogue."
                    row_issues.append(RowIssue(row_num, "sku", "DUPLICATE_PRODUCT", "duplicate", reason, raw))
                seen_in_file.add(idem_key)

                norm = {
                    "sku": sku,
                    "product_name": name,
                    "barcode": vals.get("barcode") or None,
                    "category": vals.get("category") or None,
                    "brand": vals.get("brand") or None,
                    "unit_of_measure": uom,
                    "selling_price": str(selling_price),
                    "cost_price": str(cost_price),
                    "outlet_id": outlet_id,
                }

        elif import_type == "historical_sales":
            tx_id = vals["transaction_id"]
            ts_raw = vals["transaction_timestamp"]
            sku_or_bc = vals["sku_or_barcode"]
            qty_raw = vals["quantity"]
            price_raw = vals["unit_price"]
            disc_raw = vals.get("discount", "")
            total_raw = vals.get("total_amount", "")
            outlet_raw = vals["outlet_code"]

            if not tx_id:
                has_error = True
                row_issues.append(RowIssue(row_num, "transaction_id", "MISSING_VALUE", "error", "Transaction ID is required.", raw))

            ts = parse_timestamp(ts_raw)
            if ts is None:
                has_error = True
                row_issues.append(RowIssue(row_num, "transaction_timestamp", "INVALID_DATE", "error", f"Invalid transaction timestamp '{ts_raw}'.", raw))

            outlet = outlet_by_code.get(outlet_raw.upper()) if outlet_raw else None
            if not outlet_raw:
                has_error = True
                row_issues.append(RowIssue(row_num, "outlet_code", "MISSING_VALUE", "error", "Outlet identifier is required.", raw))
            elif not outlet:
                has_error = True
                row_issues.append(RowIssue(row_num, "outlet_code", "UNKNOWN_OUTLET", "error", f"Unknown outlet '{outlet_raw}'.", raw))

            product = None
            if not sku_or_bc:
                has_error = True
                row_issues.append(RowIssue(row_num, "sku_or_barcode", "MISSING_VALUE", "error", "SKU or barcode is required.", raw))
            else:
                product = product_by_sku.get(sku_or_bc.upper()) or product_by_barcode.get(sku_or_bc.upper())
                if not product:
                    has_error = True
                    row_issues.append(RowIssue(row_num, "sku_or_barcode", "UNKNOWN_SKU", "error", f"Unknown SKU/barcode '{sku_or_bc}'. Import Product Master first.", raw))

            qty = parse_decimal(qty_raw)
            if qty is None or qty <= 0:
                has_error = True
                row_issues.append(RowIssue(row_num, "quantity", "INVALID_QUANTITY", "error", f"Quantity must be greater than zero (got '{qty_raw}').", raw))

            unit_price = parse_decimal(price_raw)
            if unit_price is None or unit_price < 0:
                has_error = True
                row_issues.append(RowIssue(row_num, "unit_price", "INVALID_PRICE", "error", f"Invalid unit price '{price_raw}'.", raw))

            discount = Decimal("0.00")
            if disc_raw:
                parsed_disc = parse_decimal(disc_raw)
                if parsed_disc is None or parsed_disc < 0:
                    has_error = True
                    row_issues.append(RowIssue(row_num, "discount", "INVALID_DISCOUNT", "error", f"Invalid discount '{disc_raw}'.", raw))
                else:
                    discount = parsed_disc

            line_total: Optional[Decimal] = None
            if not has_error and qty is not None and unit_price is not None:
                computed_total = (qty * unit_price) - discount
                if total_raw:
                    parsed_total = parse_decimal(total_raw)
                    if parsed_total is None or parsed_total < 0:
                        has_error = True
                        row_issues.append(RowIssue(row_num, "total_amount", "INVALID_AMOUNT", "error", f"Invalid total amount '{total_raw}'.", raw))
                    else:
                        line_total = parsed_total
                        if abs(parsed_total - computed_total) > Decimal("0.05"):
                            has_warning = True
                            row_issues.append(RowIssue(row_num, "total_amount", "TOTAL_MISMATCH", "warning", f"Total amount {parsed_total} differs from computed {computed_total:.2f}.", raw))
                else:
                    line_total = max(computed_total, Decimal("0.00"))

            if not has_error and outlet and product and ts is not None:
                idem_key = f"sale:{outlet.id}:{source_system}:{tx_id}:{product.id}"
                db_key = (str(outlet.id), source_system, tx_id, str(product.id))
                if idem_key in seen_in_file or db_key in existing_sales_keys:
                    is_duplicate = True
                    reason = "Duplicate sales line in file." if idem_key in seen_in_file else f"Transaction '{tx_id}' for SKU '{product.sku}' already imported."
                    row_issues.append(RowIssue(row_num, "transaction_id", "DUPLICATE_SALE", "duplicate", reason, raw))
                seen_in_file.add(idem_key)

                norm = {
                    "outlet_id": str(outlet.id),
                    "product_id": str(product.id),
                    "source_transaction_id": tx_id,
                    "transaction_timestamp": ts.isoformat(),
                    "quantity": str(qty),
                    "unit_price": str(unit_price),
                    "discount": str(discount),
                    "line_total": str(line_total),
                }

        elif import_type == "current_inventory":
            sku_or_bc = vals["sku_or_barcode"]
            outlet_raw = vals["outlet_code"]
            qty_raw = vals["quantity_on_hand"]
            ts_raw = vals["snapshot_timestamp"]

            outlet = outlet_by_code.get(outlet_raw.upper()) if outlet_raw else None
            if not outlet_raw:
                has_error = True
                row_issues.append(RowIssue(row_num, "outlet_code", "MISSING_VALUE", "error", "Outlet identifier is required.", raw))
            elif not outlet:
                has_error = True
                row_issues.append(RowIssue(row_num, "outlet_code", "UNKNOWN_OUTLET", "error", f"Unknown outlet '{outlet_raw}'.", raw))

            product = None
            if not sku_or_bc:
                has_error = True
                row_issues.append(RowIssue(row_num, "sku_or_barcode", "MISSING_VALUE", "error", "SKU or barcode is required.", raw))
            else:
                product = product_by_sku.get(sku_or_bc.upper()) or product_by_barcode.get(sku_or_bc.upper())
                if not product:
                    has_error = True
                    row_issues.append(RowIssue(row_num, "sku_or_barcode", "UNKNOWN_SKU", "error", f"Unknown SKU/barcode '{sku_or_bc}'. Import Product Master first.", raw))

            qty = parse_decimal(qty_raw)
            if qty is None or qty < 0:
                has_error = True
                row_issues.append(RowIssue(row_num, "quantity_on_hand", "INVALID_QUANTITY", "error", f"Quantity on hand must be >= 0 (got '{qty_raw}').", raw))

            ts = parse_timestamp(ts_raw)
            if ts is None:
                has_error = True
                row_issues.append(RowIssue(row_num, "snapshot_timestamp", "INVALID_DATE", "error", f"Invalid snapshot timestamp '{ts_raw}'.", raw))

            if not has_error and outlet and product and ts is not None:
                idem_key = f"inv:{outlet.id}:{product.id}:{ts.isoformat()}:{source_system}"
                db_key = (str(outlet.id), str(product.id), ts.isoformat(), source_system)
                if idem_key in seen_in_file or db_key in existing_inv_keys:
                    is_duplicate = True
                    reason = "Duplicate inventory snapshot in file." if idem_key in seen_in_file else "Inventory snapshot for this SKU, outlet, and timestamp already exists."
                    row_issues.append(RowIssue(row_num, "snapshot_timestamp", "DUPLICATE_INVENTORY", "duplicate", reason, raw))
                seen_in_file.add(idem_key)

                norm = {
                    "outlet_id": str(outlet.id),
                    "product_id": str(product.id),
                    "quantity_on_hand": str(qty),
                    "snapshot_timestamp": ts.isoformat(),
                }

        if has_error:
            status = "error"
        elif is_duplicate:
            status = "duplicate"
        elif has_warning:
            status = "warning"
        else:
            status = "valid"

        validated_rows.append(
            ValidatedRow(
                row_number=row_num,
                status=status,
                raw_data=raw,
                normalized_data=norm or None,
                idempotency_key=idem_key,
                issues=row_issues,
            )
        )
        all_issues.extend(row_issues)

    return validated_rows, all_issues
