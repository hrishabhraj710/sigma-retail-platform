import React from "react";
import { NavLink, Outlet as RouterOutlet } from "react-router-dom";
import {
  Activity,
  BarChart3,
  Bot,
  Building2,
  ClipboardCheck,
  Database,
  GitMerge,
  History,
  LayoutDashboard,
  LogOut,
  Package,
  PieChart,
  Settings,
  ShoppingBag,
  Truck,
  Zap,
} from "lucide-react";
import { useAuth } from "@/hooks/useAuth";

const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/intelligence", label: "Intelligence", icon: Activity },
  { to: "/bi", label: "Business Intelligence", icon: PieChart },
  { to: "/copilot", label: "AI Copilot", icon: Bot },
  { to: "/analytics", label: "Analytics & Forecasts", icon: BarChart3 },
  { to: "/replenishment", label: "Replenishment", icon: ClipboardCheck },
  { to: "/automation", label: "Automation", icon: Zap },
  { to: "/procurement", label: "Procurement", icon: ShoppingBag },
  { to: "/suppliers", label: "Suppliers", icon: Truck },
  { to: "/sku-matching", label: "SKU Matching", icon: GitMerge },
  { to: "/outlets", label: "Outlets", icon: Building2 },
  { to: "/products", label: "Products", icon: Package },
  { to: "/data-centre", label: "Data Centre", icon: Database },
  { to: "/import-history", label: "Import History", icon: History },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function AppShell() {
  const { user, tenant, signOut } = useAuth();

  return (
    <div className="flex min-h-screen bg-slate-50">
      <aside className="flex w-64 flex-col bg-sidebar text-slate-200">
        <div className="flex items-center gap-3 border-b border-slate-800 px-5 py-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-600 font-bold text-white">
            Σ
          </div>
          <div>
            <div className="text-sm font-semibold tracking-wide text-white">SIGMA</div>
            <div className="text-xs text-slate-400">Retail Intelligence</div>
          </div>
        </div>

        <nav className="flex-1 space-y-1 px-3 py-4">
          {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-brand-800 text-white"
                    : "text-slate-300 hover:bg-slate-800 hover:text-white"
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-slate-800 p-4">
          <div className="mb-3 text-xs">
            <div className="font-medium text-white truncate">{tenant?.business_name}</div>
            <div className="text-slate-400 truncate">
              {user?.name} ({user?.role.replace("_", " ")})
            </div>
          </div>
          <button
            type="button"
            onClick={() => void signOut()}
            className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-slate-300 hover:bg-slate-800 hover:text-white"
          >
            <LogOut className="h-4 w-4" />
            Sign out
          </button>
        </div>
      </aside>

      <div className="flex flex-1 flex-col min-w-0">
        <header className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-3.5">
          <div>
            <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
              Workspace
            </span>
            <h1 className="text-sm font-semibold text-slate-800">{tenant?.business_name}</h1>
          </div>
          <div className="text-xs text-slate-500">
            SIGMA Retail Operations Intelligence
          </div>
        </header>

        <main className="flex-1 p-6">
          <RouterOutlet />
        </main>
      </div>
    </div>
  );
}
