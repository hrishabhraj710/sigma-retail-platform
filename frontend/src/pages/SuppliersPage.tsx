import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { api } from "@/services/api";
import type { Product } from "@/types";

export function SuppliersPage() {
  const qc = useQueryClient();
  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState({
    supplier_name: "",
    supplier_code: "",
    contact_name: "",
    email: "",
    phone: "",
    payment_terms: "Net 30",
    default_lead_time_days: 3,
  });
  const [mapSupplierId, setMapSupplierId] = useState<string | null>(null);
  const [mapForm, setMapForm] = useState({
    product_id: "",
    unit_cost: 0,
    lead_time_days: 3,
    moq: 1,
    is_preferred: true,
  });

  const { data: suppliers = [], isLoading } = useQuery({
    queryKey: ["suppliers"],
    queryFn: api.listSuppliers,
  });

  const { data: productPage } = useQuery({
    queryKey: ["products", "", ""],
    queryFn: () => api.listProducts({ page: 1, page_size: 200 }),
  });
  const products = productPage?.items || [];

  const createMut = useMutation({
    mutationFn: () => api.createSupplier(form),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["suppliers"] });
      setShowAdd(false);
      setForm({
        supplier_name: "",
        supplier_code: "",
        contact_name: "",
        email: "",
        phone: "",
        payment_terms: "Net 30",
        default_lead_time_days: 3,
      });
    },
  });

  const toggleMut = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      api.updateSupplier(id, { status }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["suppliers"] }),
  });

  const mapMut = useMutation({
    mutationFn: () => api.mapSupplierProduct(mapSupplierId!, mapForm),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["suppliers"] });
      setMapSupplierId(null);
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-slate-900">Suppliers & Product Mappings</h2>
          <p className="text-sm text-slate-500">
            Manage supplier contacts, lead times, payment terms, and SKU cost mappings
          </p>
        </div>
        <button type="button" onClick={() => setShowAdd(!showAdd)} className="btn-primary">
          <Plus className="h-4 w-4" /> Add Supplier
        </button>
      </div>

      {showAdd && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            createMut.mutate();
          }}
          className="card grid grid-cols-1 gap-3 p-5 sm:grid-cols-3 text-xs"
        >
          <input
            className="form-input"
            placeholder="Supplier Name *"
            value={form.supplier_name}
            onChange={(e) => setForm({ ...form, supplier_name: e.target.value })}
            required
          />
          <input
            className="form-input"
            placeholder="Code (e.g. SUP-01) *"
            value={form.supplier_code}
            onChange={(e) => setForm({ ...form, supplier_code: e.target.value })}
            required
          />
          <input
            className="form-input"
            placeholder="Contact Name"
            value={form.contact_name}
            onChange={(e) => setForm({ ...form, contact_name: e.target.value })}
          />
          <input
            className="form-input"
            placeholder="Email"
            value={form.email}
            onChange={(e) => setForm({ ...form, email: e.target.value })}
          />
          <input
            className="form-input"
            placeholder="Payment Terms (e.g. Net 30)"
            value={form.payment_terms}
            onChange={(e) => setForm({ ...form, payment_terms: e.target.value })}
          />
          <input
            type="number"
            min={0}
            className="form-input"
            placeholder="Lead Time (days)"
            value={form.default_lead_time_days}
            onChange={(e) => setForm({ ...form, default_lead_time_days: Number(e.target.value) })}
          />
          <div className="sm:col-span-3 flex gap-2">
            <button type="submit" className="btn-primary">Save Supplier</button>
            <button type="button" onClick={() => setShowAdd(false)} className="btn-secondary">Cancel</button>
          </div>
        </form>
      )}

      {mapSupplierId && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            mapMut.mutate();
          }}
          className="card grid grid-cols-1 gap-3 p-5 sm:grid-cols-4 text-xs"
        >
          <select
            className="form-input"
            value={mapForm.product_id}
            onChange={(e) => setMapForm({ ...mapForm, product_id: e.target.value })}
            required
          >
            <option value="">-- Select SKU --</option>
            {products.map((p: Product) => (
              <option key={p.id} value={p.id}>
                {p.sku} — {p.product_name}
              </option>
            ))}
          </select>
          <input
            type="number"
            step="0.01"
            min={0}
            className="form-input"
            placeholder="Unit Cost"
            value={mapForm.unit_cost}
            onChange={(e) => setMapForm({ ...mapForm, unit_cost: Number(e.target.value) })}
            required
          />
          <input
            type="number"
            min={0}
            className="form-input"
            placeholder="Lead Time (days)"
            value={mapForm.lead_time_days}
            onChange={(e) => setMapForm({ ...mapForm, lead_time_days: Number(e.target.value) })}
          />
          <input
            type="number"
            min={1}
            className="form-input"
            placeholder="MOQ"
            value={mapForm.moq}
            onChange={(e) => setMapForm({ ...mapForm, moq: Number(e.target.value) })}
          />
          <div className="sm:col-span-4 flex gap-2">
            <button type="submit" className="btn-primary">Map Product</button>
            <button type="button" onClick={() => setMapSupplierId(null)} className="btn-secondary">Cancel</button>
          </div>
        </form>
      )}

      <div className="space-y-4">
        {isLoading ? (
          <div className="text-sm text-slate-500">Loading suppliers...</div>
        ) : suppliers.length === 0 ? (
          <div className="card p-8 text-center text-sm text-slate-500">
            No suppliers added yet. Add a supplier to create purchase orders.
          </div>
        ) : (
          suppliers.map((s) => (
            <div key={String(s.id)} className="card p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <span className="font-mono text-xs text-brand-700">{String(s.supplier_code)}</span>
                  <h3 className="text-base font-bold text-slate-900">{String(s.supplier_name)}</h3>
                  <div className="text-xs text-slate-500">
                    Lead Time: {String(s.default_lead_time_days)}d · Terms: {String(s.payment_terms || "—")}
                  </div>
                </div>
                <div className="flex items-center gap-3 text-xs">
                  <button
                    type="button"
                    onClick={() => setMapSupplierId(String(s.id))}
                    className="btn-secondary"
                  >
                    Map Product
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      toggleMut.mutate({
                        id: String(s.id),
                        status: s.status === "active" ? "inactive" : "active",
                      })
                    }
                    className="font-medium text-brand-700 hover:underline"
                  >
                    {s.status === "active" ? "Deactivate" : "Activate"}
                  </button>
                </div>
              </div>
              {Array.isArray(s.products) && s.products.length > 0 && (
                <div className="rounded-lg bg-slate-50 p-3 text-xs">
                  <div className="mb-1 font-semibold text-slate-700">Mapped Products:</div>
                  <div className="flex flex-wrap gap-2">
                    {(s.products as Array<Record<string, unknown>>).map((sp) => (
                      <span key={String(sp.id)} className="rounded bg-white px-2 py-1 border border-slate-200">
                        {String(sp.sku)} @ {String(sp.unit_cost)} ({String(sp.lead_time_days)}d, MOQ {String(sp.moq)})
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
}
