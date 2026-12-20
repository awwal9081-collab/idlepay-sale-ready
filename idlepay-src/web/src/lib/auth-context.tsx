"use client";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { auth, type LoginResult } from "./api";
import { mockEarnings } from "./earnings";
import { setAccessToken } from "./session";

type Status = "loading" | "anon" | "authed";
type Ctx = {
  status: Status;
  email: string | null;
  role: string | null;
  login: (email: string, password: string, totp?: string) => Promise<LoginResult>;
  logout: () => Promise<void>;
};
const AuthCtx = createContext<Ctx | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status>("loading");
  const [email, setEmail] = useState<string | null>(null);
  const [role, setRole] = useState<string | null>(null);

  const adopt = useCallback(async (accessToken: string) => {
    setAccessToken(accessToken); // in memory only; never written to storage
    try {
      const me = await auth.me(accessToken);
      setEmail(me.email);
      setRole(me.role);
      setStatus("authed");
      return true;
    } catch {
      // A token is not an authenticated session until the backend confirms
      // that it still belongs to an active account.
      setAccessToken(null);
      setEmail(null);
      setRole(null);
      setStatus("anon");
      return false;
    }
  }, []);

  useEffect(() => {
    let alive = true;
    auth.refresh().then((t) => alive && adopt(t)).catch(() => alive && setStatus("anon"));
    return () => { alive = false; };
  }, [adopt]);

  const login = useCallback(async (e: string, p: string, totp?: string) => {
    const result = await auth.login(e, p, totp);
    if (result.access_token && !(await adopt(result.access_token))) {
      throw new Error("Your session could not be validated. Please try again.");
    }
    return result;
  }, [adopt]);

  const logout = useCallback(async () => {
    try { await auth.logout(); } catch { /* clear local state regardless */ }
    setAccessToken(null);
    mockEarnings.reset(); // demo data must not carry over to the next account
    setEmail(null);
    setRole(null);
    setStatus("anon");
  }, []);

  const value = useMemo(() => ({ status, email, role, login, logout }), [status, email, role, login, logout]);
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthCtx);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
