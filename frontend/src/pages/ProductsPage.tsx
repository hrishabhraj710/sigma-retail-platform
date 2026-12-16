import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Search, X } from "lucide-react";
import { api } from "@/services/api";
import type { Product } from "@/types";

export function ProductsPage() {
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const { data: categories = [] } = useQuery({
    queryKey: ["product-categories"],
    queryFn: api.listCategories,
  });

  const { data, isLoading } = useQuery({
    queryKey: ["products", search, category],
    queryFn: () => api.listProducts({ search, category, page: 1, page_size: 50 }),
  });

  const { data: detail } = useQuery({
    queryKey: ["product-detail", selectedId],
    queryFn: () => api.getProductDetail(selectedId!),
    enabled: Boolean(selectedId),
  });

  const products = data?.items || [];

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-slate-900">Product Catalogue</h2>
        <p className="text-sm text-slate-500">
          Canonical SKUs imported into your SIGMA workspace ({data?.total ?? 0} total)
        </p>
      </div>

      <div className="card flex flex-wrap items-center gap-3 p-4">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            className="form-input pl-9"
            placeholder="Search by SKU, barcode, or product name..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <select
          className="form-input w-48"
          value={category}
          onChange={(e) => setCategory(e.target.value)}
        >
          <option value="">All Categories</option>
          {categories.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
      </div>

      <div className="card overflow-hidden">
        {isLoading ? (
          <div className="p-6 text-sm text-slate-500">Loading products...</div>
        ) : products.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">
            No products found. Import a Product Master CSV or XLSX file in the Data Centre.
          </div>
        ) : (
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">SKU</th>
                <th className="px-4 py-3">Product Name</th>
                <th className="px-4 py-3">Barcode</th>
                <th className="px-4 py-3">Category</th>
                <th className="px-4 py-3">UOM</th>
                <th className="px-4 py-3 text-right">Selling Price</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {products.map((p: Product) => (
                <tr
                  key={p.id}
                  onClick={() => setSelectedId(p.id)}
                  className="cursor-pointer hover:bg-slate-50"
                >
                  <td className="px-4 py-3 font-mono text-xs font-semibold text-brand-700">
                    {p.sku}
                  </td>
                  <td className="px-4 py-3 font-medium text-slate-900">{p.product_name}</td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-500">
                    {p.barcode || "—"}
                  </td>
                  <td className="px-4 py-3 text-slate-600">{p.category || "—"}</td>
                  <td className="px-4 py-3 uppercase text-xs text-slate-600">
                    {p.unit_of_measure}
                  </td>
                  <td className="px-4 py-3 text-right font-medium text-slate-900">
                    {p.selling_price}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {selectedId && detail && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <div className="card w-full max-w-xl p-6">
            <div className="flex items-start justify-between">
              <div>
                <div className="font-mono text-xs text-brand-700">{detail.product.sku}</div>
                <h3 className="text-lg font-bold text-slate-900">{detail.product.product_name}</h3>
              </div>
              <button
                type="button"
                onClick={() => setSelectedId(null)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="mt-4 grid grid-cols-2 gap-3 text-xs">
              <div>
                <span className="text-slate-500">Barcode:</span>{" "}
                <span className="font-medium">{detail.product.barcode || "—"}</span>
              </div>
              <div>
                <span className="text-slate-500">UOM:</span>{" "}
                <span className="font-medium uppercase">{detail.product.unit_of_measure}</span>
              </div>
              <div>
                <span className="text-slate-500">Selling Price:</span>{" "}
                <span className="font-medium">{detail.product.selling_price}</span>
              </div>
              <div>
                <span className="text-slate-500">Cost Price:</span>{" "}
                <span className="font-medium">{detail.product.cost_price}</span>
              </div>
            </div>
            <div className="mt-5">
              <h4 className="text-xs font-semibold uppercase text-slate-500">
                Recent Inventory Snapshots
              </h4>
              {detail.recent_snapshots.length === 0 ? (
                <p className="mt-2 text-xs text-slate-500">No inventory snapshots recorded yet.</p>
              ) : (
                <ul className="mt-2 divide-y divide-slate-100 text-xs">
                  {detail.recent_snapshots.map((s) => (
                    <li key={s.id} className="flex justify-between py-1.5">
                      <span>
                        {s.outlet_code} — {s.outlet_name}
                      </span>
                      <span className="font-semibold">{s.quantity_on_hand}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
