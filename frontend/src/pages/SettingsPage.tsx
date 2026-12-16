import React, { useState } from "react";
import { useAuth } from "@/hooks/useAuth";
import { api } from "@/services/api";

export function SettingsPage() {
  const { user, tenant, refreshMe } = useAuth();
  const [businessName, setBusinessName] = useState(tenant?.business_name || "");
  const [businessType, setBusinessType] = useState(tenant?.business_type || "supermarket");
  const [saved, setSaved] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaved(null);
    setErr(null);
    try {
      await api.updateTenant({ business_name: businessName, business_type: businessType });
      await refreshMe();
      setSaved("Workspace settings updated.");
    } catch (error) {
      setErr(error instanceof Error ? error.message : "Failed to update settings");
    }
  };

  return (
    <div className="max-w-2xl space-y-6">
      <div>
        <h2 className="text-xl font-bold text-slate-900">Workspace Settings</h2>
        <p className="text-sm text-slate-500">Manage your retail workspace profile and account</p>
      </div>

      <form onSubmit={handleSave} className="card space-y-4 p-6">
        <h3 className="text-sm font-semibold text-slate-900">Business Profile</h3>
        {saved && <div className="text-xs text-emerald-700">{saved}</div>}
        {err && <div className="text-xs text-red-600">{err}</div>}

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-700">Business Name</label>
          <input
            className="form-input"
            value={businessName}
            onChange={(e) => setBusinessName(e.target.value)}
            required
          />
        </div>
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-700">Business Type</label>
          <select
            className="form-input"
            value={businessType}
            onChange={(e) => setBusinessType(e.target.value)}
          >
            <option value="supermarket">Supermarket Chain</option>
            <option value="minimart">Organised Mini-Mart</option>
            <option value="grocery">Grocery Chain</option>
          </select>
        </div>
        <button type="submit" className="btn-primary">
          Save Changes
        </button>
      </form>

      <div className="card space-y-2 p-6 text-sm">
        <h3 className="font-semibold text-slate-900">Authenticated User</h3>
        <div className="text-xs text-slate-600">Name: {user?.name}</div>
        <div className="text-xs text-slate-600">Email: {user?.email}</div>
        <div className="text-xs text-slate-600">Role: {user?.role}</div>
        <div className="text-xs text-slate-400 font-mono">Tenant ID: {tenant?.id}</div>
      </div>
    </div>
  );
}
