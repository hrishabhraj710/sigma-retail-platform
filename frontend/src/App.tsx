import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider, ProtectedRoute } from "@/hooks/useAuth";
import { AppShell } from "@/layouts/AppShell";
import { SignInPage } from "@/pages/SignInPage";
import { SignUpPage } from "@/pages/SignUpPage";
import { OverviewPage } from "@/pages/OverviewPage";
import { OutletsPage } from "@/pages/OutletsPage";
import { ProductsPage } from "@/pages/ProductsPage";
import { DataCentrePage } from "@/pages/DataCentrePage";
import { ImportHistoryPage } from "@/pages/ImportHistoryPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { IntelligencePage } from "@/pages/IntelligencePage";
import { SkuMatchingPage } from "@/pages/SkuMatchingPage";
import { AnalyticsForecastsPage } from "@/pages/AnalyticsForecastsPage";
import { ReplenishmentPage } from "@/pages/ReplenishmentPage";
import { SuppliersPage } from "@/pages/SuppliersPage";
import { ProcurementPage } from "@/pages/ProcurementPage";
import { CopilotPage } from "@/pages/CopilotPage";
import { BusinessIntelligencePage } from "@/pages/BusinessIntelligencePage";
import { AutomationPage } from "@/pages/AutomationPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/signin" element={<SignInPage />} />
            <Route path="/signup" element={<SignUpPage />} />

            <Route
              path="/"
              element={
                <ProtectedRoute>
                  <AppShell />
                </ProtectedRoute>
              }
            >
              <Route index element={<OverviewPage />} />
              <Route path="intelligence" element={<IntelligencePage />} />
              <Route path="bi" element={<BusinessIntelligencePage />} />
              <Route path="copilot" element={<CopilotPage />} />
              <Route path="analytics" element={<AnalyticsForecastsPage />} />
              <Route path="replenishment" element={<ReplenishmentPage />} />
              <Route path="automation" element={<AutomationPage />} />
              <Route path="procurement" element={<ProcurementPage />} />
              <Route path="suppliers" element={<SuppliersPage />} />
              <Route path="sku-matching" element={<SkuMatchingPage />} />
              <Route path="outlets" element={<OutletsPage />} />
              <Route path="products" element={<ProductsPage />} />
              <Route path="data-centre" element={<DataCentrePage />} />
              <Route path="import-history" element={<ImportHistoryPage />} />
              <Route path="settings" element={<SettingsPage />} />
            </Route>

            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}

export default App;
