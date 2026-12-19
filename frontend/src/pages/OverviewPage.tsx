import React, { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, ArrowRight, Boxes, CheckCircle2, Clock3, PackagePlus, ScanBarcode, Search, XCircle } from "lucide-react";
import { api } from "@/services/api";
import { useAuth } from "@/hooks/useAuth";

type SummaryItem = {
  product_id: string; sku: string; barcode?: string | null; product_name: string; category?: string | null; brand?: string | null; pack_size?: string | null;
  unit_of_measure: string; total_quantity: number; stock_status: "enough"|"running_low"|"out_of_stock"; outlets: any[];
  earliest_expiry?: string | null; expiring_soon?: boolean; expired_batches?: boolean; active_batches?: number;
  image_url?: string | null; image_source?: string | null;
};

function statusMeta(status: string) {
  if (status === "out_of_stock") return { label: "Out of stock", cls: "bg-rose-50 text-rose-700 ring-rose-200", dot: "bg-rose-500" };
  if (status === "running_low") return { label: "Running low", cls: "bg-amber-50 text-amber-800 ring-amber-200", dot: "bg-amber-500" };
  return { label: "Enough stock", cls: "bg-emerald-50 text-emerald-700 ring-emerald-200", dot: "bg-emerald-500" };
}

function ProductTile({ item, onAdd }: { item: SummaryItem; onAdd: (p: SummaryItem) => void }) {
  const m = statusMeta(item.stock_status);
  const qty = Number(item.total_quantity || 0);
  return (
    <div className="card group flex flex-col overflow-hidden transition hover:shadow-soft">
      <div className="relative aspect-[4/3] w-full bg-stone-50">
        {item.image_url ? (
          <img src={item.image_url} alt={item.product_name} loading="lazy" className="h-full w-full object-contain p-3" onError={(e)=>{ (e.currentTarget as HTMLImageElement).style.display='none'; const fb=e.currentTarget.nextElementSibling as HTMLElement|null; if(fb) fb.classList.remove('hidden'); }} />
        ) : null}
        <div className={`${item.image_url ? 'hidden' : ''} absolute inset-0 flex flex-col items-center justify-center gap-2 text-slate-400`}>
          <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-white ring-1 ring-stone-200"><Boxes className="h-7 w-7 text-stone-400" /></div>
          <span className="text-[11px] font-medium text-slate-500">No photo yet</span>
        </div>
        <div className="absolute left-3 top-3">
          <span className={`inline-flex items-center gap-1.5 rounded-full bg-white/95 px-2.5 py-1 text-[11px] font-semibold ring-1 shadow-sm ${m.cls}`}>
            <span className={`h-1.5 w-1.5 rounded-full ${m.dot}`} />{m.label}
          </span>
        </div>
      </div>
      <div className="flex flex-1 flex-col p-4">
        <div className="min-w-0">
          <div className="truncate text-sm font-semibold text-slate-900">{item.product_name}</div>
          <div className="mt-0.5 truncate text-xs text-slate-500">{[item.brand, item.pack_size].filter(Boolean).join(' · ') || item.category || 'Uncategorised'}</div>
          {item.barcode ? <div className="mt-0.5 truncate text-[11px] text-slate-400">Barcode: {item.barcode}</div> : null}
          {(item.expired_batches || item.expiring_soon) && (
            <div className={`mt-2 inline-flex rounded-full px-2 py-0.5 text-[11px] font-semibold ${item.expired_batches ? 'bg-rose-50 text-rose-700' : 'bg-orange-50 text-orange-700'}`}>
              {item.expired_batches ? 'Has expired batch' : 'Expiring soon'}
            </div>
          )}
          {item.earliest_expiry && !item.expired_batches && !item.expiring_soon && (
            <div className="mt-2 text-[11px] text-slate-500">Expiry: {item.earliest_expiry}</div>
          )}
        </div>
        <div className="mt-4 flex items-end justify-between gap-3">
          <div>
            <div className="text-2xl font-extrabold tracking-tight text-slate-900">{qty.toLocaleString()}</div>
            <div className="text-xs font-medium uppercase tracking-wide text-slate-400">{item.unit_of_measure || "units"}</div>
          </div>
          <button onClick={() => onAdd(item)} className="rounded-xl bg-emerald-700 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-800">Add stock</button>
        </div>
      </div>
    </div>
  );
}

