import React from "react";
import { NavLink, Outlet as RouterOutlet } from "react-router-dom";
import { BarChart3, Boxes, Home, LogOut, ScanBarcode, Settings, History } from "lucide-react";
import { useAuth } from "@/hooks/useAuth";

const NAV = [
  { to: "/", label: "Overview", icon: Home, end: true },
  { to: "/inventory", label: "Inventory", icon: Boxes },
  { to: "/scan", label: "Scan Product", icon: ScanBarcode },
  { to: "/activity", label: "Stock Activity", icon: History },
  { to: "/reports", label: "Reports", icon: BarChart3 },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function AppShell() {
  const { user, tenant, signOut } = useAuth();
  return (
    <div className="min-h-screen bg-stone-50 text-slate-900">
      <div className="flex min-h-screen">
        <aside className="hidden w-72 shrink-0 border-r border-stone-200 bg-white/90 px-4 py-5 md:flex md:flex-col">
          <div className="mb-8 flex items-center gap-3 px-2">
            <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-emerald-700 text-lg font-bold text-white shadow-sm">S</div>
            <div>
              <div className="text-lg font-semibold tracking-tight text-slate-900">SIGMA</div>
              <div className="text-xs text-slate-500">Inventory for your store</div>
            </div>
          </div>
          <nav className="space-y-1.5">
            {NAV.map(({ to, label, icon: Icon, end }) => (
              <NavLink key={to} to={to} end={end}
                className={({ isActive }) => `flex items-center gap-3 rounded-xl px-3 py-3 text-sm font-medium transition ${isActive ? "bg-emerald-50 text-emerald-800 ring-1 ring-emerald-100" : "text-slate-600 hover:bg-stone-100 hover:text-slate-900"}`}>
                <Icon className="h-4.5 w-4.5" />
                <span>{label}</span>
              </NavLink>
            ))}
          </nav>
          <div className="mt-auto rounded-2xl border border-stone-200 bg-stone-50 p-4">
            <div className="text-sm font-medium text-slate-900 truncate">{tenant?.business_name || "Your store"}</div>
            <div className="mt-1 text-xs text-slate-500 truncate">{user?.name} · {user?.role?.replace("_", " ")}</div>
            <button type="button" onClick={() => void signOut()} className="mt-3 inline-flex items-center gap-2 text-xs font-medium text-slate-600 hover:text-slate-900">
              <LogOut className="h-4 w-4" /> Sign out
            </button>
          </div>
        </aside>

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-20 border-b border-stone-200/80 bg-stone-50/90 backdrop-blur">
            <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-4 sm:px-6">
              <div className="flex items-center gap-3 md:hidden">
                <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-emerald-700 font-bold text-white">S</div>
                <div>
                  <div className="text-sm font-semibold text-slate-900">SIGMA</div>
                  <div className="text-[11px] text-slate-500 truncate max-w-[180px]">{tenant?.business_name}</div>
                </div>
              </div>
              <div className="hidden md:block">
                <div className="text-xs font-medium uppercase tracking-[0.18em] text-slate-400">Store workspace</div>
                <div className="text-sm font-semibold text-slate-800">{tenant?.business_name}</div>
              </div>
              <NavLink to="/scan" className="inline-flex items-center gap-2 rounded-xl bg-emerald-700 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-emerald-800">
                <ScanBarcode className="h-4 w-4" /> <span className="hidden sm:inline">Scan product</span><span className="sm:hidden">Scan</span>
              </NavLink>
            </div>
          </header>

          <main className="mx-auto flex w-full max-w-7xl flex-1 flex-col px-4 py-5 pb-24 sm:px-6 md:pb-8">
            <RouterOutlet />
          </main>
        </div>
      </div>

      <nav className="fixed inset-x-0 bottom-0 z-30 border-t border-stone-200 bg-white/95 px-2 py-2 backdrop-blur md:hidden">
        <div className="mx-auto grid max-w-lg grid-cols-5 gap-1">
          {NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end}
              className={({ isActive }) => `flex flex-col items-center gap-1 rounded-xl px-1 py-2 text-[10px] font-medium ${isActive ? "bg-emerald-50 text-emerald-800" : "text-slate-500"}`}>
              <Icon className="h-5 w-5" />
              <span className="truncate">{label === 'Stock Activity' ? 'Activity' : label === 'Scan Product' ? 'Scan' : label}</span>
            </NavLink>
          ))}
        </div>
      </nav>
    </div>
  );
}
