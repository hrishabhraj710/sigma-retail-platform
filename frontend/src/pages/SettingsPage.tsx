import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Store } from "lucide-react";
import { useAuth } from "@/hooks/useAuth";
import { api } from "@/services/api";

export function SettingsPage() {
  const { user, tenant, refreshMe } = useAuth();
  const qc = useQueryClient();
  const [businessName, setBusinessName] = useState(tenant?.business_name || "");
  const [businessType, setBusinessType] = useState(tenant?.business_type || "supermarket");
  const [saved, setSaved] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [outlet, setOutlet] = useState({ outlet_name: "", outlet_code: "", city: "", address: "" });
  const [busy, setBusy] = useState(false);

  const outlets = useQuery({ queryKey: ["outlets"], queryFn: api.listOutlets });
  const isAdmin = user?.role === "admin";
  const pendingPhotos = useQuery({
    queryKey: ["pending-shared-photos"],
    queryFn: api.listPendingSharedPhotos,
    enabled: isAdmin,
  });

  const reviewPhoto = async (id: string, approve: boolean) => {
    setErr(null); setSaved(null); setBusy(true);
    try { await api.reviewSharedPhoto(id, approve); await pendingPhotos.refetch(); setSaved(approve ? "Photo approved for the shared catalogue." : "Photo rejected."); }
    catch (error) { setErr(error instanceof Error ? error.message : "Could not review photo"); }
    finally { setBusy(false); }
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault(); setSaved(null); setErr(null);
    try { await api.updateTenant({ business_name: businessName, business_type: businessType }); await refreshMe(); setSaved("Workspace settings saved."); }
    catch (error) { setErr(error instanceof Error ? error.message : "Failed to update settings"); }
  };

  const addOutlet = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true); setErr(null); setSaved(null);
    try {
      await api.createOutlet({ ...outlet });
      setOutlet({ outlet_name: "", outlet_code: "", city: "", address: "" });
      setSaved("Outlet added.");
      await qc.invalidateQueries({ queryKey: ["outlets"] });
    } catch (error) { setErr(error instanceof Error ? error.message : "Could not add outlet"); }
    finally { setBusy(false); }
  };

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="page-title">Settings</h1>
        <p className="page-sub">Manage your store details, outlets, and account.</p>
      </div>

      {saved && <div className="rounded-xl bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{saved}</div>}
      {err && <div className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">{err}</div>}

      <form onSubmit={handleSave} className="card space-y-4 p-6">
        <h2 className="text-base font-semibold text-slate-900">Business profile</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Business name</span><input className="form-input" value={businessName} onChange={(e) => setBusinessName(e.target.value)} required /></label>
          <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Business type</span>
            <select className="form-input" value={businessType} onChange={(e) => setBusinessType(e.target.value)}>
              <option value="supermarket">Supermarket</option><option value="minimart">Mini-mart</option><option value="grocery">Grocery store</option>
            </select>
          </label>
        </div>
        <button type="submit" className="btn-primary">Save changes</button>
      </form>

      <div className="card p-6">
        <div className="flex items-center gap-2"><Store className="h-5 w-5 text-slate-400" /><h2 className="text-base font-semibold text-slate-900">Stores / outlets</h2></div>
        <p className="mt-1 text-sm text-slate-500">Stock is tracked per outlet. Add at least one outlet before adding stock.</p>
        <div className="mt-4 space-y-2">
          {(outlets.data || []).map((o:any) => (
            <div key={o.id} className="flex items-center justify-between rounded-xl border border-stone-200 px-4 py-3">
              <div><div className="text-sm font-medium text-slate-900">{o.outlet_name}</div><div className="text-xs text-slate-500">{o.outlet_code}{o.city ? ` · ${o.city}` : ""}</div></div>
              <span className={`badge ${o.status === 'active' ? 'bg-emerald-100 text-emerald-800' : 'bg-stone-100 text-slate-600'}`}>{o.status === 'active' ? 'Active' : o.status}</span>
            </div>
          ))}
          {!(outlets.data||[]).length && <div className="rounded-xl bg-amber-50 px-4 py-3 text-sm text-amber-800">No outlets yet. Add your first store below.</div>}
        </div>
        <form onSubmit={addOutlet} className="mt-5 grid gap-3 border-t border-stone-200 pt-5 sm:grid-cols-2">
          <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Outlet name *</span><input className="form-input" required value={outlet.outlet_name} onChange={e=>setOutlet({...outlet,outlet_name:e.target.value})} placeholder="Main Store" /></label>
          <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Outlet code *</span><input className="form-input" required value={outlet.outlet_code} onChange={e=>setOutlet({...outlet,outlet_code:e.target.value})} placeholder="STORE-01" /></label>
          <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">City</span><input className="form-input" value={outlet.city} onChange={e=>setOutlet({...outlet,city:e.target.value})} placeholder="Mumbai" /></label>
          <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Address</span><input className="form-input" value={outlet.address} onChange={e=>setOutlet({...outlet,address:e.target.value})} placeholder="Optional" /></label>
          <div className="sm:col-span-2"><button disabled={busy} className="btn-secondary"><Plus className="h-4 w-4" />{busy?'Adding...':'Add outlet'}</button></div>
        </form>
      </div>

      {isAdmin && (
        <div className="card p-6">
          <h2 className="text-base font-semibold text-slate-900">Shared photo review</h2>
          <p className="mt-1 text-sm text-slate-500">Approve retailer-submitted photos only when the retailer has consented and the image is suitable.</p>
          <div className="mt-4 space-y-2">
            {(pendingPhotos.data||[]).map((p:any)=>(
              <div key={p.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-stone-200 px-4 py-3">
                <div className="flex items-center gap-3">
                  <img src={p.file_url} alt="Submitted product" className="h-12 w-12 rounded-lg object-contain ring-1 ring-stone-200" />
                  <div className="text-xs text-slate-500">Submitted {new Date(p.created_at).toLocaleString()}</div>
                </div>
                <div className="flex gap-2">
                  <button disabled={busy} onClick={()=>reviewPhoto(p.id,true)} className="rounded-lg bg-emerald-700 px-3 py-2 text-xs font-semibold text-white">Approve</button>
                  <button disabled={busy} onClick={()=>reviewPhoto(p.id,false)} className="rounded-lg bg-stone-100 px-3 py-2 text-xs font-semibold text-slate-700">Reject</button>
                </div>
              </div>
            ))}
            {!(pendingPhotos.data||[]).length && <div className="rounded-xl bg-stone-50 px-4 py-3 text-sm text-slate-500">No photos pending review.</div>}
          </div>
        </div>
      )}

      <div className="card space-y-2 p-6">
        <h2 className="text-base font-semibold text-slate-900">Your account</h2>
        <div className="text-sm text-slate-600">Name: <span className="font-medium text-slate-900">{user?.name}</span></div>
        <div className="text-sm text-slate-600">Email: <span className="font-medium text-slate-900">{user?.email}</span></div>
        <div className="text-sm text-slate-600">Role: <span className="font-medium text-slate-900">{user?.role?.replace('_',' ')}</span></div>
        <p className="pt-2 text-xs text-slate-400">SIGMA keeps your store data private to your workspace.</p>
      </div>
    </div>
  );
}