export function OverviewPage() {
  const { tenant, user } = useAuth();
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const [addItem, setAddItem] = useState<SummaryItem | null>(null);
  const [outletId, setOutletId] = useState("");
  const [qty, setQty] = useState("1");
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  const summary = useQuery({ queryKey: ["inventory-summary"], queryFn: api.getInventorySummary });
  const outlets = useQuery({ queryKey: ["outlets"], queryFn: api.listOutlets });
  const overview = useQuery({ queryKey: ["dashboard-overview"], queryFn: api.getDashboardOverview });

  const items: SummaryItem[] = summary.data?.items || [];
  const totals = summary.data?.totals || { total_products: 0, enough_stock: 0, running_low: 0, out_of_stock: 0 };
  const filtered = useMemo(() => {
    const t = q.trim().toLowerCase();
    const list = !t ? items : items.filter(i => [i.product_name,i.sku,i.barcode,i.category].some(v => String(v||"").toLowerCase().includes(t)));
    return list.sort((a,b) => (a.stock_status === b.stock_status ? a.product_name.localeCompare(b.product_name) : (a.stock_status === "out_of_stock" ? -1 : b.stock_status === "out_of_stock" ? 1 : a.stock_status === "running_low" ? -1 : 1))).slice(0, 12);
  }, [items, q]);

  const onAddStock = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!addItem) return;
    const chosenOutlet = outletId || addItem.outlets?.[0]?.outlet_id || outlets.data?.[0]?.id;
    if (!chosenOutlet) { setMsg("Create an outlet first in Settings."); return; }
    const n = Number(qty);
    if (!n || n <= 0) { setMsg("Enter a quantity greater than 0."); return; }
    setSaving(true); setMsg(null);
    try {
      await api.adjustInventory({ product_id: addItem.product_id, outlet_id: chosenOutlet, quantity_delta: n, movement_type: "stock_added", note: "Added from Overview" });
      setMsg("Stock added.");
      setAddItem(null); setQty("1");
      await Promise.all([summary.refetch(), overview.refetch()]);
    } catch (err) { setMsg(err instanceof Error ? err.message : "Could not add stock."); }
    finally { setSaving(false); }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <div className="text-sm font-medium text-emerald-700">Good to see you{user?.name ? `, ${user.name.split(" ")[0]}` : ""}</div>
          <h1 className="page-title mt-1">Your store inventory</h1>
          <p className="page-sub">{tenant?.business_name || "Your workspace"} · See what you have, what’s low, and what needs attention.</p>
        </div>
        <div className="flex flex-wrap gap-3">
          <Link to="/scan" className="btn-primary"><ScanBarcode className="h-4 w-4" />Scan product</Link>
          <Link to="/inventory" className="btn-secondary"><PackagePlus className="h-4 w-4" />Add stock</Link>
        </div>
      </div>

      <div className="card p-4 sm:p-5">
        <div className="flex flex-col gap-3 md:flex-row md:items-center">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-3 h-4 w-4 text-slate-400" />
            <input className="form-input pl-10" placeholder="Search by product name, barcode, or SKU..." value={q} onChange={e=>setQ(e.target.value)} />
          </div>
          <div className="text-xs text-slate-500">Showing {filtered.length} of {items.length} products</div>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <div className="stat-card"><div className="flex items-center justify-between"><span className="text-sm font-medium text-slate-500">Total products</span><Boxes className="h-5 w-5 text-slate-400" /></div><div className="mt-3 text-3xl font-extrabold text-slate-900">{totals.total_products}</div><div className="mt-1 text-xs text-slate-500">In your catalogue</div></div>
        <div className="stat-card"><div className="flex items-center justify-between"><span className="text-sm font-medium text-slate-500">Enough stock</span><CheckCircle2 className="h-5 w-5 text-emerald-600" /></div><div className="mt-3 text-3xl font-extrabold text-slate-900">{totals.enough_stock}</div><div className="mt-1 text-xs text-emerald-700">Ready to sell</div></div>
        <div className="stat-card"><div className="flex items-center justify-between"><span className="text-sm font-medium text-slate-500">Running low</span><AlertTriangle className="h-5 w-5 text-amber-500" /></div><div className="mt-3 text-3xl font-extrabold text-slate-900">{totals.running_low}</div><div className="mt-1 text-xs text-amber-700">Plan to restock</div></div>
        <div className="stat-card"><div className="flex items-center justify-between"><span className="text-sm font-medium text-slate-500">Out of stock</span><XCircle className="h-5 w-5 text-rose-500" /></div><div className="mt-3 text-3xl font-extrabold text-slate-900">{totals.out_of_stock}</div><div className="mt-1 text-xs text-rose-700">Needs attention{totals.expiring_soon ? ` · ${totals.expiring_soon} expiring soon` : ''}</div></div>
      </div>

      <div className="flex items-center justify-between gap-4">
        <div>
          <h2 className="text-lg font-bold text-slate-900">Inventory</h2>
          <p className="text-sm text-slate-500">Your products and current quantities at a glance.</p>
        </div>
        <Link to="/inventory" className="inline-flex items-center gap-1 text-sm font-semibold text-emerald-700 hover:text-emerald-800">See all <ArrowRight className="h-4 w-4" /></Link>
      </div>

      {summary.isLoading ? (
        <div className="card p-8 text-sm text-slate-500">Loading your inventory...</div>
      ) : filtered.length === 0 ? (
        <div className="card p-10 text-center">
          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-stone-100"><Boxes className="h-7 w-7 text-slate-400" /></div>
          <h3 className="mt-4 text-base font-semibold text-slate-900">No products to show yet</h3>
          <p className="mt-1 text-sm text-slate-500">Add your first product or import your product list to get started.</p>
          <div className="mt-5 flex justify-center gap-3"><Link to="/scan" className="btn-primary">Scan product</Link><Link to="/reports" className="btn-secondary">Import products</Link></div>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {filtered.map(item => <ProductTile key={item.product_id} item={item} onAdd={setAddItem} />)}
        </div>
      )}

      <div className="card p-5">
        <div className="flex items-center gap-2 text-sm font-semibold text-slate-900"><Clock3 className="h-4 w-4 text-slate-400" />Recent activity</div>
        <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {(overview.data?.recent_activity || []).slice(0,6).map((ev: any) => (
            <div key={ev.id} className="rounded-xl bg-stone-50 px-3 py-2.5 text-xs text-slate-600">
              <div className="font-medium text-slate-800">{String(ev.action || '').replace(/[._]/g,' ')}</div>
              <div className="mt-0.5 text-slate-500">{new Date(ev.created_at).toLocaleString()}</div>
            </div>
          ))}
          {!(overview.data?.recent_activity || []).length && <div className="text-sm text-slate-500">Activity will appear here as you use SIGMA.</div>}
        </div>
      </div>

      {addItem && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <form onSubmit={onAddStock} className="card w-full max-w-md p-6">
            <div className="flex items-start justify-between gap-4">
              <div>
                <h3 className="text-lg font-bold text-slate-900">Add stock</h3>
                <p className="mt-1 text-sm text-slate-500">{addItem.product_name}</p>
              </div>
              <button type="button" onClick={()=>setAddItem(null)} className="rounded-lg p-1 text-slate-400 hover:bg-stone-100">✕</button>
            </div>
            {msg && <div className="mt-3 rounded-xl bg-amber-50 px-3 py-2 text-sm text-amber-800">{msg}</div>}
            <div className="mt-4 space-y-4">
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">Store / outlet</label>
                <select className="form-input" value={outletId || addItem.outlets?.[0]?.outlet_id || outlets.data?.[0]?.id || ""} onChange={e=>setOutletId(e.target.value)}>
                  {(outlets.data || []).map((o:any)=><option key={o.id} value={o.id}>{o.outlet_name} ({o.outlet_code})</option>)}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">Quantity to add</label>
                <input className="form-input" type="number" min="1" step="1" value={qty} onChange={e=>setQty(e.target.value)} />
              </div>
            </div>
            <div className="mt-6 flex justify-end gap-3">
              <button type="button" onClick={()=>setAddItem(null)} className="btn-secondary">Cancel</button>
              <button type="submit" disabled={saving} className="btn-primary">{saving ? "Saving..." : "Add stock"}</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
