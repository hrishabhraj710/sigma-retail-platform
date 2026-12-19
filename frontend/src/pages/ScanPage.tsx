import React, { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Camera, Keyboard, Plus, Search } from "lucide-react";
import { api } from "@/services/api";

export function ScanPage() {
  const qc = useQueryClient();
  const [code, setCode] = useState("");
  const [manual, setManual] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [found, setFound] = useState<any | null>(null);
  const [qty, setQty] = useState("1");
  const [outletId, setOutletId] = useState("");
  const [batchCode, setBatchCode] = useState("");
  const [expiryDate, setExpiryDate] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({ sku: "", barcode: "", product_name: "", category: "", brand: "", pack_size: "", unit_of_measure: "pcs", selling_price: "0", cost_price: "0" });
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const [cameraOn, setCameraOn] = useState(false);

  const outlets = useQuery({ queryKey: ["outlets"], queryFn: api.listOutlets });
  const summary = useQuery({ queryKey: ["inventory-summary"], queryFn: api.getInventorySummary });

  useEffect(() => { if (!outletId && outlets.data?.[0]?.id) setOutletId(outlets.data[0].id); }, [outlets.data, outletId]);

  const lookup = async (value: string) => {
    const v = value.trim();
    if (!v) return;
    setMessage(null); setFound(null); setShowCreate(false);
    try {
      const r = await api.lookupCatalogByBarcode(v);
      if (r.product) {
        const sum = (summary.data?.items || []).find((i:any)=>i.product_id===r.product.id);
        setFound({ ...r.product, total_quantity: sum?.total_quantity ?? 0, stock_status: sum?.stock_status ?? 'out_of_stock', unit_of_measure: r.product.unit_of_measure, image_url: r.product.image_url || r.catalog?.image_url || null, image_source: r.product.image_source || r.catalog?.image_source || null });
        setMessage("Product found in your store.");
        return;
      }
      if (r.catalog) {
        setMessage("Product found in global catalogue. Confirm details and add stock.");
        setShowCreate(true);
        setForm(f => ({ ...f, barcode: r.barcode || v, sku: f.sku || `SKU-${String(r.barcode||v).slice(-6)}`, product_name: r.catalog.product_name || '', category: r.catalog.category || '', brand: r.catalog.brand || '', pack_size: r.catalog.pack_size || '', unit_of_measure: r.catalog.unit || 'pcs' }));
        (setFound as any)({ image_url: r.catalog.image_url || null, image_source: r.catalog.image_source || null, catalog_only: true, product_name: r.catalog.product_name });
        return;
      }
    } catch {}
    // fallback local search
    const res = await api.listProducts({ search: v, page: 1, page_size: 10 });
    const exact = (res.items || []).find((p: any) => String(p.barcode || '').trim() === v || String(p.sku || '').trim().toLowerCase() === v.toLowerCase()) || (res.items || [])[0];
    if (exact) {
      const sum = (summary.data?.items || []).find((i:any)=>i.product_id===exact.id);
      setFound({ ...exact, total_quantity: sum?.total_quantity ?? 0, stock_status: sum?.stock_status ?? 'out_of_stock', unit_of_measure: exact.unit_of_measure });
      setMessage("Product found.");
    } else {
      setMessage("No product found for this barcode. You can add it now.");
      setShowCreate(true);
      setForm(f => ({ ...f, barcode: /^\d{6,}$/.test(v) ? v : f.barcode, sku: f.sku || `SKU-${v.slice(-6)}`, product_name: "" }));
    }
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement)?.tagName === 'INPUT' || (e.target as HTMLElement)?.tagName === 'TEXTAREA' || (e.target as HTMLElement)?.tagName === 'SELECT') return;
      if (e.key === 'Enter' && code) { void lookup(code); setCode(''); return; }
      if (e.key.length === 1) setCode(c => (c + e.key).slice(-64));
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [code, summary.data]);

  const startCamera = async () => {
    setMessage(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: 'environment' } }, audio: false });
      streamRef.current = stream;
      if (videoRef.current) { videoRef.current.srcObject = stream; await videoRef.current.play(); }
      setCameraOn(true);
      // @ts-ignore
      const BD = window.BarcodeDetector;
      if (BD) {
        const detector = new BD({ formats: ['ean_13','ean_8','code_128','code_39','upc_a','upc_e','qr_code'] });
        const tick = async () => {
          if (!streamRef.current || !videoRef.current) return;
          try {
            const codes = await detector.detect(videoRef.current);
            if (codes?.[0]?.rawValue) { setManual(codes[0].rawValue); await lookup(codes[0].rawValue); stopCamera(); return; }
          } catch {}
          if (streamRef.current) requestAnimationFrame(() => void tick());
        };
        requestAnimationFrame(() => void tick());
      } else {
        setMessage("Camera is on. Your browser can't read barcodes automatically here, so use a USB scanner or type the barcode.");
      }
    } catch (err) {
      setMessage("Camera access was not available. You can still use a USB barcode scanner or type the barcode.");
    }
  };
  const stopCamera = () => {
    streamRef.current?.getTracks().forEach(t=>t.stop()); streamRef.current = null; setCameraOn(false);
  };
  useEffect(()=>() => stopCamera(), []);

  const addStock = useMutation({
    mutationFn: async () => {
      if (!found) throw new Error('No product selected');
      const n = Number(qty); if (!n || n <= 0) throw new Error('Enter a quantity greater than 0');
      const oid = outletId || outlets.data?.[0]?.id; if (!oid) throw new Error('Add an outlet in Settings first.');
      return api.adjustInventory({ product_id: found.id, outlet_id: oid, quantity_delta: n, movement_type: 'stock_added', note: 'Added from Scan screen', batch_code: batchCode || undefined, expiry_date: expiryDate || undefined });
    },
    onSuccess: async () => { setMessage('Stock added successfully.'); setQty('1'); await qc.invalidateQueries({queryKey:['inventory-summary']}); await qc.invalidateQueries({queryKey:['dashboard-overview']}); },
    onError: (e:any) => setMessage(e?.message || 'Could not add stock.')
  });

  const createProduct = useMutation({
    mutationFn: async () => {
      if (!form.product_name.trim() || !form.sku.trim()) throw new Error('Product name and SKU are required.');
      const payload = { ...form, selling_price: Number(form.selling_price||0), cost_price: Number(form.cost_price||0), barcode: form.barcode || null, category: form.category || null, brand: (form as any).brand || null, pack_size: (form as any).pack_size || null };
      const p = await api.createProduct(payload);
      const n = Number(qty);
      const oid = outletId || outlets.data?.[0]?.id;
      if (n > 0 && oid) {
        await api.adjustInventory({ product_id: p.id, outlet_id: oid, quantity_delta: n, movement_type: 'stock_added', note: 'Initial stock from Scan screen', batch_code: batchCode || undefined, expiry_date: expiryDate || undefined });
      }
      return p;
    },
    onSuccess: async (p:any) => {
      setMessage('Product saved.'); setShowCreate(false); setFound({ ...p, total_quantity: Number(qty||0), stock_status: Number(qty||0)>0 ? (Number(qty||0)<=10?'running_low':'enough') : 'out_of_stock' });
      await qc.invalidateQueries({queryKey:['inventory-summary']}); await qc.invalidateQueries({queryKey:['products']});
    },
    onError: (e:any) => setMessage(e?.message || 'Could not save product.')
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="page-title">Scan product</h1>
        <p className="page-sub">Scan a barcode, use a USB scanner, or type the code to find a product and add stock.</p>
      </div>

      <div className="grid gap-6 lg:grid-cols-[1.1fr_0.9fr]">
        <div className="card p-5">
          <div className="flex items-center justify-between gap-3">
            <div className="text-sm font-semibold text-slate-900">Camera scan</div>
            <button className="btn-secondary" onClick={cameraOn ? stopCamera : startCamera}><Camera className="h-4 w-4" />{cameraOn ? 'Stop camera' : 'Start camera'}</button>
          </div>
          <div className="mt-4 overflow-hidden rounded-2xl border border-stone-200 bg-stone-950/95">
            <div className="relative aspect-[4/3] w-full">
              <video ref={videoRef} className="h-full w-full object-cover" muted playsInline />
              {!cameraOn && <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 p-6 text-center text-stone-300">
                <ScanBarcodeIcon />
                <div className="text-sm font-medium text-white">Point your camera at a barcode</div>
                <div className="max-w-sm text-xs text-stone-400">Camera scan works when your browser supports barcode detection. USB scanners and manual entry work everywhere.</div>
              </div>}
              <div className="pointer-events-none absolute inset-0 flex items-center justify-center"><div className="h-40 w-72 rounded-2xl border-2 border-emerald-400/80 shadow-[0_0_0_9999px_rgba(0,0,0,0.25)]" /></div>
            </div>
          </div>
          <div className="mt-4 rounded-xl bg-stone-50 px-4 py-3 text-xs text-slate-600"><span className="font-semibold text-slate-800">USB scanner tip:</span> Click anywhere on this page and scan — the code will be captured automatically.</div>
        </div>

        <div className="space-y-4">
          <div className="card p-5">
            <div className="text-sm font-semibold text-slate-900">Enter barcode or SKU</div>
            <div className="mt-3 flex gap-2">
              <div className="relative flex-1"><Search className="absolute left-3 top-3 h-4 w-4 text-slate-400" /><input className="form-input pl-10" placeholder="Type barcode / SKU and press Find" value={manual} onChange={e=>setManual(e.target.value)} onKeyDown={e=>{ if(e.key==='Enter'){ e.preventDefault(); void lookup(manual); } }} /></div>
              <button className="btn-primary" onClick={()=>void lookup(manual)}>Find</button>
            </div>
            {message && <div className="mt-3 rounded-xl bg-stone-50 px-3 py-2 text-sm text-slate-700">{message}</div>}
          </div>

          {found && !showCreate && (
            <div className="card p-5">
              <div className="text-xs font-semibold uppercase tracking-wide text-emerald-700">Product found</div>
              <div className="mt-3 flex gap-4">
                <div className="h-24 w-24 shrink-0 overflow-hidden rounded-2xl bg-stone-50 ring-1 ring-stone-200">
                  {found.image_url ? <img src={found.image_url} alt={found.product_name||'Product'} className="h-full w-full object-contain p-2" /> : <div className="flex h-full w-full items-center justify-center text-xs text-slate-400">No photo</div>}
                </div>
                <div className="min-w-0">
                  <div className="text-lg font-bold text-slate-900">{found.product_name || found.name}</div>
                  <div className="mt-1 text-sm text-slate-500">{[found.brand, found.pack_size].filter(Boolean).join(' · ') || found.category || 'Product'}</div>
                  <div className="mt-1 text-xs text-slate-500">SKU: {found.sku || '-'} {found.barcode ? `• Barcode: ${found.barcode}` : ''}</div>
                  {found.image_source ? <div className="mt-1 text-[11px] text-slate-400">Photo source: {found.image_source}</div> : null}
                </div>
              </div>
              <div className="mt-4 grid grid-cols-2 gap-3">
                <div className="rounded-xl bg-stone-50 p-3"><div className="text-xs text-slate-500">Available now</div><div className="mt-1 text-xl font-extrabold text-slate-900">{Number(found.total_quantity||0).toLocaleString()} <span className="text-sm font-medium text-slate-500">{found.unit_of_measure}</span></div></div>
                <div className="rounded-xl bg-stone-50 p-3"><div className="text-xs text-slate-500">Status</div><div className="mt-2 text-sm font-semibold text-slate-900">{found.stock_status === 'out_of_stock' ? 'Out of stock' : found.stock_status === 'running_low' ? 'Running low' : 'Enough stock'}</div></div>
              </div>
              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Add quantity</span><input className="form-input" type="number" min="1" value={qty} onChange={e=>setQty(e.target.value)} /></label>
                <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Outlet</span><select className="form-input" value={outletId} onChange={e=>setOutletId(e.target.value)}>{(outlets.data||[]).map((o:any)=><option key={o.id} value={o.id}>{o.outlet_name}</option>)}</select></label>
                <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Batch (optional)</span><input className="form-input" value={batchCode} onChange={e=>setBatchCode(e.target.value)} placeholder="e.g. BATCH-001" /></label>
                <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Expiry date (optional)</span><input className="form-input" type="date" value={expiryDate} onChange={e=>setExpiryDate(e.target.value)} /></label>
              </div>
              <button className="btn-primary mt-4 w-full" onClick={()=>addStock.mutate()} disabled={addStock.isPending}>{addStock.isPending ? 'Saving...' : 'Add stock'}</button>
            </div>
          )}

          {showCreate && (
            <div className="card p-5">
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-900"><Plus className="h-4 w-4 text-emerald-700" />New product</div>
              <p className="mt-1 text-sm text-slate-500">This barcode is not in your catalogue yet. Add it once and save stock.</p>
              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                <label className="sm:col-span-2 text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Product name *</span><input className="form-input" value={form.product_name} onChange={e=>setForm({...form,product_name:e.target.value})} placeholder="e.g. Lux Soap 100g" /></label>
                <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">SKU / code *</span><input className="form-input" value={form.sku} onChange={e=>setForm({...form,sku:e.target.value})} /></label>
                <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Barcode</span><input className="form-input" value={form.barcode} onChange={e=>setForm({...form,barcode:e.target.value})} /></label>
                <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Category</span><input className="form-input" value={form.category} onChange={e=>setForm({...form,category:e.target.value})} /></label>
                <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Brand</span><input className="form-input" value={(form as any).brand || ''} onChange={e=>setForm({...form,brand:e.target.value} as any)} /></label>
                <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Pack size</span><input className="form-input" value={(form as any).pack_size || ''} onChange={e=>setForm({...form,pack_size:e.target.value} as any)} placeholder="e.g. 100g / 1L" /></label>
                <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Unit</span><input className="form-input" value={form.unit_of_measure} onChange={e=>setForm({...form,unit_of_measure:e.target.value})} /></label>
                <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Quantity to add</span><input className="form-input" type="number" min="0" value={qty} onChange={e=>setQty(e.target.value)} /></label>
                <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Selling price</span><input className="form-input" type="number" min="0" step="0.01" value={form.selling_price} onChange={e=>setForm({...form,selling_price:e.target.value})} /></label>
                <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Batch (optional)</span><input className="form-input" value={batchCode} onChange={e=>setBatchCode(e.target.value)} placeholder="e.g. BATCH-001" /></label>
                <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Expiry date (optional)</span><input className="form-input" type="date" value={expiryDate} onChange={e=>setExpiryDate(e.target.value)} /></label>
              </div>
              <button className="btn-primary mt-4 w-full" onClick={()=>createProduct.mutate()} disabled={createProduct.isPending}>{createProduct.isPending ? 'Saving...' : 'Save product & add stock'}</button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function ScanBarcodeIcon() {
  return <svg width="64" height="64" viewBox="0 0 24 24" fill="none" className="text-stone-400"><path d="M4 7V5h2M4 17v2h2M18 5h2v2M20 17v2h-2M7 8v8M10 8v8M12 8v8M15 8v8M17 8v8" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"/></svg>;
}
