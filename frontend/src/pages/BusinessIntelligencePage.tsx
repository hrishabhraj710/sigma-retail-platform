import React from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/services/api";

export function BusinessIntelligencePage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ["bi-summary"],
    queryFn: api.getBiSummary,
  });

  if (isLoading) return <div className="text-sm text-slate-500">Loading business intelligence...</div>;
  if (error || !data) {
    return (
      <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-xs text-red-700">
        Failed to load BI summary.
      </div>
    );
  }

  const items = (data.analytics_items as Array<Record<string, unknown>>) || [];
  const suppliers = (data.supplier_performance as Array<Record<string, unknown>>) || [];

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-slate-900">Business Intelligence & Inventory Health</h2>
        <p className="text-sm text-slate-500">
          Dynamic reorder points, ABC-XYZ classification, working capital exposure, and supplier analytics
        </p>
      </div>

      <div className="card border-brand-200 bg-brand-50/40 p-5 space-y-2">
        <div className="flex items-center justify-between text-xs">
          <span className="font-semibold uppercase tracking-wide text-brand-800">
            Daily Business Summary ({data.ai_mode === "ollama" ? "AI Grounded" : "Deterministic"})
          </span>
          {Boolean(data.ai_notice) && (
            <span className="text-slate-500">{String(data.ai_notice)}</span>
          )}
        </div>
        <p className="text-sm text-slate-800">{String(data.daily_business_summary)}</p>
      </div>

      <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
        <div className="card p-4">
          <div className="text-xs text-slate-500">Health Score</div>
          <div className="text-2xl font-bold text-emerald-700">{String(data.inventory_health_score)}%</div>
        </div>
        <div className="card p-4">
          <div className="text-xs text-slate-500">Working Capital</div>
          <div className="text-2xl font-bold text-slate-900">{String(data.total_working_capital)}</div>
        </div>
        <div className="card p-4">
          <div className="text-xs text-slate-500">Excess Capital Locked</div>
          <div className="text-2xl font-bold text-amber-700">{String(data.excess_inventory_exposure)}</div>
        </div>
        <div className="card p-4">
          <div className="text-xs text-slate-500">Dead Stock SKUs</div>
          <div className="text-2xl font-bold text-red-700">{String(data.dead_stock_count)}</div>
        </div>
        <div className="card p-4">
          <div className="text-xs text-slate-500">Demand Anomalies</div>
          <div className="text-2xl font-bold text-brand-700">{String(data.anomalies_detected)}</div>
        </div>
      </div>

      <div className="card overflow-x-auto">
        <div className="border-b border-slate-200 px-5 py-3">
          <h3 className="text-sm font-semibold text-slate-900">ABC-XYZ & Dynamic Reorder Point Analysis</h3>
        </div>
        {items.length === 0 ? (
          <div className="p-6 text-xs text-slate-500">No SKU analytics available yet.</div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
              <tr>
                <th className="px-3 py-2">Outlet / SKU</th>
                <th className="px-3 py-2">ABC-XYZ</th>
                <th className="px-3 py-2">Stock</th>
                <th className="px-3 py-2">Dynamic ROP</th>
                <th className="px-3 py-2">Safety Stock</th>
                <th className="px-3 py-2">Stockout Prob</th>
                <th className="px-3 py-2">Capital</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {items.slice(0, 25).map((it, idx) => (
                <tr key={idx}>
                  <td className="px-3 py-2">
                    <span className="font-mono text-brand-700">{String(it.outlet_code)}</span> ·{" "}
                    <span className="font-mono font-semibold">{String(it.sku)}</span>
                  </td>
                  <td className="px-3 py-2 font-mono font-bold">
                    {String(it.abc_class)}-{String(it.xyz_class)}
                  </td>
                  <td className="px-3 py-2">{it.current_stock !== null ? String(it.current_stock) : "—"}</td>
                  <td className="px-3 py-2">{String(it.dynamic_reorder_point)}</td>
                  <td className="px-3 py-2">{String(it.dynamic_safety_stock)}</td>
                  <td className="px-3 py-2">
                    {it.stockout_probability_pct !== null ? `${String(it.stockout_probability_pct)}%` : "—"}
                  </td>
                  <td className="px-3 py-2">{String(it.working_capital_value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <div className="card overflow-x-auto">
        <div className="border-b border-slate-200 px-5 py-3">
          <h3 className="text-sm font-semibold text-slate-900">Supplier Performance</h3>
        </div>
        {suppliers.length === 0 ? (
          <div className="p-6 text-xs text-slate-500">No supplier purchase orders recorded yet.</div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
              <tr>
                <th className="px-4 py-2">Supplier</th>
                <th className="px-4 py-2">PO Count</th>
                <th className="px-4 py-2">Total Spend</th>
                <th className="px-4 py-2">Fulfilment Rate</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {suppliers.map((s) => (
                <tr key={String(s.supplier_id)}>
                  <td className="px-4 py-2 font-medium">{String(s.supplier_name)}</td>
                  <td className="px-4 py-2">{String(s.po_count)}</td>
                  <td className="px-4 py-2">{String(s.total_spend)}</td>
                  <td className="px-4 py-2">
                    {s.fulfilment_rate_pct !== null ? `${String(s.fulfilment_rate_pct)}%` : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
