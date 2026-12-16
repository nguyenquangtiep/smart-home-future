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
  /** Role a demo switch is currently moving to. While set, the previous role's screen must not stay visible. */
  switchingTo: DemoRole | null;
  /** Message from the last failed demo switch, shown after the session has been re-read from the server. */
  switchError: string | null;
  login: (email: string, password: string) => Promise<void>;
  /** Sign in as a synthetic demo account, or switch to it from an existing demo session. */
  demoLogin: (role: DemoRole) => Promise<void>;
  logout: () => Promise<void>;
  /** Forget the session locally after the server closed it (for example a 401 or a 4401 close). */
  expire: (notice: string) => void;
}

const SWITCH_FAILED_MESSAGE = "Không đổi được vai trò. Hãy thử lại.";
const SESSION_ENDED_MESSAGE = "Phiên đã kết thúc. Hãy đăng nhập lại.";

/**
 * The state to show after a failed demo switch. The server may already have revoked the previous session, so the
 * session is read again: a valid session keeps the person signed in, and a rejected one returns to the login screen
 * instead of leaving the old role's data on screen.
 */
export function settleAfterFailedSwitch(
  readSession: () => Promise<SessionResponse>,
): Promise<{ state: SessionState; switchError: string | null }> {
  return readSession().then(
    (session) => ({ state: { status: "authenticated", session }, switchError: SWITCH_FAILED_MESSAGE }),
    (error: unknown) => {
      if (error instanceof ApiError && error.status === 401) {
        return { state: { status: "anonymous", notice: SESSION_ENDED_MESSAGE }, switchError: null };
      }
      const notice = error instanceof ApiError ? error.message : SWITCH_FAILED_MESSAGE;
      return { state: { status: "anonymous", notice }, switchError: null };
    },
  );
}

const SessionContext = createContext<SessionContextValue | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<SessionState>({ status: "loading" });
  const [demoRoles, setDemoRoles] = useState<DemoRole[]>([]);
  const [switchingTo, setSwitchingTo] = useState<DemoRole | null>(null);
  const [switchError, setSwitchError] = useState<string | null>(null);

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
  // While the request is pending the app shows a neutral placeholder (see Root), so no control or page of the
  // previous role stays rendered. A failure re-reads the session before the error is shown.
  const demoLogin = useCallback(
    async (role: DemoRole) => {
      const csrfToken = state.status === "authenticated" ? state.session.csrf_token : null;
      setSwitchError(null);
      setSwitchingTo(role);
      try {
        const session = await apiRequest<SessionResponse>("/api/v1/auth/demo-login", {
          method: "POST",
          body: { role },
          csrfToken,
        });
        setState({ status: "authenticated", session });
      } catch {
        const settled = await settleAfterFailedSwitch(() => apiRequest<SessionResponse>("/api/v1/auth/session"));
        setState(settled.state);
        setSwitchError(settled.switchError);
      } finally {
        setSwitchingTo(null);
      }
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
    () => ({ state, demoRoles, switchingTo, switchError, login, demoLogin, logout, expire }),
    [state, demoRoles, switchingTo, switchError, login, demoLogin, logout, expire],
  );
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionContextValue {
  const value = useContext(SessionContext);
  if (value === null) throw new Error("useSession must be used inside SessionProvider");
  return value;
}
