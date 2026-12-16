import React from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Building2, CheckCircle2, Database, Package, ShoppingCart } from "lucide-react";
import { api } from "@/services/api";

export function OverviewPage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ["dashboard-overview"],
    queryFn: api.getDashboardOverview,
  });

  if (isLoading) {
    return <div className="text-sm text-slate-500">Loading operational overview...</div>;
  }

  if (error || !data) {
    return (
      <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
        Failed to load dashboard overview: {error instanceof Error ? error.message : "Unknown error"}
      </div>
    );
  }

  const hasData =
    data.active_skus_count > 0 ||
    data.sales_transactions_count > 0 ||
    data.inventory_snapshots_count > 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900">Retail Operations Overview</h2>
          <p className="text-sm text-slate-500">
            Live database metrics across your outlets and validated imports
          </p>
        </div>
        <Link to="/data-centre" className="btn-primary">
          <Database className="h-4 w-4" />
          Import Retail Data
        </Link>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="card p-5">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Outlets</span>
            <Building2 className="h-4 w-4 text-brand-600" />
          </div>
          <div className="mt-2 text-2xl font-bold text-slate-900">{data.outlets_count}</div>
          <div className="mt-1 text-xs text-slate-500">{data.active_outlets_count} active</div>
        </div>

        <div className="card p-5">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Active SKUs</span>
            <Package className="h-4 w-4 text-brand-600" />
          </div>
          <div className="mt-2 text-2xl font-bold text-slate-900">{data.active_skus_count}</div>
          <div className="mt-1 text-xs text-slate-500">Canonical product master</div>
        </div>

        <div className="card p-5">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Sales Transactions</span>
            <ShoppingCart className="h-4 w-4 text-brand-600" />
          </div>
          <div className="mt-2 text-2xl font-bold text-slate-900">
            {data.sales_transactions_count}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            Total imported value: {Number(data.sales_total_revenue).toLocaleString()}
          </div>
        </div>

        <div className="card p-5">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Inventory Snapshots</span>
            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          </div>
          <div className="mt-2 text-2xl font-bold text-slate-900">
            {data.inventory_snapshots_count}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            {data.latest_inventory_snapshot_at
              ? `Latest: ${new Date(data.latest_inventory_snapshot_at).toLocaleDateString()}`
              : "No snapshots yet"}
          </div>
        </div>
      </div>

      {!hasData && (
        <div className="card border-dashed border-brand-300 bg-brand-50/50 p-6">
          <h3 className="text-base font-semibold text-slate-900">
            Your workspace is ready for retail data
          </h3>
          <p className="mt-1 text-sm text-slate-600">
            Start by verifying your outlets, then import your Product Master, Historical Sales, and
            Current Inventory CSV/XLSX files in the Data Centre.
          </p>
          <div className="mt-4 flex flex-wrap gap-3">
            <Link to="/outlets" className="btn-secondary">
              Manage Outlets
            </Link>
            <Link to="/data-centre" className="btn-primary">
              Start First Import <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="card p-5">
          <h3 className="text-sm font-semibold text-slate-900">Data Quality & Latest Import</h3>
          <div className="mt-4 grid grid-cols-2 gap-4 text-sm">
            <div>
              <div className="text-xs text-slate-500">Completed Imports</div>
              <div className="font-semibold text-slate-900">
                {data.data_quality.completed_imports}
              </div>
            </div>
            <div>
              <div className="text-xs text-slate-500">Validation Pass Rate</div>
              <div className="font-semibold text-slate-900">
                {data.data_quality.pass_rate_percent !== null
                  ? `${data.data_quality.pass_rate_percent}%`
                  : "—"}
              </div>
            </div>
            <div>
              <div className="text-xs text-slate-500">Successful Rows</div>
              <div className="font-semibold text-emerald-700">
                {data.data_quality.successful_rows}
              </div>
            </div>
            <div>
              <div className="text-xs text-slate-500">Rejected / Duplicates</div>
              <div className="font-semibold text-slate-700">
                {data.data_quality.failed_rows} errors · {data.data_quality.duplicate_rows} dupes
              </div>
            </div>
          </div>

          {data.latest_import && (
            <div className="mt-4 rounded-lg bg-slate-50 p-3 text-xs text-slate-600">
              <div className="font-medium text-slate-800">
                Latest: {data.latest_import.file_name} ({data.latest_import.import_type})
              </div>
              <div className="mt-1">
                Status: <span className="font-semibold">{data.latest_import.status}</span> ·{" "}
                {data.latest_import.successful_rows}/{data.latest_import.total_rows} imported
              </div>
            </div>
          )}
        </div>

        <div className="card p-5">
          <h3 className="text-sm font-semibold text-slate-900">Recent Activity</h3>
          {data.recent_activity.length === 0 ? (
            <p className="mt-4 text-xs text-slate-500">No activity recorded yet.</p>
          ) : (
            <ul className="mt-3 divide-y divide-slate-100 text-xs">
              {data.recent_activity.slice(0, 8).map((ev) => (
                <li key={ev.id} className="flex items-center justify-between py-2">
                  <span className="font-medium text-slate-700">{ev.action}</span>
                  <span className="text-slate-400">
                    {new Date(ev.created_at).toLocaleString()}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
