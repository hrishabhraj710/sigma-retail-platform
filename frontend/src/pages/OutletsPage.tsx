import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { api } from "@/services/api";
import type { Outlet } from "@/types";

export function OutletsPage() {
  const qc = useQueryClient();
  const { data: outlets = [], isLoading } = useQuery({
    queryKey: ["outlets"],
    queryFn: api.listOutlets,
  });

  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState({ outlet_name: "", outlet_code: "", city: "", address: "" });
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const createMut = useMutation({
    mutationFn: api.createOutlet,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["outlets"] });
      void qc.invalidateQueries({ queryKey: ["dashboard-overview"] });
      setShowAdd(false);
      setForm({ outlet_name: "", outlet_code: "", city: "", address: "" });
      setErrMsg(null);
    },
    onError: (err: Error) => setErrMsg(err.message),
  });

  const toggleMut = useMutation({
    mutationFn: ({ id, status }: { id: string; status: "active" | "inactive" }) =>
      api.updateOutlet(id, { status }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["outlets"] });
      void qc.invalidateQueries({ queryKey: ["dashboard-overview"] });
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-slate-900">Outlets</h2>
          <p className="text-sm text-slate-500">Manage retail stores in your workspace</p>
        </div>
        <button type="button" onClick={() => setShowAdd(!showAdd)} className="btn-primary">
          <Plus className="h-4 w-4" />
          Add Outlet
        </button>
      </div>

      {showAdd && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            createMut.mutate(form);
          }}
          className="card space-y-4 p-5"
        >
          <h3 className="text-sm font-semibold text-slate-900">New Outlet</h3>
          {errMsg && <div className="text-xs text-red-600">{errMsg}</div>}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
            <input
              className="form-input"
              placeholder="Outlet Name *"
              value={form.outlet_name}
              onChange={(e) => setForm({ ...form, outlet_name: e.target.value })}
              required
            />
            <input
              className="form-input"
              placeholder="Outlet Code (e.g. STR-02) *"
              value={form.outlet_code}
              onChange={(e) => setForm({ ...form, outlet_code: e.target.value })}
              required
            />
            <input
              className="form-input"
              placeholder="City"
              value={form.city}
              onChange={(e) => setForm({ ...form, city: e.target.value })}
            />
            <input
              className="form-input"
              placeholder="Address"
              value={form.address}
              onChange={(e) => setForm({ ...form, address: e.target.value })}
            />
          </div>
          <div className="flex gap-2">
            <button type="submit" disabled={createMut.isPending} className="btn-primary">
              Save Outlet
            </button>
            <button type="button" onClick={() => setShowAdd(false)} className="btn-secondary">
              Cancel
            </button>
          </div>
        </form>
      )}

      <div className="card overflow-hidden">
        {isLoading ? (
          <div className="p-6 text-sm text-slate-500">Loading outlets...</div>
        ) : outlets.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">
            No outlets configured yet. Add your first outlet to begin importing store data.
          </div>
        ) : (
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Code</th>
                <th className="px-4 py-3">Name</th>
                <th className="px-4 py-3">City</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {outlets.map((o: Outlet) => (
                <tr key={o.id}>
                  <td className="px-4 py-3 font-mono text-xs font-semibold text-slate-800">
                    {o.outlet_code}
                  </td>
                  <td className="px-4 py-3 font-medium text-slate-900">{o.outlet_name}</td>
                  <td className="px-4 py-3 text-slate-600">{o.city || "—"}</td>
                  <td className="px-4 py-3">
                    <span
                      className={`badge ${
                        o.status === "active"
                          ? "bg-emerald-100 text-emerald-800"
                          : "bg-slate-200 text-slate-700"
                      }`}
                    >
                      {o.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <button
                      type="button"
                      onClick={() =>
                        toggleMut.mutate({
                          id: o.id,
                          status: o.status === "active" ? "inactive" : "active",
                        })
                      }
                      className="text-xs font-medium text-brand-700 hover:underline"
                    >
                      {o.status === "active" ? "Deactivate" : "Activate"}
                    </button>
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
