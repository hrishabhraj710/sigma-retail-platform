import React, { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Boxes, Plus, ScanBarcode, Search, SlidersHorizontal, X } from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "@/services/api";

type Item = { product_id:string; sku:string; barcode?:string|null; product_name:string; category?:string|null; brand?:string|null; pack_size?:string|null; unit_of_measure:string; total_quantity:number; stock_status:string; outlets:any[]; selling_price?:string; earliest_expiry?:string|null; expiring_soon?:boolean; expired_batches?:boolean; image_url?:string|null; image_source?:string|null; };

async function compressPhoto(file: File): Promise<string> {
  const bitmap = await createImageBitmap(file);
  const max = 1000;
  const scale = Math.min(1, max / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement('canvas');
  canvas.width = Math.max(1, Math.round(bitmap.width * scale));
  canvas.height = Math.max(1, Math.round(bitmap.height * scale));
  const ctx = canvas.getContext('2d');
  if (!ctx) throw new Error('Image processing is not supported in this browser.');
  ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  return canvas.toDataURL('image/jpeg', 0.78);
}

const status = (s:string) => s==='out_of_stock'?{label:'Out of stock',cls:'bg-rose-50 text-rose-700 ring-rose-200'}:s==='running_low'?{label:'Running low',cls:'bg-amber-50 text-amber-800 ring-amber-200'}:{label:'Enough stock',cls:'bg-emerald-50 text-emerald-700 ring-emerald-200'};

function Batches({productId}:{productId:string}) {
  const b = useQuery({queryKey:['batches',productId], queryFn: ()=>api.listInventoryBatches({product_id:productId})});
  const items = (b.data?.items||[]) as any[];
  if (b.isLoading) return <div className="text-sm text-slate-500">Loading batches...</div>;
  if (!items.length) return <div className="text-sm text-slate-500">No batch/expiry records yet.</div>;
  return <div className="space-y-2">{items.map((x:any)=>(<div key={x.id} className="flex items-center justify-between rounded-xl border border-stone-200 px-3 py-2 text-sm"><div><div className="font-medium text-slate-800">{x.batch_code || 'No batch code'} <span className="text-slate-400">· {x.outlet_name}</span></div><div className={`text-xs ${x.expiry_status==='expired'?'text-rose-700':x.expiry_status==='expiring_soon'?'text-orange-700':'text-slate-500'}`}>{x.expiry_date ? `Expiry ${x.expiry_date}` : 'No expiry date'} {x.expiry_status==='expired'?'(expired)':x.expiry_status==='expiring_soon'?'(expiring soon)':''}</div></div><div className="font-semibold text-slate-900">{Number(x.quantity_on_hand).toLocaleString()} {x.unit_of_measure}</div></div>))}</div>;
}

export function ProductsPage() {
  const [q,setQ]=useState(''); const [cat,setCat]=useState(''); const [filter,setFilter]=useState('all'); const [view,setView]=useState<'grid'|'list'>('grid');
  const [selected,setSelected]=useState<Item|null>(null); const [addOpen,setAddOpen]=useState(false);
  const [form,setForm]=useState({sku:'',barcode:'',product_name:'',category:'',brand:'',unit_of_measure:'pcs',selling_price:'0',cost_price:'0'});
  const [saving,setSaving]=useState(false); const [msg,setMsg]=useState<string|null>(null);
  const [adjust,setAdjust] = useState<{item:Item; qty:string; outlet:string; mode:'add'|'remove'; batch_code:string; expiry_date:string}|null>(null);
  const [photoBusy,setPhotoBusy] = useState(false);
  const [photoMsg,setPhotoMsg] = useState<string|null>(null);
  const [shareConsent,setShareConsent] = useState(false);

  const summary = useQuery({queryKey:['inventory-summary'], queryFn: api.getInventorySummary});
  const outlets = useQuery({queryKey:['outlets'], queryFn: api.listOutlets});
  const categories = useQuery({queryKey:['product-categories'], queryFn: api.listCategories});
  const photos = useQuery({queryKey:['product-photos',selected?.product_id], queryFn: ()=>api.listProductImages(selected!.product_id), enabled: !!selected});

  const items:Item[] = summary.data?.items || [];
  const filtered = useMemo(()=>items.filter(i=>{
    const t=q.trim().toLowerCase();
    if(t && ![i.product_name,i.sku,i.barcode,i.category].some(v=>String(v||'').toLowerCase().includes(t))) return false;
    if(cat && (i.category||'')!==cat) return false;
    if(filter!=='all' && i.stock_status!==filter) return false;
    return true;
  }).sort((a,b)=>a.product_name.localeCompare(b.product_name)),[items,q,cat,filter]);

  const submitProduct = async (e:React.FormEvent) => {
    e.preventDefault(); setSaving(true); setMsg(null);
    try {
      await api.createProduct({...form, selling_price:Number(form.selling_price||0), cost_price:Number(form.cost_price||0), pack_size: (form as any).pack_size || null});
      setAddOpen(false); setForm({sku:'',barcode:'',product_name:'',category:'',brand:'',unit_of_measure:'pcs',selling_price:'0',cost_price:'0'});
      await summary.refetch(); await categories.refetch();
    } catch(err){ setMsg(err instanceof Error?err.message:'Could not save product'); } finally { setSaving(false); }
  };

  const doAdjust = async (e:React.FormEvent) => {
    e.preventDefault(); if(!adjust) return; setSaving(true); setMsg(null);
    const n = Number(adjust.qty); if(!n||n<=0){setMsg('Enter a quantity greater than 0'); setSaving(false); return;}
    const outlet = adjust.outlet || outlets.data?.[0]?.id || adjust.item.outlets?.[0]?.outlet_id;
    if(!outlet){setMsg('Add an outlet in Settings first.'); setSaving(false); return;}
    try {
      await api.adjustInventory({product_id:adjust.item.product_id, outlet_id:outlet, quantity_delta: adjust.mode==='add'?n:-n, movement_type: adjust.mode==='add'?'stock_added':'stock_removed', note: adjust.mode==='add'?'Added from Inventory':'Removed from Inventory', batch_code: adjust.mode==='add' ? (adjust.batch_code||undefined) : undefined, expiry_date: adjust.mode==='add' ? (adjust.expiry_date||undefined) : undefined});
      setAdjust(null); await summary.refetch();
    } catch(err){ setMsg(err instanceof Error?err.message:'Could not update stock'); } finally { setSaving(false); }
  };

  const uploadPhoto = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !selected) return;
    setPhotoBusy(true); setPhotoMsg(null);
    try {
      const dataUrl = await compressPhoto(file);
      await api.uploadProductImage(selected.product_id, dataUrl, shareConsent);
      await photos.refetch(); await summary.refetch();
      e.target.value = '';
    } catch(err) { setPhotoMsg(err instanceof Error ? err.message : 'Could not save photo'); }
    finally { setPhotoBusy(false); }
  };

  const toggleShare = async (image: any) => {
    setPhotoBusy(true); setPhotoMsg(null);
    try { await api.updatePhotoShare(image.id, !image.share_consent); await photos.refetch(); }
    catch(err) { setPhotoMsg(err instanceof Error ? err.message : 'Could not update sharing'); }
    finally { setPhotoBusy(false); }
  };

  return <div className="space-y-6">
    <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div><h1 className="page-title">Inventory</h1><p className="page-sub">All your products, quantities, and stock status in one place.</p></div>
      <div className="flex gap-3"><Link to="/scan" className="btn-secondary"><ScanBarcode className="h-4 w-4"/>Scan barcode</Link><button className="btn-primary" onClick={()=>setAddOpen(true)}><Plus className="h-4 w-4"/>Add product</button></div>
    </div>

    <div className="card p-4">
      <div className="grid gap-3 md:grid-cols-[1fr_180px_180px_auto]">
        <div className="relative"><Search className="absolute left-3 top-3 h-4 w-4 text-slate-400"/><input className="form-input pl-10" placeholder="Search name, barcode, SKU..." value={q} onChange={e=>setQ(e.target.value)}/></div>
        <select className="form-input" value={cat} onChange={e=>setCat(e.target.value)}><option value="">All categories</option>{(categories.data||[]).map((c:string)=><option key={c} value={c}>{c}</option>)}</select>
        <select className="form-input" value={filter} onChange={e=>setFilter(e.target.value)}><option value="all">All stock levels</option><option value="enough">Enough stock</option><option value="running_low">Running low</option><option value="out_of_stock">Out of stock</option></select>
        <div className="flex rounded-xl border border-stone-300 bg-white p-1"><button onClick={()=>setView('grid')} className={`rounded-lg px-3 py-2 text-sm font-medium ${view==='grid'?'bg-stone-100 text-slate-900':'text-slate-500'}`}>Grid</button><button onClick={()=>setView('list')} className={`rounded-lg px-3 py-2 text-sm font-medium ${view==='list'?'bg-stone-100 text-slate-900':'text-slate-500'}`}>List</button></div>
      </div>
    </div>

    {summary.isLoading ? <div className="card p-8 text-sm text-slate-500">Loading products...</div> : filtered.length===0 ? (
      <div className="card p-10 text-center"><h3 className="text-base font-semibold text-slate-900">No matching products</h3><p className="mt-1 text-sm text-slate-500">Try a different search, or add a new product.</p></div>
    ) : view==='grid' ? (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {filtered.map(item=>{ const m=status(item.stock_status); return (
          <button key={item.product_id} onClick={()=>setSelected(item)} className="card p-4 text-left transition hover:shadow-soft">
            <div className="flex items-start justify-between gap-3">
              <span className={`rounded-full px-2.5 py-1 text-[11px] font-semibold ring-1 ${m.cls}`}>{m.label}</span>
            </div>
            <div className="mt-3 aspect-[4/3] w-full overflow-hidden rounded-2xl bg-stone-50 ring-1 ring-stone-100">
              {item.image_url ? <img src={item.image_url} alt={item.product_name} loading="lazy" className="h-full w-full object-contain p-3" onError={(e)=>{(e.currentTarget as HTMLImageElement).style.display='none';}} /> : <div className="flex h-full w-full items-center justify-center text-slate-400"><Boxes className="h-10 w-10" /></div>}
            </div>
            <div className="mt-4 truncate text-sm font-semibold text-slate-900">{item.product_name}</div>
            <div className="mt-0.5 truncate text-xs text-slate-500">{[item.brand, item.pack_size].filter(Boolean).join(' · ') || item.category || 'Uncategorised'}</div>
            {item.barcode ? <div className="mt-0.5 truncate text-[11px] text-slate-400">Barcode: {item.barcode}</div> : null}
            <div className="mt-4 flex items-end justify-between"><div><div className="text-2xl font-extrabold text-slate-900">{Number(item.total_quantity).toLocaleString()}</div><div className="text-xs uppercase tracking-wide text-slate-400">{item.unit_of_measure}</div></div><span className="text-xs font-semibold text-emerald-700">View</span></div>
          </button>
        );})}
      </div>
    ) : (
      <div className="card overflow-hidden"><table className="w-full text-left text-sm"><thead className="border-b border-stone-200 bg-stone-50 text-xs uppercase text-slate-500"><tr><th className="px-4 py-3">Product</th><th className="px-4 py-3">Category</th><th className="px-4 py-3">Barcode</th><th className="px-4 py-3">Quantity</th><th className="px-4 py-3">Status</th><th className="px-4 py-3"></th></tr></thead><tbody className="divide-y divide-stone-100">{filtered.map(item=>{ const m=status(item.stock_status); return <tr key={item.product_id} className="hover:bg-stone-50"><td className="px-4 py-3 font-medium text-slate-900">{item.product_name}<div className="text-xs text-slate-500">{item.sku}</div></td><td className="px-4 py-3 text-slate-600">{item.category||'—'}</td><td className="px-4 py-3 font-mono text-xs text-slate-500">{item.barcode||'—'}</td><td className="px-4 py-3 font-semibold text-slate-900">{Number(item.total_quantity).toLocaleString()} <span className="font-normal text-slate-400">{item.unit_of_measure}</span></td><td className="px-4 py-3"><span className={`rounded-full px-2.5 py-1 text-[11px] font-semibold ring-1 ${m.cls}`}>{m.label}</span></td><td className="px-4 py-3 text-right"><button onClick={()=>setSelected(item)} className="text-sm font-semibold text-emerald-700">View</button></td></tr>;})}</tbody></table></div>
    )}

    {selected && (
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
        <div className="card w-full max-w-2xl p-6">
          <div className="flex items-start justify-between gap-4"><div><div className="text-xs font-semibold uppercase tracking-wide text-slate-400">{selected.sku}</div><h3 className="mt-1 text-xl font-bold text-slate-900">{selected.product_name}</h3><p className="text-sm text-slate-500">{selected.category || 'Uncategorised'} {selected.barcode ? `· Barcode ${selected.barcode}` : ''}</p></div><button onClick={()=>setSelected(null)} className="rounded-lg p-2 text-slate-400 hover:bg-stone-100"><X className="h-5 w-5"/></button></div>
          <div className="mt-5 grid grid-cols-2 gap-4 sm:grid-cols-4">
            <div className="rounded-2xl bg-stone-50 p-4"><div className="text-xs text-slate-500">Available</div><div className="mt-1 text-2xl font-extrabold text-slate-900">{Number(selected.total_quantity).toLocaleString()}</div><div className="text-xs text-slate-500">{selected.unit_of_measure}</div></div>
            <div className="rounded-2xl bg-stone-50 p-4"><div className="text-xs text-slate-500">Status</div><div className="mt-2"><span className={`rounded-full px-2.5 py-1 text-[11px] font-semibold ring-1 ${status(selected.stock_status).cls}`}>{status(selected.stock_status).label}</span></div></div>
            <div className="rounded-2xl bg-stone-50 p-4"><div className="text-xs text-slate-500">Selling price</div><div className="mt-1 text-lg font-bold text-slate-900">₹{selected.selling_price || '—'}</div></div>
            <div className="rounded-2xl bg-stone-50 p-4"><div className="text-xs text-slate-500">Barcode / expiry</div><div className="mt-1 font-mono text-sm text-slate-900 break-all">{selected.barcode || '—'}</div><div className={`mt-1 text-xs ${selected.expired_batches?'text-rose-700':selected.expiring_soon?'text-orange-700':'text-slate-500'}`}>{selected.earliest_expiry ? `Earliest expiry: ${selected.earliest_expiry}` : 'No expiry tracked'}</div></div>
          </div>
          <div className="mt-5 rounded-2xl border border-stone-200 p-4">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="flex gap-4">
                <div className="h-24 w-24 shrink-0 overflow-hidden rounded-xl bg-stone-50 ring-1 ring-stone-200">
                  {selected.image_url ? <img src={selected.image_url} alt={selected.product_name} className="h-full w-full object-contain p-2" /> : <div className="flex h-full w-full items-center justify-center text-slate-400"><Boxes className="h-8 w-8" /></div>}
                </div>
                <div>
                  <h4 className="text-sm font-semibold text-slate-900">Product photo</h4>
                  <p className="mt-1 text-xs text-slate-500">Compressed on your device, stored privately in your workspace.</p>
                  {selected.image_source ? <p className="mt-1 text-[11px] text-slate-400">Source: {selected.image_source}</p> : null}
                </div>
              </div>
              <label className="cursor-pointer rounded-xl bg-emerald-700 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-800">
                {photoBusy ? 'Saving...' : 'Add / change photo'}
                <input type="file" accept="image/*" capture="environment" className="hidden" onChange={uploadPhoto} disabled={photoBusy} />
              </label>
            </div>
            <label className="mt-3 flex items-center gap-2 text-xs text-slate-600">
              <input type="checkbox" checked={shareConsent} onChange={(e)=>setShareConsent(e.target.checked)} />
              I consent to submitting this photo for review in the shared product catalogue.
            </label>
            {photoMsg ? <div className="mt-2 text-xs text-amber-700">{photoMsg}</div> : null}
            {(photos.data||[]).length > 0 ? (
              <div className="mt-3 space-y-2">
                {(photos.data||[]).map((p:any)=>(
                  <div key={p.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-stone-50 px-3 py-2 text-xs">
                    <span className="font-medium text-slate-700">{p.review_status}{p.share_consent ? ' • sharing requested' : ''}</span>
                    <button className="font-semibold text-emerald-700" onClick={()=>toggleShare(p)} disabled={photoBusy}>{p.share_consent ? 'Stop sharing' : 'Share for review'}</button>
                  </div>
                ))}
              </div>
            ) : null}
          </div>
          <div className="mt-5"><h4 className="text-sm font-semibold text-slate-900">Stock by outlet</h4><div className="mt-2 space-y-2">{(selected.outlets||[]).length?selected.outlets.map((o:any)=><div key={o.outlet_id} className="flex items-center justify-between rounded-xl border border-stone-200 px-3 py-2 text-sm"><span className="text-slate-700">{o.outlet_name}</span><span className="font-semibold text-slate-900">{Number(o.quantity).toLocaleString()} {selected.unit_of_measure}</span></div>):<div className="text-sm text-slate-500">No stock recorded yet.</div>}</div></div>
          <div className="mt-5"><h4 className="text-sm font-semibold text-slate-900">Batches & expiry</h4><div className="mt-2"><Batches productId={selected.product_id} /></div></div>
          <div className="mt-6 flex flex-wrap gap-3"><button onClick={()=>{setAdjust({item:selected, qty:'1', outlet:selected.outlets?.[0]?.outlet_id||outlets.data?.[0]?.id||'', mode:'add', batch_code:'', expiry_date:''});}} className="btn-primary">Add stock</button><button onClick={()=>{setAdjust({item:selected, qty:'1', outlet:selected.outlets?.[0]?.outlet_id||outlets.data?.[0]?.id||'', mode:'remove', batch_code:'', expiry_date:''});}} className="btn-secondary">Remove stock</button></div>
          {msg && <div className="mt-3 text-sm text-amber-700">{msg}</div>}
        </div>
      </div>
    )}

    {adjust && (
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
        <form onSubmit={doAdjust} className="card w-full max-w-md p-6">
          <h3 className="text-lg font-bold text-slate-900">{adjust.mode==='add'?'Add stock':'Remove stock'}</h3>
          <p className="mt-1 text-sm text-slate-500">{adjust.item.product_name}</p>
          <div className="mt-4 space-y-4">
            <div><label className="mb-1 block text-xs font-semibold text-slate-700">Outlet</label><select className="form-input" value={adjust.outlet} onChange={e=>setAdjust({...adjust,outlet:e.target.value})}>{(outlets.data||[]).map((o:any)=><option key={o.id} value={o.id}>{o.outlet_name}</option>)}</select></div>
            <div><label className="mb-1 block text-xs font-semibold text-slate-700">Quantity</label><input className="form-input" type="number" min="1" step="1" value={adjust.qty} onChange={e=>setAdjust({...adjust,qty:e.target.value})}/></div>
            {adjust.mode==='add' && <><div><label className="mb-1 block text-xs font-semibold text-slate-700">Batch (optional)</label><input className="form-input" value={adjust.batch_code} onChange={e=>setAdjust({...adjust,batch_code:e.target.value})} placeholder="e.g. BATCH-001"/></div>
            <div><label className="mb-1 block text-xs font-semibold text-slate-700">Expiry date (optional)</label><input className="form-input" type="date" value={adjust.expiry_date} onChange={e=>setAdjust({...adjust,expiry_date:e.target.value})}/></div></>}
          </div>
          <div className="mt-6 flex justify-end gap-3"><button type="button" className="btn-secondary" onClick={()=>setAdjust(null)}>Cancel</button><button disabled={saving} className="btn-primary">{saving?'Saving...':'Save'}</button></div>
        </form>
      </div>
    )}

    {addOpen && (
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4 overflow-y-auto">
        <form onSubmit={submitProduct} className="card my-8 w-full max-w-lg p-6">
          <div className="flex items-start justify-between"><div><h3 className="text-lg font-bold text-slate-900">Add a product</h3><p className="text-sm text-slate-500">Add a product to your catalogue.</p></div><button type="button" onClick={()=>setAddOpen(false)} className="rounded-lg p-2 text-slate-400 hover:bg-stone-100"><X className="h-5 w-5"/></button></div>
          {msg && <div className="mt-3 rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-700">{msg}</div>}
          <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
            <label className="sm:col-span-2 text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Product name *</span><input className="form-input" required value={form.product_name} onChange={e=>setForm({...form,product_name:e.target.value})} placeholder="e.g. Lux Soap 100g"/></label>
            <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">SKU / code *</span><input className="form-input" required value={form.sku} onChange={e=>setForm({...form,sku:e.target.value})} placeholder="e.g. SOAP-LUX-100"/></label>
            <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Barcode</span><input className="form-input" value={form.barcode} onChange={e=>setForm({...form,barcode:e.target.value})} placeholder="Scan or type barcode"/></label>
            <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Category</span><input className="form-input" value={form.category} onChange={e=>setForm({...form,category:e.target.value})} placeholder="e.g. Personal Care"/></label>
            <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Unit</span><input className="form-input" value={form.unit_of_measure} onChange={e=>setForm({...form,unit_of_measure:e.target.value})} placeholder="pcs / kg / l"/></label>
            <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Selling price</span><input className="form-input" type="number" min="0" step="0.01" value={form.selling_price} onChange={e=>setForm({...form,selling_price:e.target.value})}/></label>
            <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Cost price</span><input className="form-input" type="number" min="0" step="0.01" value={form.cost_price} onChange={e=>setForm({...form,cost_price:e.target.value})}/></label>
          </div>
          <div className="mt-6 flex justify-end gap-3"><button type="button" className="btn-secondary" onClick={()=>setAddOpen(false)}>Cancel</button><button disabled={saving} className="btn-primary">{saving?'Saving...':'Save product'}</button></div>
        </form>
      </div>
    )}
  </div>;
}
