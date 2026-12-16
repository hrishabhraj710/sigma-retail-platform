import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, X } from "lucide-react";
import { api } from "@/services/api";
import type { Product } from "@/types";

export function SkuMatchingPage() {
  const qc = useQueryClient();
  const [selectedTarget, setSelectedTarget] = useState<Record<string, string>>({});

  const { data: mappings = [], isLoading } = useQuery({
    queryKey: ["sku-mappings"],
    queryFn: () => api.listSkuMappings(),
  });

  const { data: productPage } = useQuery({
    queryKey: ["products", "", ""],
    queryFn: () => api.listProducts({ page: 1, page_size: 200 }),
  });
  const products = productPage?.items || [];

  const approveMut = useMutation({
    mutationFn: ({ id, productId }: { id: string; productId: string }) =>
      api.approveSkuMapping(id, productId),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["sku-mappings"] }),
  });

  const rejectMut = useMutation({
    mutationFn: (id: string) => api.rejectSkuMapping(id),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["sku-mappings"] }),
  });

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-slate-900">SKU Matching & Data Quality</h2>
        <p className="text-sm text-slate-500">
          Review unmatched source SKUs from POS/inventory imports and approve or reject canonical product mappings
        </p>
      </div>

      <div className="card overflow-x-auto">
        {isLoading ? (
          <div className="p-6 text-sm text-slate-500">Loading SKU mappings...</div>
        ) : mappings.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">
            No unresolved SKU mappings. Unmatched SKUs discovered during import validation appear here.
          </div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Source SKU</th>
                <th className="px-4 py-3">Source System</th>
                <th className="px-4 py-3">Suggestion / Reason</th>
                <th className="px-4 py-3">Target Product</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {mappings.map((m) => {
                const id = String(m.id);
                const targetVal =
                  selectedTarget[id] ||
                  (m.approved_product_id ? String(m.approved_product_id) : "") ||
                  (m.suggested_product_id ? String(m.suggested_product_id) : "");
                return (
                  <tr key={id}>
                    <td className="px-4 py-3 font-mono font-semibold text-slate-900">
                      {String(m.source_sku)}
                    </td>
                    <td className="px-4 py-3 text-slate-600">{String(m.source_system)}</td>
                    <td className="px-4 py-3 text-slate-600">{String(m.match_reason)}</td>
                    <td className="px-4 py-3">
                      <select
                        className="form-input text-xs"
                        value={targetVal}
                        disabled={m.status !== "pending_review"}
                        onChange={(e) =>
                          setSelectedTarget({ ...selectedTarget, [id]: e.target.value })
                        }
                      >
                        <option value="">-- Select Product --</option>
                        {products.map((p: Product) => (
                          <option key={p.id} value={p.id}>
                            {p.sku} — {p.product_name}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`badge ${
                          m.status === "approved"
                            ? "bg-emerald-100 text-emerald-800"
                            : m.status === "rejected"
                            ? "bg-red-100 text-red-800"
                            : "bg-amber-100 text-amber-800"
                        }`}
                      >
                        {String(m.status).replace("_", " ")}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">
                      {m.status === "pending_review" && (
                        <div className="inline-flex gap-2">
                          <button
                            type="button"
                            disabled={!targetVal || approveMut.isPending}
                            onClick={() => approveMut.mutate({ id, productId: targetVal })}
                            className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2.5 py-1 text-white hover:bg-emerald-700 disabled:opacity-40"
                          >
                            <Check className="h-3.5 w-3.5" /> Approve
                          </button>
                          <button
                            type="button"
                            disabled={rejectMut.isPending}
                            onClick={() => rejectMut.mutate(id)}
                            className="inline-flex items-center gap-1 rounded bg-slate-200 px-2.5 py-1 text-slate-700 hover:bg-slate-300"
                          >
                            <X className="h-3.5 w-3.5" /> Reject
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
