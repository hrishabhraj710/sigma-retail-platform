import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/services/api";

export function AnalyticsForecastsPage() {
  const qc = useQueryClient();
  const [method, setMethod] = useState<"moving_average" | "exponential_smoothing">("moving_average");
  const [horizon, setHorizon] = useState<7 | 14 | 30>(14);

  const { data: analytics } = useQuery({
    queryKey: ["analytics-overview"],
    queryFn: () => api.getAnalyticsOverview(),
  });

  const { data: forecasts = [] } = useQuery({
    queryKey: ["forecasts"],
    queryFn: api.listForecasts,
  });

  const genMut = useMutation({
    mutationFn: () => api.generateForecasts({ method, horizon_days: horizon, lookback_days: 30 }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["forecasts"] }),
  });

  const skuPerf = (analytics?.sku_performance as Array<Record<string, unknown>>) || [];
  const outletSummary = (analytics?.outlet_summary as Array<Record<string, unknown>>) || [];

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-slate-900">Retail Analytics & Demand Forecasting</h2>
        <p className="text-sm text-slate-500">
          Observed sales velocity, stock coverage, and SKU×outlet demand forecasts
        </p>
      </div>

      {/* Outlet Breakdown */}
      <div className="card p-5">
        <h3 className="text-sm font-semibold text-slate-900">Sales by Outlet</h3>
        {outletSummary.length === 0 ? (
          <p className="mt-2 text-xs text-slate-500">No sales imported yet.</p>
        ) : (
          <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
            {outletSummary.map((o) => (
              <div key={String(o.outlet_id)} className="rounded-lg border border-slate-200 p-3 text-xs">
                <div className="font-mono font-semibold text-brand-700">{String(o.outlet_code)}</div>
                <div className="font-medium text-slate-900">{String(o.outlet_name)}</div>
                <div className="mt-1 text-slate-600">
                  Units: <span className="font-semibold">{String(o.units_sold)}</span> · Revenue:{" "}
                  <span className="font-semibold">{String(o.revenue)}</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* SKU Performance */}
      <div className="card overflow-x-auto">
        <div className="border-b border-slate-200 px-5 py-3">
          <h3 className="text-sm font-semibold text-slate-900">SKU × Outlet Stock & Demand</h3>
        </div>
        {skuPerf.length === 0 ? (
          <div className="p-6 text-xs text-slate-500">No SKU analytics available yet.</div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
              <tr>
                <th className="px-4 py-2.5">Outlet</th>
                <th className="px-4 py-2.5">SKU</th>
                <th className="px-4 py-2.5">Units Sold</th>
                <th className="px-4 py-2.5">Avg Daily</th>
                <th className="px-4 py-2.5">Stock</th>
                <th className="px-4 py-2.5">Days Left</th>
                <th className="px-4 py-2.5">Indicator</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {skuPerf.map((r, i) => (
                <tr key={i}>
                  <td className="px-4 py-2.5 font-mono">{String(r.outlet_code)}</td>
                  <td className="px-4 py-2.5">
                    <span className="font-mono font-semibold">{String(r.sku)}</span> —{" "}
                    {String(r.product_name)}
                  </td>
                  <td className="px-4 py-2.5">{String(r.units_sold)}</td>
                  <td className="px-4 py-2.5">{String(r.avg_daily_demand)}</td>
                  <td className="px-4 py-2.5">{r.current_stock !== null ? String(r.current_stock) : "—"}</td>
                  <td className="px-4 py-2.5">
                    {r.days_of_inventory_remaining !== null ? String(r.days_of_inventory_remaining) : "—"}
                  </td>
                  <td className="px-4 py-2.5">
                    <span className="badge bg-slate-100 text-slate-700">
                      {String(r.stock_indicator).replace("_", " ")}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {/* Demand Forecasting */}
      <div className="card space-y-4 p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Demand Forecasting</h3>
            <p className="text-xs text-slate-500">
              Statistical baseline forecasts; insufficient history is flagged explicitly without fabrication.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              className="form-input w-48 text-xs"
              value={method}
              onChange={(e) => setMethod(e.target.value as "moving_average" | "exponential_smoothing")}
            >
              <option value="moving_average">Moving Average</option>
              <option value="exponential_smoothing">Exponential Smoothing</option>
            </select>
            <select
              className="form-input w-32 text-xs"
              value={horizon}
              onChange={(e) => setHorizon(Number(e.target.value) as 7 | 14 | 30)}
            >
              <option value={7}>7 Days</option>
              <option value={14}>14 Days</option>
              <option value={30}>30 Days</option>
            </select>
            <button
              type="button"
              disabled={genMut.isPending}
              onClick={() => genMut.mutate()}
              className="btn-primary text-xs"
            >
              {genMut.isPending ? "Generating..." : "Generate Forecasts"}
            </button>
          </div>
        </div>

        {forecasts.length === 0 ? (
          <p className="text-xs text-slate-500">No forecasts generated yet.</p>
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
              <tr>
                <th className="px-3 py-2">Outlet</th>
                <th className="px-3 py-2">SKU</th>
                <th className="px-3 py-2">Method / Horizon</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2">Forecast Qty</th>
                <th className="px-3 py-2">Methodology</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {forecasts.map((f) => (
                <tr key={String(f.id)}>
                  <td className="px-3 py-2 font-mono">{String(f.outlet_code)}</td>
                  <td className="px-3 py-2 font-mono font-semibold">{String(f.sku)}</td>
                  <td className="px-3 py-2">
                    {String(f.method).replace("_", " ")} ({String(f.horizon_days)}d)
                  </td>
                  <td className="px-3 py-2">
                    <span
                      className={`badge ${
                        f.data_status === "sufficient"
                          ? "bg-emerald-100 text-emerald-800"
                          : "bg-amber-100 text-amber-800"
                      }`}
                    >
                      {String(f.data_status).replace("_", " ")}
                    </span>
                  </td>
                  <td className="px-3 py-2 font-semibold">
                    {f.forecast_total_qty !== null ? String(f.forecast_total_qty) : "—"}
                  </td>
                  <td className="px-3 py-2 text-slate-600">{String(f.methodology_note)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
