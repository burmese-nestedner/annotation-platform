import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import * as authApi from "@/api/auth";
import { tokenStore } from "@/api/client";

type Status = "loading" | "signed-in" | "signed-out";

interface AuthState {
  user: authApi.AuthUser | null;
  status: Status;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (name: string, email: string, password: string) => Promise<void>;
  signOut: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<authApi.AuthUser | null>(null);
  const [status, setStatus] = useState<Status>(tokenStore.get() ? "loading" : "signed-out");

  // a saved token is checked once on load; an expired/invalid one signs the user out
  useEffect(() => {
    if (!tokenStore.get()) return;
    let cancelled = false;
    authApi
      .me()
      .then((u) => {
        if (cancelled) return;
        setUser(u);
        setStatus("signed-in");
      })
      .catch(() => {
        if (cancelled) return;
        tokenStore.set(null);
        setStatus("signed-out");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const accept = useCallback((res: { accessToken: string; user: authApi.AuthUser }) => {
    tokenStore.set(res.accessToken);
    setUser(res.user);
    setStatus("signed-in");
  }, []);

  const value = useMemo<AuthState>(
    () => ({
      user,
      status,
      signIn: async (email, password) => accept(await authApi.login(email, password)),
      signUp: async (name, email, password) => accept(await authApi.register(name, email, password)),
      signOut: () => {
        tokenStore.set(null);
        setUser(null);
        setStatus("signed-out");
      },
    }),
    [user, status, accept],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

/** Sends signed-out visitors to /login and brings them back after signing in. */
export function RequireAuth({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  const location = useLocation();
  if (status === "loading") return null;
  if (status === "signed-out") return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  return <>{children}</>;
}
