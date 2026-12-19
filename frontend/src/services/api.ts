import type {
  AuthResponse,
  DashboardOverview,
  ImportConfirmResponse,
  ImportJob,
  ImportPreviewResponse,
  ImportType,
  ImportUploadResponse,
  ImportValidationSummary,
  Outlet,
  Product,
  Tenant,
  User,
} from "@/types";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "";
const TOKEN_KEY = "sigma_access_token";

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(options.headers || {});
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}/api/v1${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      if (typeof err.detail === "string") {
        message = err.detail;
      } else if (Array.isArray(err.detail) && err.detail[0]?.msg) {
        message = err.detail[0].msg;
      }
    } catch {
      // keep default message
    }
    throw new Error(message);
  }

  return res.json() as Promise<T>;
}

export const api = {
  signUp: (payload: {
    business_name: string;
    business_type: string;
    owner_name: string;
    email: string;
    password: string;
    initial_outlet_name?: string;
    initial_outlet_code?: string;
    initial_outlet_city?: string;
  }) =>
    request<AuthResponse>("/auth/signup", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  signIn: (payload: { email: string; password: string }) =>
    request<AuthResponse>("/auth/signin", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  signOut: () => request<{ message: string }>("/auth/signout", { method: "POST" }),

  getMe: () => request<{ user: User; tenant: Tenant }>("/auth/me"),

  updateTenant: (payload: { business_name?: string; business_type?: string }) =>
    request<Tenant>("/tenants/current", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  getDashboardOverview: () => request<DashboardOverview>("/dashboard/overview"),

  listOutlets: () => request<Outlet[]>("/outlets"),

  createOutlet: (payload: {
    outlet_name: string;
    outlet_code: string;
    address?: string;
    city?: string;
  }) =>
    request<Outlet>("/outlets", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateOutlet: (
    id: string,
    payload: { outlet_name?: string; address?: string; city?: string; status?: "active" | "inactive" }
  ) =>
    request<Outlet>(`/outlets/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  listProducts: (params: { search?: string; category?: string; page?: number; page_size?: number }) => {
    const sp = new URLSearchParams();
    if (params.search) sp.set("search", params.search);
    if (params.category) sp.set("category", params.category);
    if (params.page) sp.set("page", String(params.page));
    if (params.page_size) sp.set("page_size", String(params.page_size));
    return request<{ items: Product[]; total: number; page: number; page_size: number }>(
      `/products?${sp.toString()}`
    );
  },

  listCategories: () => request<string[]>("/products/categories"),

  getProductDetail: (id: string) =>
    request<{ product: Product; recent_snapshots: Array<Record<string, string>> }>(
      `/products/${id}`
    ),

  createProduct: (payload: any) =>
    request<Product>("/products", { method: "POST", body: JSON.stringify(payload) }),

  lookupCatalogByBarcode: (barcode: string) =>
    request<any>(`/products/catalog/lookup?barcode=${encodeURIComponent(barcode)}`),

  updateProductImage: (id: string, imageUrl: string | null) =>
    request<Product>(`/products/${id}/image`, { method: "PATCH", body: JSON.stringify({ image_url: imageUrl }) }),

  uploadProductImage: (id: string, imageUrl: string, shareConsent: boolean) =>
    request<any>(`/products/${id}/images`, { method: "POST", body: JSON.stringify({ image_url: imageUrl, share_consent: shareConsent }) }),

  listProductImages: (id: string) => request<any[]>(`/products/${id}/images`),

  updatePhotoShare: (imageId: string, shareConsent: boolean) =>
    request<any>(`/products/images/${imageId}/share`, { method: "PATCH", body: JSON.stringify({ share_consent: shareConsent }) }),

  listPendingSharedPhotos: () => request<any[]>("/catalog/images/pending"),

  reviewSharedPhoto: (imageId: string, approve: boolean) =>
    request<any>(`/products/images/${imageId}/review`, { method: "PATCH", body: JSON.stringify({ approve }) }),

  getInventorySummary: () => request<any>("/inventory/summary"),

  adjustInventory: (payload: { product_id: string; outlet_id: string; quantity_delta: number; movement_type: string; note?: string; batch_code?: string; expiry_date?: string }) =>
    request<any>("/inventory/adjust", { method: "POST", body: JSON.stringify(payload) }),

  listInventoryBatches: (params: { outlet_id?: string; product_id?: string; include_empty?: boolean } = {}) => {
    const sp = new URLSearchParams();
    if (params.outlet_id) sp.set("outlet_id", params.outlet_id);
    if (params.product_id) sp.set("product_id", params.product_id);
    if (params.include_empty) sp.set("include_empty", "true");
    return request<any>(`/inventory/batches?${sp.toString()}`);
  },

  listInventory: (params: { outlet_id?: string; page?: number; page_size?: number } = {}) => {
    const sp = new URLSearchParams();
    if (params.outlet_id) sp.set("outlet_id", params.outlet_id);
    if (params.page) sp.set("page", String(params.page));
    if (params.page_size) sp.set("page_size", String(params.page_size));
    return request<any>(`/inventory?${sp.toString()}`);
  },

  listSales: (params: { outlet_id?: string; page?: number; page_size?: number } = {}) => {
    const sp = new URLSearchParams();
    if (params.outlet_id) sp.set("outlet_id", params.outlet_id);
    if (params.page) sp.set("page", String(params.page));
    if (params.page_size) sp.set("page_size", String(params.page_size));
    return request<any>(`/sales?${sp.toString()}`);
  },

  uploadImport: (importType: ImportType, file: File) => {
    const fd = new FormData();
    fd.append("import_type", importType);
    fd.append("file", file);
    return request<ImportUploadResponse>("/imports", {
      method: "POST",
      body: fd,
    });
  },

  getImportPreview: (jobId: string) =>
    request<ImportPreviewResponse>(`/imports/${jobId}/preview`),

  validateImport: (jobId: string, columnMapping: Record<string, string | null>) =>
    request<ImportValidationSummary>(`/imports/${jobId}/validate`, {
      method: "POST",
      body: JSON.stringify({ column_mapping: columnMapping }),
    }),

  confirmImport: (jobId: string) =>
    request<ImportConfirmResponse>(`/imports/${jobId}/confirm`, {
      method: "POST",
    }),

  listImports: (params: { import_type?: string; status?: string; page?: number }) => {
    const sp = new URLSearchParams();
    if (params.import_type) sp.set("import_type", params.import_type);
    if (params.status) sp.set("status", params.status);
    if (params.page) sp.set("page", String(params.page));
    return request<{ items: ImportJob[]; total: number; page: number; page_size: number }>(
      `/imports?${sp.toString()}`
    );
  },

  downloadImportErrorsCsv: async (jobId: string) => {
    const token = getStoredToken();
    const res = await fetch(`${API_BASE}/api/v1/imports/${jobId}/errors?format=csv`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new Error("Failed to download error report");
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `sigma-import-errors-${jobId}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  },

  // Phase 2: SKU Matching & Intelligence Engine
  listSkuMappings: (statusFilter?: string) => {
    const sp = new URLSearchParams();
    if (statusFilter) sp.set("status", statusFilter);
    return request<Array<Record<string, unknown>>>(`/sku-mappings?${sp.toString()}`);
  },

  approveSkuMapping: (mappingId: string, productId: string) =>
    request<{ id: string; status: string }>(`/sku-mappings/${mappingId}/approve`, {
      method: "POST",
      body: JSON.stringify({ product_id: productId }),
    }),

  rejectSkuMapping: (mappingId: string) =>
    request<{ id: string; status: string }>(`/sku-mappings/${mappingId}/reject`, {
      method: "POST",
    }),

  getAnalyticsOverview: (outletId?: string, lookbackDays = 30) => {
    const sp = new URLSearchParams({ lookback_days: String(lookbackDays) });
    if (outletId) sp.set("outlet_id", outletId);
    return request<Record<string, unknown>>(`/analytics/overview?${sp.toString()}`);
  },

  generateForecasts: (payload: {
    method: "moving_average" | "exponential_smoothing";
    horizon_days: 7 | 14 | 30;
    lookback_days?: number;
    outlet_id?: string;
  }) =>
    request<Array<Record<string, unknown>>>("/forecasts/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listForecasts: () => request<Array<Record<string, unknown>>>("/forecasts"),

  detectRisks: () =>
    request<Array<Record<string, unknown>>>("/risks/detect", { method: "POST" }),

  listRisks: () => request<Array<Record<string, unknown>>>("/risks"),

  generateReplenishment: (payload: {
    safety_stock_days: number;
    lead_time_days: number;
    moq: number;
    horizon_days: number;
  }) =>
    request<Array<Record<string, unknown>>>("/replenishment/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listReplenishment: () => request<Array<Record<string, unknown>>>("/replenishment"),

  decideReplenishment: (id: string, decision: "approved" | "dismissed") =>
    request<{ id: string; status: string }>(`/replenishment/${id}/decision?decision=${decision}`, {
      method: "POST",
    }),

  getIntelligenceDashboard: () =>
    request<Record<string, unknown>>("/intelligence/dashboard"),

  // Phase 3: Procurement & Store Operations
  listSuppliers: () => request<Array<Record<string, unknown>>>("/suppliers"),

  createSupplier: (payload: {
    supplier_name: string;
    supplier_code: string;
    contact_name?: string;
    email?: string;
    phone?: string;
    payment_terms?: string;
    default_lead_time_days?: number;
  }) =>
    request<Record<string, unknown>>("/suppliers", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateSupplier: (id: string, payload: Record<string, unknown>) =>
    request<Record<string, unknown>>(`/suppliers/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  mapSupplierProduct: (
    supplierId: string,
    payload: { product_id: string; unit_cost: number; lead_time_days: number; moq: number; is_preferred: boolean }
  ) =>
    request<Record<string, unknown>>(`/suppliers/${supplierId}/products`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listPurchaseOrders: (statusFilter?: string) => {
    const sp = new URLSearchParams();
    if (statusFilter) sp.set("status", statusFilter);
    return request<Array<Record<string, unknown>>>(`/purchase-orders?${sp.toString()}`);
  },

  createPurchaseOrder: (payload: Record<string, unknown>) =>
    request<Record<string, unknown>>("/purchase-orders", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  createDraftPoFromRec: (recId: string, supplierId?: string) =>
    request<Record<string, unknown>>(`/purchase-orders/from-recommendation/${recId}`, {
      method: "POST",
      body: JSON.stringify({ supplier_id: supplierId || null }),
    }),

  submitPo: (poId: string) =>
    request<Record<string, unknown>>(`/purchase-orders/${poId}/submit`, { method: "POST" }),

  approvePo: (poId: string) =>
    request<Record<string, unknown>>(`/purchase-orders/${poId}/approve`, { method: "POST" }),

  rejectPo: (poId: string, reason: string) =>
    request<Record<string, unknown>>(`/purchase-orders/${poId}/reject`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),

  markPoSent: (poId: string) =>
    request<Record<string, unknown>>(`/purchase-orders/${poId}/mark-sent`, { method: "POST" }),

  createGrn: (payload: Record<string, unknown>) =>
    request<Record<string, unknown>>("/grns", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getProcurementDashboard: () =>
    request<Record<string, unknown>>("/procurement/dashboard"),

  listInventoryMovements: () =>
    request<Array<Record<string, unknown>>>("/inventory/movements"),

  // Phase 5: AI Copilot, Business Intelligence & Autonomous Operations
  getAiHealth: () => request<Record<string, unknown>>("/ai/health"),

  queryCopilot: (question: string, history?: Array<{ role: string; content: string }>) =>
    request<Record<string, unknown>>("/ai/copilot/query", {
      method: "POST",
      body: JSON.stringify({ question, history: history || [] }),
    }),

  getBiSummary: () => request<Record<string, unknown>>("/bi/summary"),

  listAutomationRules: () => request<Array<Record<string, unknown>>>("/automation/rules"),

  createAutomationRule: (payload: {
    rule_name: string;
    rule_type: string;
    threshold_days?: number;
    auto_create_draft_po: boolean;
  }) =>
    request<Record<string, unknown>>("/automation/rules", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  toggleAutomationRule: (ruleId: string, is_enabled: boolean) =>
    request<Record<string, unknown>>(`/automation/rules/${ruleId}`, {
      method: "PATCH",
      body: JSON.stringify({ is_enabled }),
    }),

  runAutomation: () =>
    request<Record<string, unknown>>("/automation/run", { method: "POST" }),

  listAutomationLogs: () => request<Array<Record<string, unknown>>>("/automation/logs"),
};
