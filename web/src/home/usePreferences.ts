import { useCallback, useEffect, useState } from "react";
import { apiFetch, readErrorDetail } from "../api/client";
import type { PreferenceItem, Role, SavingSettings } from "../api/types";

export interface PreferencesState {
  status: "loading" | "ready" | "error" | "unavailable";
  items: PreferenceItem[];
  savingPaused: boolean;
  message: string | null;
}

export interface PreferencesActions {
  save: (key: string, value: number) => Promise<boolean>;
  setEnabled: (key: string, enabled: boolean) => Promise<boolean>;
  remove: (key: string) => Promise<boolean>;
  setPaused: (paused: boolean) => Promise<boolean>;
}

function failureMessage(status: number, payload: unknown): string {
  const detail = readErrorDetail(payload);
  if (detail) return detail.message;
  return status === 0 ? "Không kết nối được máy chủ." : `Lỗi ${status}. Thử lại sau.`;
}

/** The person's own preferences in this home. Guests never see the panel: the server refuses them
 *  and the state stays `unavailable`. Every change is re-read from the server, so the screen only
 *  shows what the server confirmed. */
export function usePreferences(homeId: string, role: Role, csrfToken: string): PreferencesState & PreferencesActions {
  const [state, setState] = useState<PreferencesState>({
    status: role === "guest" ? "unavailable" : "loading",
    items: [],
    savingPaused: false,
    message: null,
  });
  const [reloads, setReloads] = useState(0);
  const base = `/api/v1/homes/${homeId}/preferences`;

  useEffect(() => {
    if (role === "guest") return;
    const controller = new AbortController();
    const load = async () => {
      const [list, settings] = await Promise.all([
        apiFetch(base, { signal: controller.signal }),
        apiFetch(`${base}/settings`, { signal: controller.signal }),
      ]);
      if (controller.signal.aborted) return;
      if (list.status !== 200 || settings.status !== 200) {
        const failed = list.status !== 200 ? list : settings;
        setState((current) => ({ ...current, status: "error", message: failureMessage(failed.status, failed.payload) }));
        return;
      }
      setState({
        status: "ready",
        items: list.payload as PreferenceItem[],
        savingPaused: (settings.payload as SavingSettings).saving_paused,
        message: null,
      });
    };
    void load();
    return () => controller.abort();
  }, [base, role, reloads]);

  const reload = useCallback(() => setReloads((n) => n + 1), []);

  const run = useCallback(
    async (path: string, options: { method: "POST" | "PUT" | "DELETE"; body?: unknown }): Promise<boolean> => {
      const response = await apiFetch(`${base}${path}`, { ...options, csrfToken });
      if (response.status >= 200 && response.status < 300) {
        reload();
        return true;
      }
      setState((current) => ({ ...current, message: failureMessage(response.status, response.payload) }));
      return false;
    },
    [base, csrfToken, reload],
  );

  return {
    ...state,
    save: (key, value) => run(`/${key}`, { method: "PUT", body: { value, confirmed: true } }),
    setEnabled: (key, enabled) => run(`/${key}/${enabled ? "enable" : "disable"}`, { method: "POST" }),
    remove: (key) => run(`/${key}`, { method: "DELETE" }),
    setPaused: (paused) => run("/settings", { method: "PUT", body: { saving_paused: paused } }),
  };
}
