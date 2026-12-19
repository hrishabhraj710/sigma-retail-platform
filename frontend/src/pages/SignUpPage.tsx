import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { z } from "zod";
import { useAuth } from "@/hooks/useAuth";
import { api } from "@/services/api";

const schema = z.object({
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
  const [form, setForm] = useState({ business_name: "", business_type: "supermarket", owner_name: "", email: "", password: "", initial_outlet_name: "Main Store", initial_outlet_code: "STORE-01", initial_outlet_city: "" });
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault(); setError(null);
    const parsed = schema.safeParse(form);
    if (!parsed.success) { setError(parsed.error.errors[0].message); return; }
    setLoading(true);
    try { const res = await api.signUp(parsed.data); setSession(res.access_token, res.user, res.tenant); navigate("/"); }
    catch (err) { setError(err instanceof Error ? err.message : "Could not create workspace"); }
    finally { setLoading(false); }
  };

  return (
    <div className="min-h-screen bg-stone-50 px-4 py-10">
      <div className="mx-auto max-w-2xl">
        <div className="mb-6 flex items-center gap-3"><div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-emerald-700 text-lg font-bold text-white">S</div><div><div className="text-xl font-extrabold text-slate-900">Create your SIGMA workspace</div><div className="text-sm text-slate-500">Set up your store in a minute.</div></div></div>
        <div className="card p-8">
          {error && <div className="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>}
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Business name *</span><input className="form-input" value={form.business_name} onChange={(e) => setForm({ ...form, business_name: e.target.value })} placeholder="e.g. FreshMart" required /></label>
              <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Business type</span><select className="form-input" value={form.business_type} onChange={(e) => setForm({ ...form, business_type: e.target.value })}><option value="supermarket">Supermarket</option><option value="minimart">Mini-mart</option><option value="grocery">Grocery store</option></select></label>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Your name *</span><input className="form-input" value={form.owner_name} onChange={(e) => setForm({ ...form, owner_name: e.target.value })} placeholder="Your name" required /></label>
              <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Email *</span><input type="email" className="form-input" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} placeholder="you@yourstore.com" required /></label>
            </div>
            <label className="block text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Password *</span><input type="password" className="form-input" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} placeholder="At least 8 characters" required /></label>
            <div className="rounded-2xl bg-stone-50 p-4">
              <div className="text-sm font-semibold text-slate-900">First store (optional)</div>
              <div className="mt-3 grid gap-4 sm:grid-cols-3">
                <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Store name</span><input className="form-input" value={form.initial_outlet_name} onChange={(e) => setForm({ ...form, initial_outlet_name: e.target.value })} /></label>
                <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">Store code</span><input className="form-input" value={form.initial_outlet_code} onChange={(e) => setForm({ ...form, initial_outlet_code: e.target.value })} /></label>
                <label className="text-sm"><span className="mb-1 block text-xs font-semibold text-slate-700">City</span><input className="form-input" value={form.initial_outlet_city} onChange={(e) => setForm({ ...form, initial_outlet_city: e.target.value })} /></label>
              </div>
            </div>
            <button type="submit" disabled={loading} className="btn-primary w-full">{loading ? "Creating workspace..." : "Create workspace"}</button>
          </form>
          <p className="mt-5 text-center text-sm text-slate-500">Already have an account? <Link to="/signin" className="font-semibold text-emerald-700 hover:underline">Sign in</Link></p>
        </div>
      </div>
    </div>
  );
}
