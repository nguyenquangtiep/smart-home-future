import { useEffect, useRef, useState } from "react";
import { apiFetch, readErrorDetail } from "../api/client";
import type {
  AssistantQuota,
  CommandRecord,
  OutstandingPlan,
  PlanResult,
  PlanStepResult,
  StoredPlan,
} from "../api/types";
import {
  latestRequestGate,
  quotaRefreshDelayMs,
  shouldReloadOnVisible,
} from "./assistantPlan";
import { buildHistory } from "./conversation";

const CLOCK_MS = 15_000;
const NETWORK_TEXT = "Không kết nối được máy chủ. Hãy thử lại.";
const UNKNOWN_RESULT_TEXT =
  "Chưa rõ kết quả vì mất kết nối. Mở Lịch sử để kiểm tra trước khi thử lại.";
const APPROVAL_UNKNOWN_TEXT =
  "Chưa rõ kế hoạch đã được xác nhận hay chưa vì mất kết nối. Chưa thực hiện lệnh nào.";
const WITHDRAW_FAILED_TEXT = "Chưa hủy được kế hoạch này. Kế hoạch vẫn chờ duyệt.";
const RESTORED_SUMMARY = "Kế hoạch đang chờ duyệt, được khôi phục từ máy chủ.";

export type PlanAction = "run" | "reject";

/** Why a planning request got no plan from the server (no PlanResult was returned). */
export type ReplyFailureKind = "quota_exceeded" | "quota_unavailable" | "too_large" | "rate_limited" | "error";

export interface ReplyFailure {
  kind: ReplyFailureKind;
  /** Seconds the server asked to wait (Retry-After), when it gave one. */
  retryAfterS: number | null;
}

export interface UserEntry {
  id: string;
  kind: "user";
  text: string;
}

/** One planning reply. ``stored`` is set once the server returned the stored plan record. */
export interface ReplyEntry {
  id: string;
  kind: "reply";
  result: PlanResult;
  stored: StoredPlan | null;
  /** Command records of executed steps, for verification evidence. Keyed by command id. */
  commands: Record<string, CommandRecord>;
  pending: PlanAction | null;
  error: string | null;
  /** Set when the planning request itself was refused or failed; null for a planner reply. */
  failure: ReplyFailure | null;
}

export type AssistantEntry = UserEntry | ReplyEntry;

export interface AssistantState {
  entries: AssistantEntry[];
  sending: boolean;
  /** Current time, refreshed periodically, so expiry is shown without a reload. */
  now: number;
  /** The caller's AI allowance, or null until loaded (or when it could not be read). */
  quota: AssistantQuota | null;
  /** After a quota refusal, sending stays disabled until this time (ms since epoch). */
  blockedUntil: number | null;
}

export interface RunOptions {
  /** The owner accepted the self-confirmation dialog for the plan's sensitive steps. */
  confirmSensitive: boolean;
  /** The person confirmed that this plan replaces another pending plan of theirs. The server
   *  checks the reference and withdraws the other plan in the same unit as this approval. */
  replacesPlanId?: string | null;
}

export interface AssistantActions {
  send: (text: string) => Promise<void>;
  /** "Xác nhận và thực hiện": approve the exact digest, then run only if that succeeded. */
  run: (entry: ReplyEntry, options?: RunOptions) => Promise<void>;
  reject: (entry: ReplyEntry) => Promise<void>;
  /** "Cuộc trò chuyện mới": withdraw the plans still waiting. The conversation is cleared only
   *  when every withdrawal is confirmed by the server; otherwise it stays, with the reason shown. */
  newConversation: () => Promise<void>;
  /** Reloads the caller's allowance, for example when the assistant tab is shown again. */
  refreshQuota: () => Promise<void>;
}

function failureText(status: number, payload: unknown): string {
  return readErrorDetail(payload)?.message ?? `Lỗi ${status}. Thử lại sau.`;
}

