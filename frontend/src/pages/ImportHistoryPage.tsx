import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { api } from "@/services/api";
import type { ImportJob } from "@/types";

export function ImportHistoryPage() {
  const [importType, setImportType] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  const { data, isLoading } = useQuery({
    queryKey: ["imports", importType, statusFilter],
    queryFn: () =>
      api.listImports({
        import_type: importType || undefined,
        status: statusFilter || undefined,
        page: 1,
      }),
  });

  const jobs = data?.items || [];

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-slate-900">Import History</h2>
        <p className="text-sm text-slate-500">
          Audit trail of all retail file uploads, validation counts, and error reports
        </p>
      </div>

      <div className="card flex flex-wrap gap-3 p-4">
        <select
          className="form-input w-52"
          value={importType}
          onChange={(e) => setImportType(e.target.value)}
        >
          <option value="">All Import Types</option>
          <option value="product_master">Product Master</option>
          <option value="historical_sales">Historical Sales</option>
          <option value="current_inventory">Current Inventory</option>
        </select>

        <select
          className="form-input w-44"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option value="">All Statuses</option>
          <option value="completed">Completed</option>
          <option value="validated">Validated</option>
          <option value="uploaded">Uploaded</option>
          <option value="failed">Failed</option>
        </select>
      </div>

      <div className="card overflow-x-auto">
        {isLoading ? (
          <div className="p-6 text-sm text-slate-500">Loading import history...</div>
        ) : jobs.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">
            No imports recorded yet.
          </div>
        ) : (
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">File</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Imported</th>
                <th className="px-4 py-3">Errors</th>
                <th className="px-4 py-3">Dupes</th>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3 text-right">Errors CSV</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {jobs.map((j: ImportJob) => (
                <tr key={j.id}>
                  <td className="px-4 py-3 font-medium text-slate-900">{j.file_name}</td>
                  <td className="px-4 py-3 text-xs text-slate-600">
                    {j.import_type.replace("_", " ")}
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`badge ${
                        j.status === "completed"
                          ? "bg-emerald-100 text-emerald-800"
                          : j.status === "failed"
                          ? "bg-red-100 text-red-800"
                          : "bg-slate-100 text-slate-700"
                      }`}
                    >
                      {j.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 font-medium text-emerald-700">{j.successful_rows}</td>
                  <td className="px-4 py-3 text-red-700">{j.failed_rows}</td>
                  <td className="px-4 py-3 text-slate-600">{j.duplicate_rows}</td>
                  <td className="px-4 py-3 text-xs text-slate-500">
                    {new Date(j.created_at).toLocaleString()}
                  </td>
                  <td className="px-4 py-3 text-right">
                    {(j.failed_rows > 0 || j.duplicate_rows > 0 || j.warning_rows > 0) && (
                      <button
                        type="button"
                        onClick={() => void api.downloadImportErrorsCsv(j.id)}
                        className="inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline"
                      >
                        <Download className="h-3.5 w-3.5" />
                        CSV
                      </button>
                    )}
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
