import { useEffect, useState } from "react";
import { apiRequest, ApiError } from "../api/client";
import type { CommandHistoryPage } from "../api/types";

export type CommandHistoryState =
  | { status: "loading"; previous: CommandHistoryPage | null }
  | { status: "error"; message: string }
  | { status: "ready"; page: CommandHistoryPage };

/**
 * Loads one page of the persisted command history from the server. A request that is superseded
 * (filters changed, or the page unmounted) is aborted, so a slow old response never overwrites a
 * newer one. ``reloadKey`` changes force a fresh request with the same filters. While ``enabled``
 * is false (for example an incomplete custom date range) nothing is requested and the last state
 * stays on screen.
 */
export function useCommandHistory(
  homeId: string,
  params: URLSearchParams,
  reloadKey: string,
  enabled: boolean,
): CommandHistoryState {
  const query = params.toString();
  const [state, setState] = useState<CommandHistoryState>({ status: "loading", previous: null });

  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    setState((current) => ({ status: "loading", previous: previousOf(current) }));
    apiRequest<CommandHistoryPage>(`/api/v1/homes/${homeId}/command-history?${query}`, {
      signal: controller.signal,
    })
      .then((page) => {
        if (!controller.signal.aborted) setState({ status: "ready", page });
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setState({ status: "error", message: messageFor(error) });
      });
    return () => controller.abort();
  }, [homeId, query, reloadKey, enabled]);

  return state;
}

function previousOf(state: CommandHistoryState): CommandHistoryPage | null {
  if (state.status === "ready") return state.page;
  return state.status === "loading" ? state.previous : null;
}

function messageFor(error: unknown): string {
  if (error instanceof ApiError && error.status === 403) {
    return "Tài khoản này không xem được lịch sử lệnh của nhà.";
  }
  if (error instanceof ApiError && error.status === 422) {
    return "Bộ lọc chưa hợp lệ. Hãy kiểm tra lại khoảng ngày.";
  }
  return "Không tải được lịch sử lệnh. Hãy thử lại.";
}

/** Returns ``value`` once it has stopped changing for ``delayMs`` (used for the search box). */
export function useDebouncedValue<T>(value: T, delayMs: number): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), delayMs);
    return () => window.clearTimeout(timer);
  }, [value, delayMs]);
  return debounced;
}