const FAILURE_BY_CODE: Record<string, ReplyFailureKind> = {
  AI_QUOTA_EXCEEDED: "quota_exceeded",
  AI_QUOTA_UNAVAILABLE: "quota_unavailable",
  AI_REQUEST_TOO_LARGE: "too_large",
  PLAN_RATE_LIMITED: "rate_limited",
};

/**
 * The structured context of the latest answered turn, as the server signed it. The server checks
 * the signature and re-grounds it; the client only echoes it. A new conversation has none.
 */
export function latestContext(entries: AssistantEntry[]): Pick<PlanResult, "context" | "context_token"> | null {
  for (const entry of [...entries].reverse()) {
    if (entry.kind !== "reply" || entry.failure !== null) continue;
    const { context, context_token } = entry.result;
    return context && context_token ? { context, context_token } : null;
  }
  return null;
}

/** The failure kind and retry delay of a refused planning request, from the server's answer. */
export function planFailure(payload: unknown): ReplyFailure {
  const code = readErrorDetail(payload)?.code;
  let retry: unknown = null;
  if (typeof payload === "object" && payload !== null && "detail" in payload) {
    const detail = payload.detail;
    if (typeof detail === "object" && detail !== null && "retry_after_s" in detail) retry = detail.retry_after_s;
  }
  return {
    kind: (code !== undefined && FAILURE_BY_CODE[code]) || "error",
    retryAfterS: typeof retry === "number" && retry > 0 ? retry : null,
  };
}

const LIVE_STATUSES: ReadonlySet<string> = new Set([
  "pending_approval",
  "approved",
  "awaiting_replacement",
]);

/** A plan of the conversation that the server still holds as live (waiting or approved, not run). */
export function isLive(entry: AssistantEntry): entry is ReplyEntry {
  if (entry.kind !== "reply" || entry.failure !== null || !entry.result.can_run || entry.result.digest === null) return false;
  return entry.stored === null || LIVE_STATUSES.has(entry.stored.status);
}

/** A live plan that the person can still withdraw: approval not given yet. */
export function isWithdrawable(entry: AssistantEntry): entry is ReplyEntry {
  return isLive(entry) && (entry.stored === null || entry.stored.status === "pending_approval");
}

/** The other live plans of a conversation, for the replacement choice on one card. */
export function outstandingPlans(entries: AssistantEntry[], exceptId: string): ReplyEntry[] {
  return entries.filter((entry): entry is ReplyEntry => isLive(entry) && entry.id !== exceptId);
}

/**
 * A card for a plan the server still holds, after a page reload. Built from the server's record
 * only: the conversation text is not stored, so the card shows the steps and the server status.
 */
export function restoredReply(item: OutstandingPlan): ReplyEntry {
  const { plan } = item;
  const needsOwner = plan.steps.some((step) => step.needs_confirmation);
  const result: PlanResult = {
    plan_id: plan.id,
    status: needsOwner ? "needs_confirmation" : "ready",
    summary: RESTORED_SUMMARY,
    steps: plan.steps.map((step) => ({
      device_id: step.device_id,
      device_name: step.device_name,
      capability: step.capability,
      value: step.value,
      why: "",
      outcome: step.needs_confirmation ? "require_confirmation" : "allow",
      policy_confirmation: step.policy_confirmation,
      reason_code: null,
      reason_message: null,
    })),
    questions: [],
    can_run: true,
    provider: null,
    model: null,
    latency_ms: 0,
    expires_at: plan.expires_at,
    digest: plan.digest,
    context: item.context,
    context_token: item.context_token,
  };
  return {
    id: crypto.randomUUID(),
    kind: "reply",
    result,
    stored: plan,
    commands: {},
    pending: null,
    error: null,
    failure: null,
  };
}

/** Conversation with the planner for one home. Turns are not persisted: after a reload only the
 *  plans the server still holds are restored, never the text of the conversation. */
