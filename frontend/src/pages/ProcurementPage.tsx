import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/services/api";

export function ProcurementPage() {
  const qc = useQueryClient();
  const [grnPo, setGrnPo] = useState<Record<string, unknown> | null>(null);
  const [grnQtys, setGrnQtys] = useState<Record<string, number>>({});
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const { data: dash } = useQuery({
    queryKey: ["procurement-dashboard"],
    queryFn: api.getProcurementDashboard,
  });

  const { data: pos = [] } = useQuery({
    queryKey: ["purchase-orders"],
    queryFn: () => api.listPurchaseOrders(),
  });

  const { data: movements = [] } = useQuery({
    queryKey: ["inventory-movements"],
    queryFn: api.listInventoryMovements,
  });

  const invalidateAll = () => {
    void qc.invalidateQueries({ queryKey: ["purchase-orders"] });
    void qc.invalidateQueries({ queryKey: ["procurement-dashboard"] });
    void qc.invalidateQueries({ queryKey: ["inventory-movements"] });
    void qc.invalidateQueries({ queryKey: ["dashboard-overview"] });
    void qc.invalidateQueries({ queryKey: ["analytics-overview"] });
  };

  const actionMut = useMutation({
    mutationFn: async ({ id, action }: { id: string; action: string }) => {
      if (action === "submit") return api.submitPo(id);
      if (action === "approve") return api.approvePo(id);
      if (action === "send") return api.markPoSent(id);
      return api.rejectPo(id, "Rejected during review");
    },
    onSuccess: invalidateAll,
    onError: (e: Error) => setErrMsg(e.message),
  });

  const grnMut = useMutation({
    mutationFn: async () => {
      if (!grnPo) return;
      const items = (grnPo.items as Array<Record<string, unknown>>).map((it) => ({
        po_item_id: it.id,
        accepted_qty: grnQtys[String(it.id)] ?? 0,
        damaged_qty: 0,
        missing_qty: 0,
        rejected_qty: 0,
      }));
      return api.createGrn({
        purchase_order_id: grnPo.id,
        idempotency_key: `grn-${grnPo.id}-${Date.now()}`,
        items,
      });
    },
    onSuccess: () => {
      setGrnPo(null);
      setGrnQtys({});
      setErrMsg(null);
      invalidateAll();
    },
    onError: (e: Error) => setErrMsg(e.message),
  });

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-slate-900">Procurement & Store Receiving</h2>
        <p className="text-sm text-slate-500">
          Purchase orders, human approvals, goods received notes (GRN), and inventory movement ledger
        </p>
      </div>

      {errMsg && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-2 text-xs text-red-700">
          {errMsg}
        </div>
      )}

      {dash && (
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
          <div className="card p-4">
            <div className="text-xs text-slate-500">Pending Approvals</div>
            <div className="text-2xl font-bold text-amber-700">{String(dash.pending_approvals)}</div>
          </div>
          <div className="card p-4">
            <div className="text-xs text-slate-500">Open POs</div>
            <div className="text-2xl font-bold text-slate-900">{String(dash.open_purchase_orders)}</div>
          </div>
          <div className="card p-4">
            <div className="text-xs text-slate-500">Partially Received</div>
            <div className="text-2xl font-bold text-brand-700">{String(dash.partially_received_orders)}</div>
          </div>
          <div className="card p-4">
            <div className="text-xs text-slate-500">Completed</div>
            <div className="text-2xl font-bold text-emerald-700">{String(dash.completed_purchases)}</div>
          </div>
          <div className="card p-4">
            <div className="text-xs text-slate-500">Outstanding Qty</div>
            <div className="text-2xl font-bold text-slate-800">{String(dash.outstanding_quantities)}</div>
          </div>
        </div>
      )}

      {/* PO Table */}
      <div className="card overflow-x-auto">
        <div className="border-b border-slate-200 px-5 py-3">
          <h3 className="text-sm font-semibold text-slate-900">Purchase Orders</h3>
        </div>
        {pos.length === 0 ? (
          <div className="p-6 text-xs text-slate-500">
            No purchase orders yet. Approve a replenishment recommendation and generate a draft PO.
          </div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
              <tr>
                <th className="px-4 py-2.5">PO #</th>
                <th className="px-4 py-2.5">Supplier</th>
                <th className="px-4 py-2.5">Outlet</th>
                <th className="px-4 py-2.5">Total</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {pos.map((po) => (
                <tr key={String(po.id)}>
                  <td className="px-4 py-2.5 font-mono font-semibold">{String(po.po_number)}</td>
                  <td className="px-4 py-2.5">{String(po.supplier_name)}</td>
                  <td className="px-4 py-2.5 font-mono">{String(po.outlet_code)}</td>
                  <td className="px-4 py-2.5 font-semibold">{String(po.total_amount)}</td>
                  <td className="px-4 py-2.5">
                    <span className="badge bg-slate-100 text-slate-800">
                      {String(po.status).replace("_", " ")}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 text-right space-x-2">
                    {po.status === "draft" && (
                      <button
                        type="button"
                        onClick={() => actionMut.mutate({ id: String(po.id), action: "submit" })}
                        className="text-brand-700 font-medium hover:underline"
                      >
                        Submit for Approval
                      </button>
                    )}
                    {po.status === "pending_approval" && (
                      <>
                        <button
                          type="button"
                          onClick={() => actionMut.mutate({ id: String(po.id), action: "approve" })}
                          className="text-emerald-700 font-medium hover:underline"
                        >
                          Approve
                        </button>
                        <button
                          type="button"
                          onClick={() => actionMut.mutate({ id: String(po.id), action: "reject" })}
                          className="text-red-700 font-medium hover:underline"
                        >
                          Reject
                        </button>
                      </>
                    )}
                    {po.status === "approved" && (
                      <button
                        type="button"
                        onClick={() => actionMut.mutate({ id: String(po.id), action: "send" })}
                        className="text-brand-700 font-medium hover:underline"
                      >
                        Mark Sent
                      </button>
                    )}
                    {(po.status === "approved" || po.status === "sent" || po.status === "partially_received") && (
                      <button
                        type="button"
                        onClick={() => {
                          setGrnPo(po);
                          const init: Record<string, number> = {};
                          (po.items as Array<Record<string, unknown>>).forEach((it) => {
                            init[String(it.id)] = Math.max(0, Number(it.ordered_qty) - Number(it.received_qty));
                          });
                          setGrnQtys(init);
                        }}
                        className="rounded bg-brand-800 px-2.5 py-1 text-white hover:bg-brand-700"
                      >
                        Receive Goods (GRN)
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {/* GRN Modal */}
      {grnPo && (
        <div className="card border-brand-300 p-5 space-y-4">
          <h3 className="text-sm font-bold text-slate-900">
            Record Goods Receipt — {String(grnPo.po_number)}
          </h3>
          {(grnPo.items as Array<Record<string, unknown>>).map((it) => (
            <div key={String(it.id)} className="flex items-center justify-between gap-4 text-xs">
              <span>
                <span className="font-mono font-semibold">{String(it.sku)}</span> — Ordered:{" "}
                {String(it.ordered_qty)}, Already Received: {String(it.received_qty)}
              </span>
              <input
                type="number"
                min={0}
                className="form-input w-28"
                value={grnQtys[String(it.id)] ?? 0}
                onChange={(e) =>
                  setGrnQtys({ ...grnQtys, [String(it.id)]: Number(e.target.value) })
                }
              />
            </div>
          ))}
          <div className="flex gap-2">
            <button type="button" onClick={() => grnMut.mutate()} className="btn-primary">
              Confirm Goods Receipt
            </button>
            <button type="button" onClick={() => setGrnPo(null)} className="btn-secondary">
              Cancel
            </button>
          </div>
        </div>
      )}

      {/* Inventory Movement Ledger */}
      <div className="card overflow-x-auto">
        <div className="border-b border-slate-200 px-5 py-3">
          <h3 className="text-sm font-semibold text-slate-900">Inventory Movement Ledger</h3>
        </div>
        {movements.length === 0 ? (
          <div className="p-6 text-xs text-slate-500">No inventory movements recorded yet.</div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
              <tr>
                <th className="px-4 py-2">Outlet</th>
                <th className="px-4 py-2">SKU</th>
                <th className="px-4 py-2">Type</th>
                <th className="px-4 py-2">Prev Stock</th>
                <th className="px-4 py-2">Delta</th>
                <th className="px-4 py-2">New Stock</th>
                <th className="px-4 py-2">Date</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {movements.map((m) => (
                <tr key={String(m.id)}>
                  <td className="px-4 py-2 font-mono">{String(m.outlet_code)}</td>
                  <td className="px-4 py-2 font-mono font-semibold">{String(m.sku)}</td>
                  <td className="px-4 py-2">{String(m.movement_type)}</td>
                  <td className="px-4 py-2">{String(m.previous_stock_qty)}</td>
                  <td className="px-4 py-2 font-semibold text-emerald-700">+{String(m.quantity_delta)}</td>
                  <td className="px-4 py-2 font-bold">{String(m.new_stock_qty)}</td>
                  <td className="px-4 py-2 text-slate-500">
                    {new Date(String(m.created_at)).toLocaleString()}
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
