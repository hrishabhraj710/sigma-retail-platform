import React, { createContext, useContext, useEffect, useState } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { api, getStoredToken, setStoredToken } from "@/services/api";
import type { Tenant, User } from "@/types";

interface AuthContextValue {
  user: User | null;
  tenant: Tenant | null;
  isLoading: boolean;
  setSession: (token: string, user: User, tenant: Tenant) => void;
  refreshMe: () => Promise<void>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [tenant, setTenant] = useState<Tenant | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(Boolean(getStoredToken()));

  const refreshMe = async () => {
    try {
      const data = await api.getMe();
      setUser(data.user);
      setTenant(data.tenant);
    } catch {
      setStoredToken(null);
      setUser(null);
      setTenant(null);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    if (getStoredToken()) {
      void refreshMe();
    } else {
      setIsLoading(false);
    }
  }, []);

  const setSession = (token: string, u: User, t: Tenant) => {
    setStoredToken(token);
    setUser(u);
    setTenant(t);
  };

  const signOut = async () => {
    try {
      await api.signOut();
    } catch {
      // ignore signout error
    }
    setStoredToken(null);
    setUser(null);
    setTenant(null);
  };

  return (
    <AuthContext.Provider value={{ user, tenant, isLoading, setSession, refreshMe, signOut }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

export function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { user, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-500">
        Loading SIGMA workspace...
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/signin" state={{ from: location }} replace />;
  }

  return <>{children}</>;
}
