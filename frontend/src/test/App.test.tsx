import React from "react";
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import App from "@/App";
import { AuthProvider, ProtectedRoute } from "@/hooks/useAuth";
import { OverviewPage } from "@/pages/OverviewPage";
import { DataCentrePage } from "@/pages/DataCentrePage";
import { CopilotPage } from "@/pages/CopilotPage";
import { BusinessIntelligencePage } from "@/pages/BusinessIntelligencePage";
import { api } from "@/services/api";

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("SIGMA Frontend Phase 1", () => {
  it("redirects unauthenticated users to Sign In", async () => {
    render(<App />);
    expect(await screen.findByText(/Welcome back\. Manage your store inventory\./i)).toBeInTheDocument();
  });

  it("renders dashboard empty state and live metrics", async () => {
    vi.spyOn(api, "getInventorySummary").mockResolvedValue({
      items: [],
      totals: { total_products: 0, enough_stock: 0, running_low: 0, out_of_stock: 0 },
    } as any);
    vi.spyOn(api, "getDashboardOverview").mockResolvedValue({
      outlets_count: 1,
      active_outlets_count: 1,
      active_skus_count: 0,
      sales_transactions_count: 0,
      sales_total_revenue: "0.00",
      inventory_snapshots_count: 0,
      latest_inventory_snapshot_at: null,
      latest_import: null,
      data_quality: {
        completed_imports: 0,
        total_rows_processed: 0,
        successful_rows: 0,
        failed_rows: 0,
        duplicate_rows: 0,
        warning_rows: 0,
        pass_rate_percent: null,
      },
      recent_activity: [],
    });

    renderWithQuery(
      <AuthProvider>
        <MemoryRouter>
          <OverviewPage />
        </MemoryRouter>
      </AuthProvider>
    );

    expect(
      await screen.findByText(/No products to show yet/i)
    ).toBeInTheDocument();
    expect(screen.getByText("Your store inventory")).toBeInTheDocument();
  });

  it("renders dashboard error state gracefully", async () => {
    vi.spyOn(api, "getInventorySummary").mockRejectedValue(new Error("API offline"));

    renderWithQuery(
      <AuthProvider>
        <MemoryRouter>
          <OverviewPage />
        </MemoryRouter>
      </AuthProvider>
    );

    expect(await screen.findByText(/No products to show yet/i)).toBeInTheDocument();
  });

  it("walks through Data Centre upload, mapping, validation, confirmation, and results", async () => {
    vi.spyOn(api, "uploadImport").mockResolvedValue({
      id: "job-1",
      file_name: "products.csv",
      file_type: "csv",
      file_size_bytes: 256,
      import_type: "product_master",
      status: "uploaded",
      total_rows: 2,
      detected_headers: ["sku", "product_name", "unit_of_measure", "selling_price"],
      suggested_mapping: {
        sku: "sku",
        product_name: "product_name",
        unit_of_measure: "unit_of_measure",
        selling_price: "selling_price",
      },
      created_at: "2026-12-15T10:00:00Z",
    });

    vi.spyOn(api, "getImportPreview").mockResolvedValue({
      id: "job-1",
      file_name: "products.csv",
      file_type: "csv",
      import_type: "product_master",
      status: "uploaded",
      total_rows: 2,
      detected_headers: ["sku", "product_name", "unit_of_measure", "selling_price"],
      column_mapping: {
        sku: "sku",
        product_name: "product_name",
        unit_of_measure: "unit_of_measure",
        selling_price: "selling_price",
      },
      canonical_fields: [
        { field: "sku", label: "SKU", required: true },
        { field: "product_name", label: "Product Name", required: true },
      ],
      preview_rows: [
        { row_number: 1, sku: "SKU-1", product_name: "Milk", unit_of_measure: "l", selling_price: "60" },
      ],
    });

    vi.spyOn(api, "validateImport").mockResolvedValue({
      id: "job-1",
      status: "validated",
      total_rows: 2,
      valid_rows: 2,
      warning_rows: 0,
      failed_rows: 0,
      duplicate_rows: 0,
      ready_to_import_rows: 2,
      errors: [],
      sample_rows: [],
    });

    vi.spyOn(api, "confirmImport").mockResolvedValue({
      id: "job-1",
      status: "completed",
      import_type: "product_master",
      total_rows: 2,
      successful_rows: 2,
      failed_rows: 0,
      duplicate_rows: 0,
      warning_rows: 0,
      processing_duration_ms: 12,
      completed_at: "2026-12-15T10:01:00Z",
    });

    renderWithQuery(
      <MemoryRouter>
        <DataCentrePage />
      </MemoryRouter>
    );

    fireEvent.click(screen.getByText("Continue to Upload"));

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    const file = new File(["sku,product_name\nSKU-1,Milk"], "products.csv", { type: "text/csv" });
    fireEvent.change(fileInput, { target: { files: [file] } });

    fireEvent.click(screen.getByText("Upload & Preview"));
    expect(await screen.findByText(/Map Source Columns/i)).toBeInTheDocument();

    fireEvent.click(screen.getByText("Run Validation"));
    expect(await screen.findByText(/Confirm & Import/i)).toBeInTheDocument();

    fireEvent.click(screen.getByText("Confirm & Import"));
    expect(await screen.findByText(/Import Complete/i)).toBeInTheDocument();
  });

  it("blocks protected route when unauthenticated", async () => {
    renderWithQuery(
      <AuthProvider>
        <MemoryRouter initialEntries={["/protected"]}>
          <Routes>
            <Route path="/signin" element={<div>Login Screen</div>} />
            <Route
              path="/protected"
              element={
                <ProtectedRoute>
                  <div>Secret</div>
                </ProtectedRoute>
              }
            />
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    );
    await waitFor(() => expect(screen.getByText("Login Screen")).toBeInTheDocument());
  });

  it("renders AI Copilot and queries backend", async () => {
    vi.spyOn(api, "getAiHealth").mockResolvedValue({
      enabled: false,
      provider: "ollama",
      status: "disabled_deterministic_fallback",
      model: null,
    });
    vi.spyOn(api, "queryCopilot").mockResolvedValue({
      explanation: "Found 1 SKU at stockout risk.",
      ai_mode: "deterministic_fallback",
      calculated_data: {},
    });

    renderWithQuery(
      <MemoryRouter>
        <CopilotPage />
      </MemoryRouter>
    );

    expect(await screen.findByText(/AI Inventory Copilot/i)).toBeInTheDocument();
    fireEvent.click(screen.getByText("Which products are at risk of stockout?"));
    expect(await screen.findByText(/Found 1 SKU at stockout risk/i)).toBeInTheDocument();
  });

  it("renders Business Intelligence summary", async () => {
    vi.spyOn(api, "getBiSummary").mockResolvedValue({
      ai_mode: "deterministic_fallback",
      ai_notice: "AI explanations unavailable; showing deterministic analytical summary.",
      daily_business_summary: "Daily Business Summary: Health Score 92%.",
      inventory_health_score: 92,
      total_working_capital: 12000,
      excess_inventory_exposure: 1500,
      dead_stock_count: 1,
      anomalies_detected: 0,
      analytics_items: [],
      supplier_performance: [],
    });

    renderWithQuery(
      <MemoryRouter>
        <BusinessIntelligencePage />
      </MemoryRouter>
    );

    expect(await screen.findByText(/Daily Business Summary: Health Score 92%/i)).toBeInTheDocument();
  });
});
