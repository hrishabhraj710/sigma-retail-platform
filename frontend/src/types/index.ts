export type Role =
  | "owner"
  | "admin"
  | "operations_manager"
  | "procurement_manager"
  | "store_manager";

export interface User {
  id: string;
  tenant_id: string;
  name: string;
  email: string;
  role: Role;
  is_active: boolean;
  created_at: string;
}

export interface Tenant {
  id: string;
  business_name: string;
  business_type: string;
  created_at: string;
  updated_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
  tenant: Tenant;
}

export interface Outlet {
  id: string;
  tenant_id: string;
  outlet_name: string;
  outlet_code: string;
  address: string | null;
  city: string | null;
  status: "active" | "inactive";
  created_at: string;
}

export interface Product {
  id: string;
  tenant_id: string;
  outlet_id: string | null;
  catalog_product_id?: string | null;
  sku: string;
  barcode: string | null;
  product_name: string;
  category: string | null;
  brand: string | null;
  pack_size?: string | null;
  unit_of_measure: string;
  selling_price: string;
  cost_price: string;
  status: string;
  image_url?: string | null;
  image_source?: string | null;
  image_attribution?: string | null;
  source_system: string | null;
  source_record_id: string | null;
  created_at: string;
  updated_at: string;
}

export type ImportType = "product_master" | "historical_sales" | "current_inventory";

export interface ImportJob {
  id: string;
  tenant_id: string;
  outlet_id: string | null;
  file_name: string;
  file_type: string;
  file_size_bytes: number;
  import_type: ImportType;
  status: string;
  total_rows: number;
  valid_rows: number;
  warning_rows: number;
  successful_rows: number;
  failed_rows: number;
  duplicate_rows: number;
  processing_duration_ms: number | null;
  created_at: string;
  completed_at: string | null;
}

export interface CanonicalFieldSpec {
  field: string;
  label: string;
  required: boolean;
}

export interface ImportUploadResponse {
  id: string;
  file_name: string;
  file_type: string;
  file_size_bytes: number;
  import_type: ImportType;
  status: string;
  total_rows: number;
  detected_headers: string[];
  suggested_mapping: Record<string, string | null>;
  created_at: string;
}

export interface ImportPreviewResponse {
  id: string;
  file_name: string;
  file_type: string;
  import_type: ImportType;
  status: string;
  total_rows: number;
  detected_headers: string[];
  column_mapping: Record<string, string | null>;
  canonical_fields: CanonicalFieldSpec[];
  preview_rows: Record<string, unknown>[];
}

export interface ImportErrorItem {
  id: string;
  row_number: number;
  field_name: string | null;
  error_code: string;
  severity: "error" | "warning" | "duplicate";
  error_message: string;
}

export interface ImportValidationSummary {
  id: string;
  status: string;
  total_rows: number;
  valid_rows: number;
  warning_rows: number;
  failed_rows: number;
  duplicate_rows: number;
  ready_to_import_rows: number;
  errors: ImportErrorItem[];
  sample_rows: Array<{
    row_number: number;
    status: string;
    raw_data: Record<string, unknown>;
  }>;
}

export interface ImportConfirmResponse {
  id: string;
  status: string;
  import_type: ImportType;
  total_rows: number;
  successful_rows: number;
  failed_rows: number;
  duplicate_rows: number;
  warning_rows: number;
  processing_duration_ms: number;
  completed_at: string;
}

export interface DashboardOverview {
  outlets_count: number;
  active_outlets_count: number;
  active_skus_count: number;
  sales_transactions_count: number;
  sales_total_revenue: string;
  inventory_snapshots_count: number;
  latest_inventory_snapshot_at: string | null;
  latest_import: ImportJob | null;
  data_quality: {
    completed_imports: number;
    total_rows_processed: number;
    successful_rows: number;
    failed_rows: number;
    duplicate_rows: number;
    warning_rows: number;
    pass_rate_percent: number | null;
  };
  recent_activity: Array<{
    id: string;
    action: string;
    entity_type: string;
    entity_id: string;
    metadata: Record<string, unknown>;
    created_at: string;
  }>;
}
