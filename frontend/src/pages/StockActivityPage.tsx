import React from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowDownRight, ArrowUpRight, History, Package } from "lucide-react";
import { api } from "@/services/api";

function label(type: string) {
  const m: Record<string,string> = { stock_added: 'Stock added', stock_removed: 'Stock removed', stock_corrected: 'Stock corrected', grn_receipt: 'Stock received', manual_adjustment: 'Stock adjusted' };
  return m[type] || type.replace(/_/g,' ');
}

export function StockActivityPage() {
  const moves = useQuery({ queryKey: ['inventory-movements'], queryFn: api.listInventoryMovements });
  const rows = (moves.data || []) as any[];
  return (
    <div className="space-y-6">
      <div>
        <h1 className="page-title">Stock activity</h1>
        <p className="page-sub">A simple history of stock added, removed, received, and corrected.</p>
      </div>

      <div className="card overflow-hidden">
        {moves.isLoading ? <div className="p-8 text-sm text-slate-500">Loading activity...</div> : rows.length === 0 ? (
          <div className="p-10 text-center"><div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-stone-100"><History className="h-7 w-7 text-slate-400"/></div><h3 className="mt-4 text-base font-semibold text-slate-900">No stock activity yet</h3><p className="mt-1 text-sm text-slate-500">When you add or remove stock, it will show up here.</p></div>
        ) : (
          <div className="divide-y divide-stone-100">
            {rows.map((m:any) => {
              const delta = Number(m.quantity_delta || 0);
              const positive = delta >= 0;
              return (
                <div key={m.id} className="flex items-center gap-4 px-5 py-4">
                  <div className={`flex h-10 w-10 items-center justify-center rounded-2xl ${positive ? 'bg-emerald-50 text-emerald-700' : 'bg-rose-50 text-rose-700'}`}>
                    {positive ? <ArrowUpRight className="h-5 w-5"/> : <ArrowDownRight className="h-5 w-5"/>}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                      <span className="text-sm font-semibold text-slate-900">{label(m.movement_type)}</span>
                      <span className="text-sm text-slate-500">·</span>
                      <span className="text-sm text-slate-700">{m.sku}</span>
                      {m.outlet_code && <span className="rounded-full bg-stone-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">{m.outlet_code}</span>}
                    </div>
                    <div className="mt-0.5 text-xs text-slate-500">{new Date(m.created_at).toLocaleString()} · Stock: {Number(m.previous_stock_qty).toLocaleString()} → {Number(m.new_stock_qty).toLocaleString()}</div>
                  </div>
                  <div className={`text-sm font-bold ${positive ? 'text-emerald-700' : 'text-rose-700'}`}>{positive ? '+' : ''}{delta.toLocaleString()}</div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
