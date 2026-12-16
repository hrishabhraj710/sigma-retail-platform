import React, { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  Upload,
} from "lucide-react";
import { api } from "@/services/api";
import type {
  ImportConfirmResponse,
  ImportPreviewResponse,
  ImportType,
  ImportUploadResponse,
  ImportValidationSummary,
} from "@/types";

const IMPORT_TYPES: { value: ImportType; title: string; desc: string }[] = [
  {
    value: "product_master",
    title: "Product Master",
    desc: "SKUs, barcodes, product names, categories, units of measure, and pricing.",
  },
  {
    value: "historical_sales",
    title: "Historical Sales",
    desc: "POS/billing transactions, quantities, prices, discounts, and outlet codes.",
  },
  {
    value: "current_inventory",
    title: "Current Inventory",
    desc: "Outlet-level stock-on-hand snapshots with snapshot timestamps.",
  },
];

export function DataCentrePage() {
  const qc = useQueryClient();
  const [step, setStep] = useState<number>(1);
  const [importType, setImportType] = useState<ImportType>("product_master");
  const [file, setFile] = useState<File | null>(null);
  const [uploadMeta, setUploadMeta] = useState<ImportUploadResponse | null>(null);
  const [preview, setPreview] = useState<ImportPreviewResponse | null>(null);
  const [mapping, setMapping] = useState<Record<string, string | null>>({});
  const [validation, setValidation] = useState<ImportValidationSummary | null>(null);
  const [result, setResult] = useState<ImportConfirmResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const resetWizard = () => {
    setStep(1);
    setFile(null);
    setUploadMeta(null);
    setPreview(null);
    setMapping({});
    setValidation(null);
    setResult(null);
    setError(null);
  };

  const handleUpload = async () => {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const up = await api.uploadImport(importType, file);
      setUploadMeta(up);
      const prev = await api.getImportPreview(up.id);
      setPreview(prev);
      setMapping(prev.column_mapping || {});
      setStep(3);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  };

  const handleValidate = async () => {
    if (!uploadMeta) return;
    setBusy(true);
    setError(null);
    try {
      const summary = await api.validateImport(uploadMeta.id, mapping);
      setValidation(summary);
      setStep(4);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Validation failed");
    } finally {
      setBusy(false);
    }
  };

  const handleConfirm = async () => {
    if (!uploadMeta) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.confirmImport(uploadMeta.id);
      setResult(res);
      setStep(7);
      void qc.invalidateQueries({ queryKey: ["dashboard-overview"] });
      void qc.invalidateQueries({ queryKey: ["products"] });
      void qc.invalidateQueries({ queryKey: ["imports"] });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Confirmation failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-slate-900">Data Centre — Retail Ingestion</h2>
          <p className="text-sm text-slate-500">
            Upload CSV or XLSX exports, map columns, validate quality, and commit safely
          </p>
        </div>
        {step > 1 && (
          <button type="button" onClick={resetWizard} className="btn-secondary">
            Start New Import
          </button>
        )}
      </div>

      {/* Stepper */}
      <div className="flex flex-wrap gap-2 text-xs">
        {[
          "1. Data Type",
          "2. Upload",
          "3. Preview & Map",
          "4. Validation",
          "5. Summary & Confirm",
          "6. Results",
        ].map((label, idx) => {
          const stepNum = idx === 4 ? 5 : idx === 5 ? 7 : idx + 1;
          const active = step === stepNum || (step === 6 && stepNum === 5);
          return (
            <span
              key={label}
              className={`rounded-full px-3 py-1 font-medium ${
                active
                  ? "bg-brand-800 text-white"
                  : step > stepNum
                  ? "bg-emerald-100 text-emerald-800"
                  : "bg-slate-200 text-slate-600"
              }`}
            >
              {label}
            </span>
          );
        })}
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {/* Screen 1: Select Data Type */}
      {step === 1 && (
        <div className="card space-y-5 p-6">
          <h3 className="text-base font-semibold text-slate-900">Select Retail Data Type</h3>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            {IMPORT_TYPES.map((t) => (
              <button
                key={t.value}
                type="button"
                onClick={() => setImportType(t.value)}
                className={`rounded-xl border p-4 text-left transition-all ${
                  importType === t.value
                    ? "border-brand-600 bg-brand-50 ring-2 ring-brand-600/20"
                    : "border-slate-200 hover:border-slate-300"
                }`}
              >
                <div className="font-semibold text-slate-900">{t.title}</div>
                <div className="mt-1 text-xs text-slate-600">{t.desc}</div>
              </button>
            ))}
          </div>
          <div className="flex justify-end">
            <button type="button" onClick={() => setStep(2)} className="btn-primary">
              Continue to Upload
            </button>
          </div>
        </div>
      )}

      {/* Screen 2: Upload */}
      {step === 2 && (
        <div className="card space-y-5 p-6">
          <h3 className="text-base font-semibold text-slate-900">
            Upload File ({importType.replace("_", " ")})
          </h3>
          <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-300 bg-slate-50 p-8 hover:border-brand-500">
            <Upload className="h-8 w-8 text-slate-400" />
            <span className="mt-2 text-sm font-medium text-slate-700">
              Choose a .csv or .xlsx file
            </span>
            <input
              type="file"
              accept=".csv,.xlsx"
              className="hidden"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
            />
          </label>

          {file && (
            <div className="flex items-center justify-between rounded-lg bg-slate-100 px-4 py-3 text-xs">
              <div className="flex items-center gap-2">
                <FileSpreadsheet className="h-4 w-4 text-brand-700" />
                <span className="font-medium text-slate-900">{file.name}</span>
              </div>
              <span className="text-slate-600">
                {(file.size / 1024).toFixed(1)} KB · {importType}
              </span>
            </div>
          )}

          <div className="flex justify-between">
            <button type="button" onClick={() => setStep(1)} className="btn-secondary">
              Back
            </button>
            <button
              type="button"
              disabled={!file || busy}
              onClick={() => void handleUpload()}
              className="btn-primary"
            >
              {busy ? "Parsing..." : "Upload & Preview"}
            </button>
          </div>
        </div>
      )}

      {/* Screen 3: Preview & Column Mapping */}
      {step === 3 && preview && (
        <div className="space-y-6">
          <div className="card p-6 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-base font-semibold text-slate-900">
                  Map Source Columns ({preview.total_rows} rows detected)
                </h3>
                <p className="text-xs text-slate-500">
                  File: {preview.file_name} · Format: {preview.file_type.toUpperCase()}
                </p>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {preview.canonical_fields.map((cf) => (
                <div key={cf.field} className="rounded-lg border border-slate-200 p-3">
                  <label className="mb-1 block text-xs font-medium text-slate-700">
                    {cf.label} {cf.required && <span className="text-red-600">*</span>}
                  </label>
                  <select
                    className="form-input text-xs"
                    value={mapping[cf.field] || ""}
                    onChange={(e) =>
                      setMapping({ ...mapping, [cf.field]: e.target.value || null })
                    }
                  >
                    <option value="">-- Not mapped --</option>
                    {preview.detected_headers.map((h) => (
                      <option key={h} value={h}>
                        {h}
                      </option>
                    ))}
                  </select>
                </div>
              ))}
            </div>
          </div>

          <div className="card overflow-x-auto p-4">
            <h4 className="mb-3 text-xs font-semibold uppercase text-slate-500">
              Preview (First {preview.preview_rows.length} rows)
            </h4>
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50">
                <tr>
                  <th className="px-3 py-2">#</th>
                  {preview.detected_headers.map((h) => (
                    <th key={h} className="px-3 py-2">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {preview.preview_rows.map((r, idx) => (
                  <tr key={idx}>
                    <td className="px-3 py-2 text-slate-400">{String(r.row_number)}</td>
                    {preview.detected_headers.map((h) => (
                      <td key={h} className="px-3 py-2 text-slate-700">
                        {String(r[h] ?? "")}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex justify-end">
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleValidate()}
              className="btn-primary"
            >
              {busy ? "Validating..." : "Run Validation"}
            </button>
          </div>
        </div>
      )}

      {/* Screen 4 & 5: Validation + Summary */}
      {(step === 4 || step === 5) && validation && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
            <div className="card p-4">
              <div className="text-xs text-slate-500">Total</div>
              <div className="text-xl font-bold">{validation.total_rows}</div>
            </div>
            <div className="card p-4">
              <div className="text-xs text-emerald-700">Valid</div>
              <div className="text-xl font-bold text-emerald-700">{validation.valid_rows}</div>
            </div>
            <div className="card p-4">
              <div className="text-xs text-amber-700">Warnings</div>
              <div className="text-xl font-bold text-amber-700">{validation.warning_rows}</div>
            </div>
            <div className="card p-4">
              <div className="text-xs text-red-700">Errors</div>
              <div className="text-xl font-bold text-red-700">{validation.failed_rows}</div>
            </div>
            <div className="card p-4">
              <div className="text-xs text-slate-600">Duplicates</div>
              <div className="text-xl font-bold text-slate-700">{validation.duplicate_rows}</div>
            </div>
          </div>

          {validation.errors.length > 0 && (
            <div className="card p-5">
              <div className="mb-3 flex items-center justify-between">
                <h4 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                  <AlertTriangle className="h-4 w-4 text-amber-500" />
                  Validation Issues ({validation.errors.length})
                </h4>
                <button
                  type="button"
                  onClick={() => void api.downloadImportErrorsCsv(validation.id)}
                  className="btn-secondary text-xs"
                >
                  <Download className="h-3.5 w-3.5" />
                  Download Error CSV
                </button>
              </div>
              <div className="max-h-64 overflow-y-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50">
                    <tr>
                      <th className="px-3 py-2">Row</th>
                      <th className="px-3 py-2">Severity</th>
                      <th className="px-3 py-2">Field</th>
                      <th className="px-3 py-2">Code</th>
                      <th className="px-3 py-2">Message</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {validation.errors.map((e) => (
                      <tr key={e.id}>
                        <td className="px-3 py-2">{e.row_number}</td>
                        <td className="px-3 py-2 uppercase font-semibold">{e.severity}</td>
                        <td className="px-3 py-2 font-mono">{e.field_name || "—"}</td>
                        <td className="px-3 py-2 font-mono">{e.error_code}</td>
                        <td className="px-3 py-2">{e.error_message}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          <div className="card flex flex-wrap items-center justify-between gap-4 p-5">
            <div className="text-sm text-slate-700">
              Ready to persist{" "}
              <span className="font-bold text-emerald-700">{validation.ready_to_import_rows}</span>{" "}
              records. Rejected and duplicate rows will not be imported.
            </div>
            <div className="flex gap-3">
              <button type="button" onClick={() => setStep(3)} className="btn-secondary">
                Adjust Mapping
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleConfirm()}
                className="btn-primary"
              >
                {busy ? "Importing..." : "Confirm & Import"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Screen 7: Results */}
      {step === 7 && result && (
        <div className="card space-y-5 p-6">
          <div className="flex items-center gap-3">
            <CheckCircle2 className="h-7 w-7 text-emerald-600" />
            <div>
              <h3 className="text-lg font-bold text-slate-900">Import Complete</h3>
              <p className="text-xs text-slate-500">
                Processed in {result.processing_duration_ms} ms · Status: {result.status}
              </p>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4 text-sm">
            <div className="rounded-lg bg-emerald-50 p-4">
              <div className="text-xs text-emerald-700">Imported</div>
              <div className="text-xl font-bold text-emerald-800">{result.successful_rows}</div>
            </div>
            <div className="rounded-lg bg-red-50 p-4">
              <div className="text-xs text-red-700">Rejected</div>
              <div className="text-xl font-bold text-red-800">{result.failed_rows}</div>
            </div>
            <div className="rounded-lg bg-slate-100 p-4">
              <div className="text-xs text-slate-600">Duplicates Skipped</div>
              <div className="text-xl font-bold text-slate-800">{result.duplicate_rows}</div>
            </div>
            <div className="rounded-lg bg-amber-50 p-4">
              <div className="text-xs text-amber-700">Warnings</div>
              <div className="text-xl font-bold text-amber-800">{result.warning_rows}</div>
            </div>
          </div>

          <div className="flex flex-wrap gap-3">
            {(result.failed_rows > 0 || result.duplicate_rows > 0) && (
              <button
                type="button"
                onClick={() => void api.downloadImportErrorsCsv(result.id)}
                className="btn-secondary"
              >
                <Download className="h-4 w-4" />
                Download Error Report (CSV)
              </button>
            )}
            <button type="button" onClick={resetWizard} className="btn-primary">
              Import Another File
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
