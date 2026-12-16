import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { z } from "zod";
import { useAuth } from "@/hooks/useAuth";
import { api } from "@/services/api";

const signUpSchema = z.object({
  business_name: z.string().min(2, "Business name is required"),
  business_type: z.string().min(2),
  owner_name: z.string().min(2, "Your name is required"),
  email: z.string().email("Valid email required"),
  password: z.string().min(8, "Password must be at least 8 characters"),
  initial_outlet_name: z.string().optional(),
  initial_outlet_code: z.string().optional(),
  initial_outlet_city: z.string().optional(),
});

export function SignUpPage() {
  const { setSession } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({
    business_name: "",
    business_type: "supermarket",
    owner_name: "",
    email: "",
    password: "",
    initial_outlet_name: "",
    initial_outlet_code: "",
    initial_outlet_city: "",
  });
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const parsed = signUpSchema.safeParse(form);
    if (!parsed.success) {
      setError(parsed.error.errors[0].message);
      return;
    }
    setLoading(true);
    try {
      const res = await api.signUp(parsed.data);
      setSession(res.access_token, res.user, res.tenant);
      navigate("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign up failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 px-4 py-8">
      <div className="card w-full max-w-lg p-8">
        <div className="mb-6">
          <h1 className="text-xl font-bold text-slate-900">Create SIGMA Workspace</h1>
          <p className="text-xs text-slate-500">
            Set up your multi-outlet retail workspace and initial store
          </p>
        </div>

        {error && (
          <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Business Name *</label>
              <input
                className="form-input"
                value={form.business_name}
                onChange={(e) => setForm({ ...form, business_name: e.target.value })}
                placeholder="FreshMart Retail"
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Business Type</label>
              <select
                className="form-input"
                value={form.business_type}
                onChange={(e) => setForm({ ...form, business_type: e.target.value })}
              >
                <option value="supermarket">Supermarket Chain</option>
                <option value="minimart">Organised Mini-Mart</option>
                <option value="grocery">Grocery Chain</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Owner Name *</label>
              <input
                className="form-input"
                value={form.owner_name}
                onChange={(e) => setForm({ ...form, owner_name: e.target.value })}
                placeholder="Rajesh Kumar"
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Email *</label>
              <input
                type="email"
                className="form-input"
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
                placeholder="rajesh@freshmart.com"
                required
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">
              Password * (min 8 characters)
            </label>
            <input
              type="password"
              className="form-input"
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
              required
            />
          </div>

          <div className="border-t border-slate-200 pt-4">
            <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
              Initial Outlet (Optional)
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <input
                className="form-input"
                placeholder="Outlet Name"
                value={form.initial_outlet_name}
                onChange={(e) => setForm({ ...form, initial_outlet_name: e.target.value })}
              />
              <input
                className="form-input"
                placeholder="Code (e.g. STR-01)"
                value={form.initial_outlet_code}
                onChange={(e) => setForm({ ...form, initial_outlet_code: e.target.value })}
              />
              <input
                className="form-input"
                placeholder="City"
                value={form.initial_outlet_city}
                onChange={(e) => setForm({ ...form, initial_outlet_city: e.target.value })}
              />
            </div>
          </div>

          <button type="submit" disabled={loading} className="btn-primary w-full">
            {loading ? "Creating workspace..." : "Create Workspace"}
          </button>
        </form>

        <p className="mt-5 text-center text-xs text-slate-500">
          Already have an account?{" "}
          <Link to="/signin" className="font-medium text-brand-700 hover:underline">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
