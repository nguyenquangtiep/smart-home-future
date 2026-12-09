import { useEffect, useRef, useState } from "react";
import { apiFetch, readErrorDetail } from "../api/client";
import type { CommandRecord, PlanResult, PlanStepResult, StoredPlan } from "../api/types";

const CLOCK_MS = 15_000;
const NETWORK_TEXT = "Không kết nối được máy chủ. Hãy thử lại.";
const UNKNOWN_RESULT_TEXT =
  "Chưa rõ kết quả vì mất kết nối. Mở Lịch sử để kiểm tra trước khi thử lại.";

export type PlanAction = "approve" | "reject" | "execute";

export interface UserEntry {
  id: string;
  kind: "user";
  text: string;
}

/** One planning reply. ``stored`` is set once the plan is saved for approval. */
export interface ReplyEntry {
  id: string;
  kind: "reply";
  result: PlanResult;
  stored: StoredPlan | null;
  /** Command records of executed steps, for verification evidence. Keyed by command id. */
  commands: Record<string, CommandRecord>;
  pending: PlanAction | null;
  error: string | null;
}

export type AssistantEntry = UserEntry | ReplyEntry;

export interface AssistantState {
  entries: AssistantEntry[];
  sending: boolean;
  /** Current time, refreshed periodically, so expiry is shown without a reload. */
  now: number;
}

export interface AssistantActions {
  send: (text: string) => Promise<void>;
  approve: (entry: ReplyEntry) => Promise<void>;
  reject: (entry: ReplyEntry) => Promise<void>;
  execute: (entry: ReplyEntry) => Promise<void>;
}

function failureText(status: number, payload: unknown): string {
  return readErrorDetail(payload)?.message ?? `Lỗi ${status}. Thử lại sau.`;
}

/** Conversation with the planner for one home. Nothing is persisted: a reload starts a new one. */
export function useAssistant(homeId: string, csrfToken: string): AssistantState & AssistantActions {
  const [entries, setEntries] = useState<AssistantEntry[]>([]);
  const [sending, setSending] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const sendingRef = useRef(false);
  // Keys of actions already in flight. A second click on the same plan is ignored, not queued.
  const inFlight = useRef(new Set<string>());
  const base = `/api/v1/homes/${homeId}`;

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), CLOCK_MS);
    return () => clearInterval(timer);
  }, []);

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
  const refresh = async (entry: ReplyEntry): Promise<void> => {
    try {
      const { status, payload } = await apiFetch(`${base}/plans/${entry.result.plan_id}`);
      if (status === 200) patchReply(entry.id, { stored: payload as StoredPlan });
    } catch {
      // The screen keeps the error it already shows.
    }
  };

  const fail = async (entry: ReplyEntry, status: number, payload: unknown) => {
    patchReply(entry.id, { pending: null, error: failureText(status, payload) });
    await refresh(entry);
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

  /** A reply that carries no plan: the error or the planner's own message. Nothing was stored. */
  const unplannedReply = (summary: string): ReplyEntry => ({
    id: crypto.randomUUID(),
    kind: "reply",
    result: {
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
    stored: null,
    commands: {},
    pending: null,
    error: null,
  });

  const send: AssistantActions["send"] = async (text) => {
    const message = text.trim();
    if (!message || sendingRef.current) return;
    sendingRef.current = true;
    setSending(true);
    const userEntry: UserEntry = { id: crypto.randomUUID(), kind: "user", text: message };
    let reply: ReplyEntry;
    try {
      const { status, payload } = await apiFetch(`${base}/plans`, {
        method: "POST",
        body: { message },
        csrfToken,
      });
      reply =
        status === 200
          ? { id: crypto.randomUUID(), kind: "reply", result: payload as PlanResult, stored: null, commands: {}, pending: null, error: null }
          : unplannedReply(failureText(status, payload));
    } catch {
      reply = unplannedReply(NETWORK_TEXT);
    }
    setEntries((current) => [...current, userEntry, reply]);
    sendingRef.current = false;
    setSending(false);
  };

  const approve: AssistantActions["approve"] = (entry) =>
    guarded(`approve:${entry.id}`, async () => {
      const digest = entry.result.digest;
      if (digest === null) return;
      patchReply(entry.id, { pending: "approve", error: null });
      try {
        // The digest is the one the backend returned for this exact plan. The server checks it.
        const { status, payload } = await apiFetch(`${base}/plans/${entry.result.plan_id}/approve`, {
          method: "POST",
          body: { digest },
          csrfToken,
        });
        if (status === 200) patchReply(entry.id, { stored: payload as StoredPlan, pending: null });
        else await fail(entry, status, payload);
      } catch {
        patchReply(entry.id, { pending: null, error: NETWORK_TEXT });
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

  const execute: AssistantActions["execute"] = (entry) =>
    guarded(`execute:${entry.id}`, async () => {
      patchReply(entry.id, { pending: "execute", error: null });
      try {
        const { status, payload } = await apiFetch(`${base}/plans/${entry.result.plan_id}/execute`, {
          method: "POST",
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

  return { entries, sending, now, send, approve, reject, execute };
}

