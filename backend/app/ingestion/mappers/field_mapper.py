import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Dict, List, Optional


CANONICAL_SCHEMAS: Dict[str, List[dict]] = {
    "product_master": [
        {"field": "sku", "label": "SKU", "required": True},
        {"field": "product_name", "label": "Product Name", "required": True},
        {"field": "barcode", "label": "Barcode", "required": False},
        {"field": "category", "label": "Category", "required": False},
        {"field": "brand", "label": "Brand", "required": False},
        {"field": "unit_of_measure", "label": "Unit of Measure", "required": True},
        {"field": "selling_price", "label": "Selling Price", "required": True},
        {"field": "cost_price", "label": "Cost Price", "required": False},
        {"field": "outlet_code", "label": "Outlet Code", "required": False},
    ],
    "historical_sales": [
        {"field": "transaction_id", "label": "Transaction ID", "required": True},
        {"field": "transaction_timestamp", "label": "Transaction Date/Time", "required": True},
        {"field": "sku_or_barcode", "label": "SKU or Barcode", "required": True},
        {"field": "quantity", "label": "Quantity", "required": True},
        {"field": "unit_price", "label": "Unit Selling Price", "required": True},
        {"field": "discount", "label": "Discount", "required": False},
        {"field": "total_amount", "label": "Total Amount", "required": False},
        {"field": "outlet_code", "label": "Outlet Identifier", "required": True},
    ],
    "current_inventory": [
        {"field": "sku_or_barcode", "label": "SKU or Barcode", "required": True},
        {"field": "outlet_code", "label": "Outlet Identifier", "required": True},
        {"field": "quantity_on_hand", "label": "Quantity On Hand", "required": True},
        {"field": "snapshot_timestamp", "label": "Snapshot Date/Time", "required": True},
    ],
}

FIELD_SYNONYMS: Dict[str, List[str]] = {
    "sku": ["sku", "sku_code", "item_code", "product_code", "material_code", "article_code"],
    "product_name": ["product_name", "item_name", "name", "title", "description", "product"],
    "barcode": ["barcode", "ean", "upc", "gtin", "scan_code"],
    "category": ["category", "cat", "department", "product_category", "group"],
    "brand": ["brand", "manufacturer", "make"],
    "unit_of_measure": ["unit_of_measure", "uom", "unit", "base_unit", "measure"],
    "selling_price": ["selling_price", "mrp", "price", "sale_price", "retail_price", "unit_price"],
    "cost_price": ["cost_price", "cost", "purchase_price", "landing_cost", "cp"],
    "outlet_code": ["outlet_code", "store_code", "outlet_id", "store_id", "outlet", "store", "branch_code"],
    "transaction_id": ["transaction_id", "invoice_no", "bill_no", "receipt_no", "order_id", "tx_id", "source_transaction_id"],
    "transaction_timestamp": ["transaction_timestamp", "sales_date", "transaction_date", "bill_date", "date", "timestamp", "datetime"],
    "sku_or_barcode": ["sku_or_barcode", "sku", "sku_code", "item_code", "barcode", "ean", "product_code"],
    "quantity": ["quantity", "qty", "sold_qty", "units_sold"],
    "unit_price": ["unit_price", "selling_price", "rate", "price"],
    "discount": ["discount", "disc", "discount_amount"],
    "total_amount": ["total_amount", "line_total", "net_amount", "amount", "total"],
    "quantity_on_hand": ["quantity_on_hand", "qty_on_hand", "stock_qty", "quantity", "qty", "on_hand", "closing_stock"],
    "snapshot_timestamp": ["snapshot_timestamp", "as_of_date", "snapshot_date", "stock_date", "date", "timestamp"],
}

UOM_ALIASES: Dict[str, str] = {
    "pc": "pcs",
    "pcs": "pcs",
    "piece": "pcs",
    "pieces": "pcs",
    "unit": "unit",
    "units": "unit",
    "ea": "unit",
    "each": "unit",
    "kg": "kg",
    "kilogram": "kg",
    "kilograms": "kg",
    "g": "g",
    "gm": "g",
    "gram": "g",
    "grams": "g",
    "l": "l",
    "ltr": "l",
    "litre": "l",
    "liter": "l",
    "ml": "ml",
    "millilitre": "ml",
    "box": "box",
    "boxes": "box",
    "pack": "pack",
    "pkt": "pack",
    "packet": "pack",
    "packets": "pack",
    "bottle": "bottle",
    "btl": "bottle",
    "tin": "tin",
    "jar": "jar",
    "bag": "bag",
    "carton": "carton",
    "ctn": "carton",
    "dozen": "dozen",
    "doz": "dozen",
}


def _norm_header(h: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", h.strip().lower()).strip("_")


def suggest_column_mapping(import_type: str, headers: List[str]) -> Dict[str, Optional[str]]:
    schema = CANONICAL_SCHEMAS.get(import_type, [])
    header_lookup = {_norm_header(h): h for h in headers}
    mapping: Dict[str, Optional[str]] = {}
    used_headers = set()

    for spec in schema:
        field = spec["field"]
        matched: Optional[str] = None
        for syn in FIELD_SYNONYMS.get(field, [field]):
            if syn in header_lookup and header_lookup[syn] not in used_headers:
                matched = header_lookup[syn]
                used_headers.add(matched)
                break
        mapping[field] = matched
    return mapping


def normalize_uom(raw: str) -> Optional[str]:
    cleaned = raw.strip().lower()
    if not cleaned:
        return None
    return UOM_ALIASES.get(cleaned)


def parse_decimal(raw: str) -> Optional[Decimal]:
    cleaned = raw.strip()
    if not cleaned:
        return None
    cleaned = cleaned.replace(",", "")
    cleaned = re.sub(r"^[₹$€£]\s*", "", cleaned)
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


DATE_FORMATS = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M:%SZ",
    "%Y-%m-%d",
    "%d/%m/%Y %H:%M:%S",
    "%d/%m/%Y %H:%M",
    "%d/%m/%Y",
    "%d-%m-%Y %H:%M:%S",
    "%d-%m-%Y",
    "%m/%d/%Y %H:%M:%S",
    "%m/%d/%Y",
)


def parse_timestamp(raw: str) -> Optional[datetime]:
    cleaned = raw.strip()
    if not cleaned:
        return None
    try:
        dt = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        pass
    for fmt in DATE_FORMATS:
        try:
            dt = datetime.strptime(cleaned, fmt)
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None
