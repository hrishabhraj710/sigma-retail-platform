import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Download, FileSpreadsheet, Upload } from "lucide-react";
import { api } from "@/services/api";
import type { ImportConfirmResponse, ImportPreviewResponse, ImportType, ImportUploadResponse, ImportValidationSummary } from "@/types";

const TYPES: { value: ImportType; title: string; desc: string }[] = [
  { value: "product_master", title: "Product list", desc: "Add or update products (name, SKU, barcode, price)." },
  { value: "current_inventory", title: "Current stock", desc: "Upload stock quantities for your outlets." },
  { value: "historical_sales", title: "Past sales", desc: "Optional: upload past sales for better insights." },
];

export function ReportsPage() {
  const qc = useQueryClient();
  const [step,setStep]=useState(1); const [importType,setImportType]=useState<ImportType>('product_master');
  const [file,setFile]=useState<File|null>(null); const [uploadMeta,setUploadMeta]=useState<ImportUploadResponse|null>(null);
  const [preview,setPreview]=useState<ImportPreviewResponse|null>(null); const [mapping,setMapping]=useState<Record<string,string|null>>({});
  const [validation,setValidation]=useState<ImportValidationSummary|null>(null); const [result,setResult]=useState<ImportConfirmResponse|null>(null);
  const [busy,setBusy]=useState(false); const [error,setError]=useState<string|null>(null);

  const summary = useQuery({queryKey:['inventory-summary'], queryFn: api.getInventorySummary});
  const imports = useQuery({queryKey:['imports-recent'], queryFn: ()=>api.listImports({page:1})});
  const totals = summary.data?.totals || {total_products:0,enough_stock:0,running_low:0,out_of_stock:0};

  const reset = ()=>{ setStep(1); setFile(null); setUploadMeta(null); setPreview(null); setMapping({}); setValidation(null); setResult(null); setError(null); };
  const upload = async ()=>{ if(!file) return; setBusy(true); setError(null); try{ const up=await api.uploadImport(importType,file); setUploadMeta(up); const prev=await api.getImportPreview(up.id); setPreview(prev); setMapping(prev.column_mapping||{}); setStep(3);}catch(e:any){setError(e.message||'Upload failed')}finally{setBusy(false)} };
  const validate = async ()=>{ if(!uploadMeta) return; setBusy(true); setError(null); try{ const s=await api.validateImport(uploadMeta.id,mapping); setValidation(s); setStep(4);}catch(e:any){setError(e.message||'Validation failed')}finally{setBusy(false)} };
  const confirm = async ()=>{ if(!uploadMeta) return; setBusy(true); setError(null); try{ const r=await api.confirmImport(uploadMeta.id); setResult(r); setStep(5); await qc.invalidateQueries(); }catch(e:any){setError(e.message||'Import failed')}finally{setBusy(false)} };

  return <div className="space-y-6">
    <div><h1 className="page-title">Reports & imports</h1><p className="page-sub">See a quick summary and import product or stock files (CSV or Excel).</p></div>

    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      <div className="stat-card"><div className="text-sm text-slate-500">Total products</div><div className="mt-2 text-3xl font-extrabold">{totals.total_products}</div></div>
      <div className="stat-card"><div className="text-sm text-slate-500">Enough stock</div><div className="mt-2 text-3xl font-extrabold text-emerald-700">{totals.enough_stock}</div></div>
      <div className="stat-card"><div className="text-sm text-slate-500">Running low</div><div className="mt-2 text-3xl font-extrabold text-amber-700">{totals.running_low}</div></div>
      <div className="stat-card"><div className="text-sm text-slate-500">Out of stock</div><div className="mt-2 text-3xl font-extrabold text-rose-700">{totals.out_of_stock}</div></div>
    </div>

    <div className="card p-6">
      <div className="flex items-center justify-between gap-4"><div><h2 className="text-lg font-bold text-slate-900">Import data</h2><p className="text-sm text-slate-500">Upload CSV/XLSX, check the preview, then confirm.</p></div>{step>1 && <button className="btn-secondary" onClick={reset}>Start over</button>}</div>
      {error && <div className="mt-4 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div>}

      {step===1 && <div className="mt-5 space-y-4">
        <div className="grid gap-3 md:grid-cols-3">{TYPES.map(t=>(<button key={t.value} onClick={()=>setImportType(t.value)} className={`rounded-2xl border p-4 text-left ${importType===t.value?'border-emerald-600 bg-emerald-50 ring-2 ring-emerald-600/10':'border-stone-200 hover:border-stone-300'}`}><div className="font-semibold text-slate-900">{t.title}</div><div className="mt-1 text-xs text-slate-600">{t.desc}</div></button>))}</div>
        <div className="flex justify-end"><button className="btn-primary" onClick={()=>setStep(2)}>Continue</button></div>
      </div>}

      {step===2 && <div className="mt-5 space-y-4">
        <label className="flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed border-stone-300 bg-stone-50 p-10 hover:border-emerald-500"><Upload className="h-8 w-8 text-slate-400"/><span className="mt-2 text-sm font-medium text-slate-700">Choose a CSV or Excel file</span><input type="file" accept=".csv,.xlsx" className="hidden" onChange={e=>setFile(e.target.files?.[0]||null)}/></label>
        {file && <div className="flex items-center gap-2 rounded-xl bg-stone-50 px-4 py-3 text-sm text-slate-700"><FileSpreadsheet className="h-4 w-4 text-emerald-700"/>{file.name} <span className="text-slate-400">({(file.size/1024).toFixed(1)} KB)</span></div>}
        <div className="flex justify-between"><button className="btn-secondary" onClick={()=>setStep(1)}>Back</button><button className="btn-primary" disabled={!file||busy} onClick={upload}>{busy?'Uploading...':'Upload & preview'}</button></div>
      </div>}

      {step===3 && preview && <div className="mt-5 space-y-4">
        <div className="text-sm text-slate-600">File: <span className="font-medium text-slate-900">{preview.file_name}</span> · {preview.total_rows} rows found. Check the column mapping below.</div>
        <div className="grid gap-3 md:grid-cols-2">{preview.canonical_fields.map((f:any)=>(<label key={f.field} className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">{f.label}{f.required?' *':''}</span><select className="form-input" value={mapping[f.field]||''} onChange={e=>setMapping({...mapping,[f.field]:e.target.value||null})}><option value="">(not mapped)</option>{(preview.detected_headers||[]).map((h:string)=><option key={h} value={h}>{h}</option>)}</select></label>))}</div>
        <div className="flex justify-end"><button className="btn-primary" disabled={busy} onClick={validate}>{busy?'Checking...':'Check file'}</button></div>
      </div>}

      {step===4 && validation && <div className="mt-5 space-y-4">
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-xl bg-stone-50 p-4"><div className="text-xs text-slate-500">Rows found</div><div className="text-2xl font-extrabold">{validation.total_rows}</div></div>
          <div className="rounded-xl bg-emerald-50 p-4"><div className="text-xs text-emerald-700">Ready to import</div><div className="text-2xl font-extrabold text-emerald-800">{validation.ready_to_import_rows}</div></div>
          <div className="rounded-xl bg-rose-50 p-4"><div className="text-xs text-rose-700">Problems</div><div className="text-2xl font-extrabold text-rose-800">{validation.failed_rows}</div></div>
          <div className="rounded-xl bg-amber-50 p-4"><div className="text-xs text-amber-700">Duplicates / warnings</div><div className="text-2xl font-extrabold text-amber-800">{validation.duplicate_rows + validation.warning_rows}</div></div>
        </div>
        {validation.errors?.length>0 && <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900"><div className="font-semibold flex items-center gap-2"><AlertTriangle className="h-4 w-4"/>Some rows need attention</div><ul className="mt-2 list-disc pl-5 space-y-1 text-xs">{validation.errors.slice(0,6).map((er:any,i:number)=><li key={i}>Row {er.row_number}: {er.error_message}</li>)}</ul></div>}
        <div className="flex justify-between"><button className="btn-secondary" onClick={()=>setStep(3)}>Back</button><button className="btn-primary" disabled={busy || validation.ready_to_import_rows===0} onClick={confirm}>{busy?'Importing...':'Confirm import'}</button></div>
      </div>}

      {step===5 && result && <div className="mt-6 rounded-2xl bg-emerald-50 p-6 text-center"><CheckCircle2 className="mx-auto h-10 w-10 text-emerald-700"/><h3 className="mt-3 text-lg font-bold text-slate-900">Import completed</h3><p className="mt-1 text-sm text-slate-600">{result.successful_rows} rows imported successfully. {result.failed_rows} failed, {result.duplicate_rows} duplicates skipped.</p><button className="btn-primary mt-4" onClick={reset}>Import another file</button></div>}
    </div>

    <div className="card overflow-hidden">
      <div className="border-b border-stone-200 px-5 py-4"><h2 className="text-sm font-semibold text-slate-900">Recent imports</h2></div>
      <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead className="bg-stone-50 text-xs uppercase text-slate-500"><tr><th className="px-4 py-3">File</th><th className="px-4 py-3">Type</th><th className="px-4 py-3">Status</th><th className="px-4 py-3">Imported</th><th className="px-4 py-3">Date</th><th className="px-4 py-3"></th></tr></thead><tbody className="divide-y divide-stone-100">{((imports.data?.items)||[]).slice(0,8).map((j:any)=>(<tr key={j.id}><td className="px-4 py-3 font-medium text-slate-900">{j.file_name}</td><td className="px-4 py-3 text-slate-600">{String(j.import_type).replace('_',' ')}</td><td className="px-4 py-3"><span className={`badge ${j.status==='completed'?'bg-emerald-100 text-emerald-800':j.status==='failed'?'bg-rose-100 text-rose-800':'bg-stone-100 text-slate-700'}`}>{j.status}</span></td><td className="px-4 py-3 text-slate-700">{j.successful_rows}/{j.total_rows}</td><td className="px-4 py-3 text-xs text-slate-500">{new Date(j.created_at).toLocaleString()}</td><td className="px-4 py-3 text-right">{(j.failed_rows>0||j.duplicate_rows>0) && <button onClick={()=>void api.downloadImportErrorsCsv(j.id)} className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-700"><Download className="h-3.5 w-3.5"/>Errors</button>}</td></tr>))}{!((imports.data?.items)||[]).length && <tr><td className="px-4 py-6 text-sm text-slate-500" colSpan={6}>No imports yet.</td></tr>}</tbody></table></div>
    </div>
  </div>;
}
