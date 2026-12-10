import { useEffect, useRef, useState } from "react";
import { apiFetch, readErrorDetail } from "../api/client";
import type { AssistantQuota, CommandRecord, PlanResult, PlanStepResult, StoredPlan } from "../api/types";
import { buildHistory } from "./conversation";

const CLOCK_MS = 15_000;
const NETWORK_TEXT = "Không kết nối được máy chủ. Hãy thử lại.";
const UNKNOWN_RESULT_TEXT =
  "Chưa rõ kết quả vì mất kết nối. Mở Lịch sử để kiểm tra trước khi thử lại.";
const APPROVAL_UNKNOWN_TEXT =
  "Chưa rõ kế hoạch đã được xác nhận hay chưa vì mất kết nối. Chưa thực hiện lệnh nào.";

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
  /** A later turn replaced this plan (a correction, a new plan or a cancellation). It can no
   *  longer be run: an old plan is never executed implicitly. */
  superseded: boolean;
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
}

export interface AssistantActions {
  send: (text: string) => Promise<void>;
  /** "Xác nhận và thực hiện": approve the exact digest, then run only if that succeeded. */
  run: (entry: ReplyEntry, options?: RunOptions) => Promise<void>;
  reject: (entry: ReplyEntry) => Promise<void>;
  /** "Cuộc trò chuyện mới": withdraw plans still waiting and forget every turn. */
  newConversation: () => void;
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

/** A plan of the conversation that still waits for the person and could be withdrawn. */
export function isWithdrawable(entry: AssistantEntry): entry is ReplyEntry {
  if (entry.kind !== "reply" || entry.superseded || !entry.result.can_run || entry.result.digest === null) return false;
  return entry.stored === null || entry.stored.status === "pending_approval";
}

/** Marks earlier live plans as superseded when a new plan or a cancellation arrives. */
export function supersede(entries: AssistantEntry[]): { entries: AssistantEntry[]; withdrawn: ReplyEntry[] } {
  const withdrawn: ReplyEntry[] = [];
  const next = entries.map((entry) => {
    if (entry.kind !== "reply" || entry.superseded || !entry.result.can_run) return entry;
    const live = entry.stored === null || entry.stored.status === "pending_approval" || entry.stored.status === "approved";
    if (!live) return entry;
    if (isWithdrawable(entry)) withdrawn.push(entry);
    return { ...entry, superseded: true };
  });
  return { entries: next, withdrawn };
}

/** Conversation with the planner for one home. Nothing is persisted: a reload starts a new one. */
export function useAssistant(homeId: string, csrfToken: string): AssistantState & AssistantActions {
  const [entries, setEntries] = useState<AssistantEntry[]>([]);
  const entriesRef = useRef<AssistantEntry[]>([]);
  entriesRef.current = entries;
  const [sending, setSending] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const [quota, setQuota] = useState<AssistantQuota | null>(null);
  const [blockedUntil, setBlockedUntil] = useState<number | null>(null);
  const sendingRef = useRef(false);
  // Bumped by "Cuộc trò chuyện mới": a reply that arrives for an older conversation is dropped.
  const generation = useRef(0);
  // Keys of actions already in flight. A second click on the same plan is ignored, not queued.
  const inFlight = useRef(new Set<string>());
  const base = `/api/v1/homes/${homeId}`;

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), CLOCK_MS);
    return () => clearInterval(timer);
  }, []);

  const loadQuota = async () => {
    try {
      const { status, payload } = await apiFetch(`${base}/ai-quota`);
      setQuota(status === 200 ? (payload as AssistantQuota) : null);
    } catch {
      setQuota(null);
    }
  };

  useEffect(() => {
    void loadQuota();
    // Reload only when the home changes; sending reloads it explicitly.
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

  const fail = async (entry: ReplyEntry, status: number, payload: unknown) => {
    patchReply(entry.id, { pending: null, error: failureText(status, payload) });
    await refresh(entry);
  };

  /** Best effort: a superseded plan still waiting for approval is withdrawn on the server too. */
  const withdraw = (plans: ReplyEntry[]) => {
    for (const plan of plans) {
      void apiFetch(`${base}/plans/${plan.result.plan_id}/reject`, { method: "POST", csrfToken }).catch(() => undefined);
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
    superseded: false,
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
    const startedIn = generation.current;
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
    if (generation.current !== startedIn) {
      // The person started a new conversation meanwhile: drop the reply, withdraw its plan.
      if (isWithdrawable(answer)) withdraw([answer]);
    } else {
      const replaces = answer.result.can_run || answer.result.cancelled === true;
      if (replaces) {
        // Side effects stay outside the state updater (it may run twice in development).
        const { entries: next, withdrawn } = supersede(entriesRef.current);
        withdraw(withdrawn);
        setEntries([...next, answer]);
      } else {
        setEntries((current) => [...current, answer]);
      }
    }
    sendingRef.current = false;
    setSending(false);
  };

  const run: AssistantActions["run"] = (entry, options = { confirmSensitive: false }) =>
    guarded(`run:${entry.id}`, async () => {
      if (entry.superseded) return;
      const digest = entry.result.digest;
      if (digest === null) return;
      patchReply(entry.id, { pending: "run", error: null });

      // 1. Approve the exact stored plan (skipped when an earlier attempt already approved it).
      if (entry.stored?.status !== "approved") {
        try {
          // The digest is the one the backend returned for this exact plan. The server checks it.
          const { status, payload } = await apiFetch(`${base}/plans/${entry.result.plan_id}/approve`, {
            method: "POST",
            body: { digest },
            csrfToken,
          });
          if (status !== 200) {
            // Approval refused: nothing is executed.
            await fail(entry, status, payload);
            return;
          }
          patchReply(entry.id, { stored: payload as StoredPlan });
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

  const newConversation: AssistantActions["newConversation"] = () => {
    generation.current += 1;
    withdraw(entriesRef.current.filter(isWithdrawable));
    setEntries([]);
  };

  return { entries, sending, now, quota, blockedUntil, send, run, reject, newConversation };
}