export function useAssistant(homeId: string, csrfToken: string): AssistantState & AssistantActions {
  const [entries, setEntries] = useState<AssistantEntry[]>([]);
  const entriesRef = useRef<AssistantEntry[]>([]);
  entriesRef.current = entries;
  const [sending, setSending] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const [quota, setQuota] = useState<AssistantQuota | null>(null);
  const [blockedUntil, setBlockedUntil] = useState<number | null>(null);
  const sendingRef = useRef(false);
  // Bumped by "Cuộc trò chuyện mới": a reply that arrives for an older conversation is shown, not
  // discarded, so the person can still see the plan and decide on it.
  const generation = useRef(0);
  // Keys of actions already in flight. A second click on the same plan is ignored, not queued.
  const inFlight = useRef(new Set<string>());
  const base = `/api/v1/homes/${homeId}`;

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), CLOCK_MS);
    return () => clearInterval(timer);
  }, []);

  // Several loads can overlap (mount, after a send, on return to the tab). Only the newest one may
  // set the allowance, so an older, slower answer never shows a stale count.
  const quotaGate = useRef(latestRequestGate());
  const lastQuotaLoad = useRef(0);

  const loadQuota = async () => {
    const ticket = quotaGate.current.issue();
    lastQuotaLoad.current = Date.now();
    try {
      const { status, payload } = await apiFetch(`${base}/ai-quota`);
      if (quotaGate.current.isLatest(ticket)) setQuota(status === 200 ? (payload as AssistantQuota) : null);
    } catch {
      if (quotaGate.current.isLatest(ticket)) setQuota(null);
    }
  };

  useEffect(() => {
    // Another home's allowance is never shown while this home's loads.
    setQuota(null);
    void loadQuota();
    // Reload when the home changes; sending reloads it explicitly.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [homeId]);

  // One reload after the server's reset instant, so an open assistant never shows yesterday's daily
  // allowance. Re-armed for each loaded answer; a single timer at a time, so no polling.
  useEffect(() => {
    if (quota === null) return;
    const timer = setTimeout(() => void loadQuota(), quotaRefreshDelayMs(quota.resets_at, Date.now()));
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [quota]);

  // Returning to the visible tab reloads the allowance, unless it was loaded moments ago.
  useEffect(() => {
    if (typeof document === "undefined") return;
    const onVisible = () => {
      if (document.visibilityState === "visible" && shouldReloadOnVisible(lastQuotaLoad.current, Date.now())) {
        void loadQuota();
      }
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => document.removeEventListener("visibilitychange", onVisible);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [homeId]);

  // Restore the plans the server still holds (waiting or approved) after a reload.
  useEffect(() => {
    const restore = async () => {
      try {
        const { status, payload } = await apiFetch(`${base}/plans`);
        if (status !== 200 || !Array.isArray(payload)) return;
        const restored = (payload as OutstandingPlan[]).map(restoredReply);
        setEntries((current) => (current.length === 0 ? restored : current));
      } catch {
        // Nothing is restored: the conversation starts empty and the person can still plan.
      }
    };
    void restore();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [homeId]);

  // Re-enable sending as soon as the retry delay ends, not only at the next clock tick.
  useEffect(() => {
    if (blockedUntil === null) return;
    const wait = Math.max(blockedUntil - Date.now(), 0);
    const timer = setTimeout(() => {
      setBlockedUntil(null);
      void loadQuota();
    }, wait);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [blockedUntil]);

  const patchReply = (id: string, patch: Partial<Omit<ReplyEntry, "id" | "kind">>) => {
    setEntries((current) =>
      current.map((entry) => (entry.id === id && entry.kind === "reply" ? { ...entry, ...patch } : entry)),
    );
  };

  const guarded = async (key: string, task: () => Promise<void>) => {
    if (inFlight.current.has(key)) return;
    inFlight.current.add(key);
    try {
      await task();
    } finally {
      inFlight.current.delete(key);
    }
  };

  /** Reads the server's copy of the plan. Used after any failure so the screen shows the truth. */
  const refresh = async (entry: ReplyEntry): Promise<StoredPlan | null> => {
    try {
      const { status, payload } = await apiFetch(`${base}/plans/${entry.result.plan_id}`);
      if (status !== 200) return null;
      patchReply(entry.id, { stored: payload as StoredPlan });
      return payload as StoredPlan;
    } catch {
      // The screen keeps the error it already shows.
      return null;
    }
  };

  /** Reads the server's record of a plan by id, for a card that may not be in this conversation
   *  turn (a withdrawn or replaced plan). The card shows a status only after this read. */
  const refreshById = async (planId: string) => {
    try {
      const { status, payload } = await apiFetch(`${base}/plans/${planId}`);
      if (status !== 200) return;
      setEntries((current) =>
        current.map((entry) =>
          entry.kind === "reply" && entry.result.plan_id === planId ? { ...entry, stored: payload as StoredPlan } : entry,
        ),
      );
    } catch {
      // The card keeps the status it already has.
    }
  };

  const fail = async (entry: ReplyEntry, status: number, payload: unknown) => {
    patchReply(entry.id, { pending: null, error: failureText(status, payload) });
    await refresh(entry);
  };

  /** Withdraws one plan. True only when the server confirmed it; the card then shows its record. */
  const withdrawOne = async (entry: ReplyEntry): Promise<boolean> => {
    try {
      const { status, payload } = await apiFetch(`${base}/plans/${entry.result.plan_id}/reject`, {
        method: "POST",
        csrfToken,
      });
      if (status === 200) {
        patchReply(entry.id, { stored: payload as StoredPlan, error: null });
        return true;
      }
      patchReply(entry.id, { error: failureText(status, payload) });
      return false;
    } catch {
      patchReply(entry.id, { error: WITHDRAW_FAILED_TEXT });
      return false;
    }
  };

  const loadCommands = async (results: PlanStepResult[]): Promise<Record<string, CommandRecord>> => {
    const ids = results.flatMap((result) => (result.command_id ? [result.command_id] : []));
    const loaded = await Promise.all(
      ids.map(async (id) => {
        const { status, payload } = await apiFetch(`${base}/commands/${id}`);
        return status === 200 ? (payload as CommandRecord) : null;
      }),
    );
    const byId: Record<string, CommandRecord> = {};
    for (const record of loaded) if (record) byId[record.id] = record;
    return byId;
  };

  const reply = (result: PlanResult, failure: ReplyFailure | null = null): ReplyEntry => ({
    id: crypto.randomUUID(),
    kind: "reply",
    result,
    stored: null,
    commands: {},
    pending: null,
    error: null,
    failure,
  });

  /** A reply that carries no plan: the error or the planner's own message. Nothing was stored. */
  const unplannedReply = (summary: string, failure: ReplyFailure | null = null): ReplyEntry =>
    reply(
      {
        plan_id: "",
        status: "llm_unavailable",
        summary,
        steps: [],
        questions: [],
        can_run: false,
        provider: null,
        model: null,
        latency_ms: 0,
        expires_at: null,
        digest: null,
      },
      failure,
    );

  const send: AssistantActions["send"] = async (text) => {
    const message = text.trim();
    if (!message || sendingRef.current) return;
    if (blockedUntil !== null && Date.now() < blockedUntil) return;
    sendingRef.current = true;
    setSending(true);
    const userEntry: UserEntry = { id: crypto.randomUUID(), kind: "user", text: message };
    // The user's turn shows at once; the reply follows. The history is what came before it.
    const history = buildHistory(entriesRef.current);
    const context = latestContext(entriesRef.current);
    setEntries((current) => [...current, userEntry]);
    let answer: ReplyEntry;
    try {
      const { status, payload } = await apiFetch(`${base}/plans`, {
        method: "POST",
        body: { message, ...(history.length > 0 ? { history } : {}), ...(context ?? {}) },
        csrfToken,
      });
      if (status === 200) {
        answer = reply(payload as PlanResult);
      } else {
        const failure = planFailure(payload);
        if ((failure.kind === "quota_exceeded" || failure.kind === "rate_limited") && failure.retryAfterS !== null) {
          setBlockedUntil(Date.now() + failure.retryAfterS * 1000);
        }
        answer = unplannedReply(failureText(status, payload), failure);
      }
    } catch {
      answer = unplannedReply(NETWORK_TEXT, { kind: "error", retryAfterS: null });
    }
    void loadQuota();
    // A new plan never withdraws an older one: each plan is decided on its own card. A
    // cancellation withdraws only the plan the server linked to it, and the card shows that only
    // after the server's own record is read.
    setEntries((current) => [...current, answer]);
    const withdrawnId = answer.result.withdrawn_plan_id ?? null;
    if (withdrawnId !== null) void refreshById(withdrawnId);
    sendingRef.current = false;
    setSending(false);
  };

  const run: AssistantActions["run"] = (entry, options = { confirmSensitive: false, replacesPlanId: null }) =>
    guarded(`run:${entry.id}`, async () => {
      const digest = entry.result.digest;
      if (digest === null) return;
      patchReply(entry.id, { pending: "run", error: null });
      const replaces = options.replacesPlanId ?? null;

      // 1. Approve the exact stored plan (skipped when an earlier attempt already approved it).
      if (entry.stored?.status !== "approved") {
        try {
          // The digest is the one the backend returned for this exact plan. The server checks it.
          const { status, payload } = await apiFetch(`${base}/plans/${entry.result.plan_id}/approve`, {
            method: "POST",
            body: { digest, ...(replaces !== null ? { replaces_plan_id: replaces } : {}) },
            csrfToken,
          });
          if (status !== 200) {
            // Approval refused: nothing is executed, and the other plan is not withdrawn either.
            await fail(entry, status, payload);
            if (replaces !== null) void refreshById(replaces);
            return;
          }
          patchReply(entry.id, { stored: payload as StoredPlan });
          // The replaced plan is shown as withdrawn only after the server's record says so.
          if (replaces !== null) void refreshById(replaces);
        } catch {
          // Unknown outcome. Continue only if the server's own record says it is approved.
          const current = await refresh(entry);
          if (current?.status !== "approved") {
            patchReply(entry.id, { pending: null, error: current === null ? NETWORK_TEXT : APPROVAL_UNKNOWN_TEXT });
            return;
          }
        }
      }

      // 2. Run it once. A lost answer is never retried automatically.
      try {
        const { status, payload } = await apiFetch(`${base}/plans/${entry.result.plan_id}/execute`, {
          method: "POST",
          body: { confirm_sensitive: options.confirmSensitive },
          csrfToken,
        });
        if (status !== 200) {
          await fail(entry, status, payload);
          return;
        }
        const stored = payload as StoredPlan;
        const commands = await loadCommands(stored.results);
        patchReply(entry.id, { stored, commands, pending: null });
      } catch {
        // The run may have started on the server. Never report a result we did not receive.
        patchReply(entry.id, { pending: null, error: UNKNOWN_RESULT_TEXT });
        await refresh(entry);
      }
    });

  const reject: AssistantActions["reject"] = (entry) =>
    guarded(`reject:${entry.id}`, async () => {
      patchReply(entry.id, { pending: "reject", error: null });
      try {
        const { status, payload } = await apiFetch(`${base}/plans/${entry.result.plan_id}/reject`, {
          method: "POST",
          csrfToken,
        });
        if (status === 200) patchReply(entry.id, { stored: payload as StoredPlan, pending: null });
        else await fail(entry, status, payload);
      } catch {
        patchReply(entry.id, { pending: null, error: NETWORK_TEXT });
        await refresh(entry);
      }
    });

  const newConversation: AssistantActions["newConversation"] = async () => {
    generation.current += 1;
    const waiting = entriesRef.current.filter(isWithdrawable);
    const outcomes = await Promise.all(waiting.map((entry) => withdrawOne(entry)));
    if (outcomes.every(Boolean)) {
      setEntries([]);
    }
    // Otherwise the conversation stays: each plan that could not be withdrawn shows the reason on
    // its card and is still waiting for the person.
  };

  const refreshQuota = () => loadQuota();

  return { entries, sending, now, quota, blockedUntil, send, run, reject, newConversation, refreshQuota };
}
