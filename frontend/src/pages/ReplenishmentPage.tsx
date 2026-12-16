import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, X } from "lucide-react";
import { api } from "@/services/api";

export function ReplenishmentPage() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [safetyDays, setSafetyDays] = useState(5);
  const [leadDays, setLeadDays] = useState(3);
  const [moq, setMoq] = useState(1);

  const { data: recs = [], isLoading } = useQuery({
    queryKey: ["replenishment"],
    queryFn: api.listReplenishment,
  });

  const genMut = useMutation({
    mutationFn: () =>
      api.generateReplenishment({
        safety_stock_days: safetyDays,
        lead_time_days: leadDays,
        moq,
        horizon_days: 14,
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["replenishment"] });
      void qc.invalidateQueries({ queryKey: ["intelligence-dashboard"] });
    },
  });

  const decideMut = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: "approved" | "dismissed" }) =>
      api.decideReplenishment(id, decision),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["replenishment"] });
      void qc.invalidateQueries({ queryKey: ["intelligence-dashboard"] });
    },
  });

  const draftPoMut = useMutation({
    mutationFn: (recId: string) => api.createDraftPoFromRec(recId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["purchase-orders"] });
      navigate("/procurement");
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-slate-900">Replenishment Recommendations</h2>
        <p className="text-sm text-slate-500">
          Explainable reorder suggestions. Human review required — SIGMA never issues POs or alters inventory automatically.
        </p>
      </div>

      <div className="card flex flex-wrap items-end gap-4 p-4 text-xs">
        <div>
          <label className="mb-1 block font-medium text-slate-700">Safety Stock (Days)</label>
          <input
            type="number"
            min={0}
            className="form-input w-32"
            value={safetyDays}
            onChange={(e) => setSafetyDays(Number(e.target.value))}
          />
        </div>
        <div>
          <label className="mb-1 block font-medium text-slate-700">Supplier Lead Time (Days)</label>
          <input
            type="number"
            min={0}
            className="form-input w-36"
            value={leadDays}
            onChange={(e) => setLeadDays(Number(e.target.value))}
          />
        </div>
        <div>
          <label className="mb-1 block font-medium text-slate-700">Default MOQ</label>
          <input
            type="number"
            min={1}
            className="form-input w-28"
            value={moq}
            onChange={(e) => setMoq(Number(e.target.value))}
          />
        </div>
        <button
          type="button"
          disabled={genMut.isPending}
          onClick={() => genMut.mutate()}
          className="btn-primary"
        >
          {genMut.isPending ? "Calculating..." : "Calculate Recommendations"}
        </button>
      </div>

      <div className="card overflow-x-auto">
        {isLoading ? (
          <div className="p-6 text-sm text-slate-500">Loading recommendations...</div>
        ) : recs.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">
            No replenishment recommendations yet. Click "Calculate Recommendations" above.
          </div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Outlet / SKU</th>
                <th className="px-4 py-3">Current Stock</th>
                <th className="px-4 py-3">Reorder Qty</th>
                <th className="px-4 py-3">Coverage</th>
                <th className="px-4 py-3">Explanation</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Decision</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {recs.map((r) => (
                <tr key={String(r.id)}>
                  <td className="px-4 py-3">
                    <div className="font-mono text-brand-700">{String(r.outlet_code)}</div>
                    <div className="font-semibold text-slate-900">
                      {String(r.sku)} — {String(r.product_name)}
                    </div>
                  </td>
                  <td className="px-4 py-3">{String(r.current_stock_qty)}</td>
                  <td className="px-4 py-3 font-bold text-slate-900">
                    {String(r.suggested_reorder_qty)}
                  </td>
                  <td className="px-4 py-3">
                    {r.expected_coverage_days ? `${String(r.expected_coverage_days)}d` : "—"}
                  </td>
                  <td className="max-w-md px-4 py-3 text-slate-600">{String(r.explanation)}</td>
                  <td className="px-4 py-3">
                    <span
                      className={`badge ${
                        r.status === "approved"
                          ? "bg-emerald-100 text-emerald-800"
                          : r.status === "dismissed"
                          ? "bg-slate-200 text-slate-700"
                          : "bg-amber-100 text-amber-800"
                      }`}
                    >
                      {String(r.status)}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right">
                    {r.status === "pending" && (
                      <div className="inline-flex gap-1.5">
                        <button
                          type="button"
                          onClick={() => decideMut.mutate({ id: String(r.id), decision: "approved" })}
                          className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2 py-1 text-white hover:bg-emerald-700"
                        >
                          <Check className="h-3.5 w-3.5" /> Approve
                        </button>
                        <button
                          type="button"
                          onClick={() => decideMut.mutate({ id: String(r.id), decision: "dismissed" })}
                          className="inline-flex items-center gap-1 rounded bg-slate-200 px-2 py-1 text-slate-700 hover:bg-slate-300"
                        >
                          <X className="h-3.5 w-3.5" /> Dismiss
                        </button>
                      </div>
                    )}
                    {r.status === "approved" && (
                      <button
                        type="button"
                        onClick={() => draftPoMut.mutate(String(r.id))}
                        className="rounded bg-brand-800 px-2.5 py-1 text-white hover:bg-brand-700"
                      >
                        Create Draft PO
                      </button>
                    )}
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
