import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { ApiError, apiRequest } from "../api/client";
import type { DemoOptionsResponse, DemoRole, SessionResponse } from "../api/types";

type SessionState =
  | { status: "loading" }
  | { status: "anonymous"; notice: string | null }
  | { status: "authenticated"; session: SessionResponse };

interface SessionContextValue {
  state: SessionState;
  /** Demo roles the server offers right now; empty when demo sign-in is off. */
  demoRoles: DemoRole[];
  login: (email: string, password: string) => Promise<void>;
  /** Sign in as a synthetic demo account, or switch to it from an existing demo session. */
  demoLogin: (role: DemoRole) => Promise<void>;
  logout: () => Promise<void>;
  /** Forget the session locally after the server closed it (for example a 401 or a 4401 close). */
  expire: (notice: string) => void;
}

const SessionContext = createContext<SessionContextValue | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<SessionState>({ status: "loading" });
  const [demoRoles, setDemoRoles] = useState<DemoRole[]>([]);

  useEffect(() => {
    let active = true;
    // The options route is public and returns role names only; a failure just hides the demo.
    apiRequest<DemoOptionsResponse>("/api/v1/auth/demo-options")
      .then((options) => {
        if (active) setDemoRoles(options.roles);
      })
      .catch(() => {
        if (active) setDemoRoles([]);
      });
    apiRequest<SessionResponse>("/api/v1/auth/session")
      .then((session) => {
        if (active) setState({ status: "authenticated", session });
      })
      .catch((error: unknown) => {
        if (!active) return;
        const notice = error instanceof ApiError && error.status !== 401 ? error.message : null;
        setState({ status: "anonymous", notice });
      });
    return () => {
      active = false;
    };
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const session = await apiRequest<SessionResponse>("/api/v1/auth/login", {
      method: "POST",
      body: { email, password },
    });
    setState({ status: "authenticated", session });
  }, []);

  // The server revokes the previous session on every switch; the new session replaces the old one
  // here, and the app remounts its data layer because the CSRF token changes with the session.
  const demoLogin = useCallback(
    async (role: DemoRole) => {
      const csrfToken = state.status === "authenticated" ? state.session.csrf_token : null;
      const session = await apiRequest<SessionResponse>("/api/v1/auth/demo-login", {
        method: "POST",
        body: { role },
        csrfToken,
      });
      setState({ status: "authenticated", session });
    },
    [state],
  );

  // Only an authenticated session can expire. A stream close that arrives after an intentional
  // logout must not put a stale "session ended" notice on the login screen.
  const expire = useCallback((notice: string) => {
    setState((current) => (current.status === "authenticated" ? { status: "anonymous", notice } : current));
  }, []);

  const logout = useCallback(async () => {
    const csrfToken = state.status === "authenticated" ? state.session.csrf_token : null;
    try {
      await apiRequest<void>("/api/v1/auth/logout", { method: "POST", csrfToken });
    } finally {
      setState({ status: "anonymous", notice: null });
    }
  }, [state]);

  const value = useMemo(
    () => ({ state, demoRoles, login, demoLogin, logout, expire }),
    [state, demoRoles, login, demoLogin, logout, expire],
  );
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionContextValue {
  const value = useContext(SessionContext);
  if (value === null) throw new Error("useSession must be used inside SessionProvider");
  return value;
}
