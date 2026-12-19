import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { z } from "zod";
import { useAuth } from "@/hooks/useAuth";
import { api } from "@/services/api";

const schema = z.object({ email: z.string().email("Enter a valid email address"), password: z.string().min(1, "Password is required") });

export function SignInPage() {
  const { setSession } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState(""); const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null); const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault(); setError(null);
    const parsed = schema.safeParse({ email, password });
    if (!parsed.success) { setError(parsed.error.errors[0].message); return; }
    setLoading(true);
    try { const res = await api.signIn(parsed.data); setSession(res.access_token, res.user, res.tenant); navigate("/"); }
    catch (err) { setError(err instanceof Error ? err.message : "Sign in failed"); }
    finally { setLoading(false); }
  };

  return (
    <div className="min-h-screen bg-stone-50 px-4 py-10">
      <div className="mx-auto grid max-w-5xl items-center gap-8 lg:grid-cols-2">
        <div className="hidden lg:block">
          <div className="inline-flex items-center gap-3"><div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-emerald-700 text-xl font-bold text-white">S</div><div><div className="text-2xl font-extrabold tracking-tight text-slate-900">SIGMA</div><div className="text-sm text-slate-500">Inventory for Indian retail stores</div></div></div>
          <h2 className="mt-10 text-4xl font-extrabold tracking-tight text-slate-900">Know what’s in your store. <span className="text-emerald-700">In seconds.</span></h2>
          <p className="mt-4 max-w-md text-base leading-7 text-slate-600">Track products, scan barcodes, add stock, and see what’s running low — without complicated software.</p>
          <div className="mt-8 space-y-3 text-sm text-slate-700">
            {['See available stock at a glance','Scan products and add stock fast','Spot low stock before it becomes a problem'].map(t=>(<div key={t} className="flex items-center gap-3"><div className="h-2 w-2 rounded-full bg-emerald-600"/>{t}</div>))}
          </div>
        </div>
        <div className="card mx-auto w-full max-w-md p-8">
          <div className="mb-6 flex items-center gap-3 lg:hidden"><div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-emerald-700 font-bold text-white">S</div><div><h1 className="text-xl font-bold text-slate-900">SIGMA</h1><p className="text-xs text-slate-500">Inventory for your store</p></div></div>
          <h1 className="text-2xl font-extrabold tracking-tight text-slate-900">Sign in</h1>
          <p className="mt-1 text-sm text-slate-500">Welcome back. Manage your store inventory.</p>
          {error && <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>}
          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            <div><label className="mb-1 block text-xs font-semibold text-slate-700">Email</label><input type="email" className="form-input" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@yourstore.com" required /></div>
            <div><label className="mb-1 block text-xs font-semibold text-slate-700">Password</label><input type="password" className="form-input" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Enter your password" required /></div>
            <button type="submit" disabled={loading} className="btn-primary w-full">{loading ? "Signing in..." : "Sign in"}</button>
          </form>
          <p className="mt-5 text-center text-sm text-slate-500">New to SIGMA? <Link to="/signup" className="font-semibold text-emerald-700 hover:underline">Create a workspace</Link></p>
        </div>
      </div>
    </div>
  );
}
