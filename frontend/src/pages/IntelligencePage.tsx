import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, RefreshCw } from "lucide-react";
import { api } from "@/services/api";

export function IntelligencePage() {
  const qc = useQueryClient();
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ["intelligence-dashboard"],
    queryFn: api.getIntelligenceDashboard,
  });

  const runCycle = useMutation({
    mutationFn: async () => {
      await api.generateForecasts({ method: "moving_average", horizon_days: 14, lookback_days: 30 });
      await api.detectRisks();
      await api.generateReplenishment({
        safety_stock_days: 5,
        lead_time_days: 3,
        moq: 1,
        horizon_days: 14,
      });
    },
    onSuccess: () => {
      setStatusMsg("Intelligence cycle completed: forecasts, risks, and replenishment updated.");
      void qc.invalidateQueries({ queryKey: ["intelligence-dashboard"] });
      void qc.invalidateQueries({ queryKey: ["risks"] });
      void qc.invalidateQueries({ queryKey: ["forecasts"] });
      void qc.invalidateQueries({ queryKey: ["replenishment"] });
    },
  });

  if (isLoading || !data) {
    return <div className="text-sm text-slate-500">Loading intelligence dashboard...</div>;
  }

  const trends = (data.demand_trends as Array<{ date: string; units: number; revenue: number }>) || [];
  const maxUnits = Math.max(...trends.map((t) => t.units), 1);
  const risks = (data.highest_risk_products as Array<Record<string, unknown>>) || [];
  const updates = (data.recent_intelligence_updates as Array<Record<string, unknown>>) || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900">Intelligence Command Centre</h2>
          <p className="text-sm text-slate-500">
            Real-time retail risk detection, demand trends, and replenishment priorities
          </p>
        </div>
        <button
          type="button"
          disabled={runCycle.isPending}
          onClick={() => runCycle.mutate()}
          className="btn-primary"
        >
          <RefreshCw className={`h-4 w-4 ${runCycle.isPending ? "animate-spin" : ""}`} />
          {runCycle.isPending ? "Running Engine..." : "Run Intelligence Engine"}
        </button>
      </div>

      {statusMsg && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800">
          {statusMsg}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <div className="card p-4">
          <div className="text-xs text-slate-500">SKUs Analysed</div>
          <div className="mt-1 text-2xl font-bold text-slate-900">{String(data.total_skus_analysed)}</div>
        </div>
        <div className="card p-4">
          <div className="text-xs text-slate-500">Outlets</div>
          <div className="mt-1 text-2xl font-bold text-slate-900">{String(data.total_outlets)}</div>
        </div>
        <div className="card p-4">
          <div className="text-xs text-red-700">Stockout Risks</div>
          <div className="mt-1 text-2xl font-bold text-red-700">{String(data.stockout_risks_count)}</div>
        </div>
        <div className="card p-4">
          <div className="text-xs text-amber-700">Overstock Risks</div>
          <div className="mt-1 text-2xl font-bold text-amber-700">{String(data.overstock_risks_count)}</div>
        </div>
        <div className="card p-4">
          <div className="text-xs text-brand-700">Need Replenishment</div>
          <div className="mt-1 text-2xl font-bold text-brand-700">
            {String(data.products_requiring_replenishment)}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="card p-5">
          <h3 className="text-sm font-semibold text-slate-900">Demand Trend (Daily Units Sold)</h3>
          {trends.length === 0 ? (
            <p className="mt-4 text-xs text-slate-500">
              No sales data imported yet. Import historical sales in the Data Centre.
            </p>
          ) : (
            <div className="mt-4 flex h-40 items-end gap-1.5 border-b border-slate-200 pb-2">
              {trends.slice(-20).map((t) => (
                <div key={t.date} className="flex flex-1 flex-col items-center gap-1" title={`${t.date}: ${t.units} units`}>
                  <div
                    className="w-full rounded-t bg-brand-600"
                    style={{ height: `${Math.max((t.units / maxUnits) * 100, 6)}%` }}
                  />
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="card p-5">
          <h3 className="text-sm font-semibold text-slate-900">Recent Intelligence Updates</h3>
          {updates.length === 0 ? (
            <p className="mt-4 text-xs text-slate-500">
              Click "Run Intelligence Engine" after importing sales and inventory to generate insights.
            </p>
          ) : (
            <ul className="mt-3 divide-y divide-slate-100 text-xs">
              {updates.map((u) => (
                <li key={String(u.id)} className="flex items-center justify-between py-2">
                  <span className="font-medium text-slate-800">{String(u.action)}</span>
                  <span className="text-slate-400">
                    {new Date(String(u.created_at)).toLocaleString()}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      <div className="card overflow-hidden">
        <div className="flex items-center gap-2 border-b border-slate-200 px-5 py-3.5">
          <AlertTriangle className="h-4 w-4 text-amber-500" />
          <h3 className="text-sm font-semibold text-slate-900">Highest-Risk Products</h3>
        </div>
        {risks.length === 0 ? (
          <div className="p-6 text-xs text-slate-500">No inventory risks detected yet.</div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
              <tr>
                <th className="px-4 py-2.5">Severity</th>
                <th className="px-4 py-2.5">Type</th>
                <th className="px-4 py-2.5">Outlet</th>
                <th className="px-4 py-2.5">SKU / Product</th>
                <th className="px-4 py-2.5">Reason</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {risks.map((r) => (
                <tr key={String(r.id)}>
                  <td className="px-4 py-2.5">
                    <span
                      className={`badge uppercase ${
                        r.severity === "critical"
                          ? "bg-red-100 text-red-800"
                          : r.severity === "high"
                          ? "bg-orange-100 text-orange-800"
                          : r.severity === "medium"
                          ? "bg-amber-100 text-amber-800"
                          : "bg-slate-100 text-slate-700"
                      }`}
                    >
                      {String(r.severity)}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 font-medium">{String(r.risk_type).replace("_", " ")}</td>
                  <td className="px-4 py-2.5 font-mono">{String(r.outlet_code)}</td>
                  <td className="px-4 py-2.5">
                    <span className="font-mono font-semibold">{String(r.sku)}</span> —{" "}
                    {String(r.product_name)}
                  </td>
                  <td className="px-4 py-2.5 text-slate-600">{String(r.reason)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
