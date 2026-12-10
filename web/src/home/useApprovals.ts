import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApiError, apiRequest } from "../api/client";
import type { PendingApproval, PendingApprovals, Role } from "../api/types";
import { useHome } from "./HomeProvider";

/** Fallback refresh when no realtime event arrives (expiry happens on the server's clock). */
const REFRESH_MS = 30_000;
const CLOCK_MS = 5_000;

export type ApprovalsState =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; items: PendingApproval[] };

export interface ApprovalsValue {
  state: ApprovalsState;
  /** Requests still actionable now: loaded, and not past their expiry on this clock. */
  actionable: PendingApproval[];
  /** Command ids whose decision is in flight. */
  deciding: ReadonlySet<string>;
  notice: string | null;
  reload: () => void;
  decide: (item: PendingApproval, approve: boolean) => Promise<void>;
}

/** Only requests that can still be decided: expired ones are dropped even before a refresh. */
export function actionableApprovals(items: PendingApproval[], nowMs: number): PendingApproval[] {
  return items.filter(
    (item) => item.command.status === "awaiting_confirmation" && (item.expires_at === null || Date.parse(item.expires_at) > nowMs),
  );
}

/** Message for a refused decision: concurrent decisions and expiry are expected, not errors. */
export function decisionErrorText(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 409) return "Yêu cầu này đã được xử lý hoặc đã hết hạn. Danh sách đã được cập nhật.";
    if (error.status === 403) return "Bạn không còn quyền phê duyệt yêu cầu này.";
    if (error.status === 404) return "Không tìm thấy yêu cầu này nữa.";
    return error.message;
  }
  return "Chưa rõ kết quả vì mất kết nối. Danh sách sẽ được tải lại; không gửi lại lệnh tự động.";
}

/**
 * Pending owner confirmations of the current home (owner only; the server enforces it too).
 * Refreshed when a realtime command update arrives, periodically as a fallback, and after each
 * decision. Deciding reuses the existing confirmation endpoint and lifecycle.
 */
export function useApprovals(role: Role): ApprovalsValue {
  const { home, commands, confirmCommand } = useHome();
  const enabled = role === "owner";
  const [state, setState] = useState<ApprovalsState>({ status: enabled ? "loading" : "idle" });
  const [deciding, setDeciding] = useState<ReadonlySet<string>>(new Set());
  const [notice, setNotice] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const [reloads, setReloads] = useState(0);
  const decidingRef = useRef(new Set<string>());

  // Any change to a command's status in this home (live stream or polling) triggers a refresh.
  const signature = useMemo(() => commands.map((c) => `${c.id}:${c.status}`).join("|"), [commands]);

  useEffect(() => {
    if (!enabled) return;
    let active = true;
    apiRequest<PendingApprovals>(`/api/v1/homes/${home.id}/approvals`)
      .then((response) => {
        if (active) setState({ status: "ready", items: response.items });
      })
      .catch((error: unknown) => {
        if (!active) return;
        setState((current) =>
          current.status === "ready"
            ? current // keep showing the last list; the next refresh may succeed
            : { status: "error", message: error instanceof Error ? error.message : "Không tải được yêu cầu phê duyệt." },
        );
      });
    return () => {
      active = false;
    };
  }, [enabled, home.id, signature, reloads]);

  useEffect(() => {
    if (!enabled) return;
    const refresh = setInterval(() => setReloads((n) => n + 1), REFRESH_MS);
    const clock = setInterval(() => setNow(Date.now()), CLOCK_MS);
    return () => {
      clearInterval(refresh);
      clearInterval(clock);
    };
  }, [enabled]);

  const reload = useCallback(() => setReloads((n) => n + 1), []);

  const decide = useCallback(
    async (item: PendingApproval, approve: boolean) => {
      const id = item.command.id;
      if (decidingRef.current.has(id)) return; // a second click is ignored, never queued
      decidingRef.current.add(id);
      setDeciding(new Set(decidingRef.current));
      setNotice(null);
      try {
        await confirmCommand(id, approve);
        setNotice(approve ? `Đã phê duyệt: ${item.device_name}. Lệnh đang được thực hiện.` : `Đã từ chối: ${item.device_name}.`);
      } catch (error) {
        setNotice(decisionErrorText(error));
      } finally {
        decidingRef.current.delete(id);
        setDeciding(new Set(decidingRef.current));
        reload();
      }
    },
    [confirmCommand, reload],
  );

  const actionable = state.status === "ready" ? actionableApprovals(state.items, now) : [];
  return { state, actionable, deciding, notice, reload, decide };
}
