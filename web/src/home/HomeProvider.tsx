import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { ApiError, apiFetch, apiRequest } from "../api/client";
import type { AlertSummary, CapabilityKind, CommandRecord, CommandValue, DeviceView, HomeResponse, HomeSummary, Role } from "../api/types";
import {
  applyMessage,
  connectionLost,
  connectionOpened,
  createStreamCache,
  type StreamCache,
  type StreamState,
} from "../realtime/streamCache";
import {
  TRACK_ATTEMPT_LIMIT,
  fromRecord,
  fromSummary,
  isRetryableTrackError,
  isTerminal,
  pollDelayMs,
  sortedHistory,
  trackRetryDelayMs,
  upsert,
  type CommandMap,
  type TrackedCommand,
} from "./commandTracking";
import { belongsToHome, recordsForHome, responseForHome } from "./homeGuard";

export const STREAM_SUBPROTOCOL = "smarthome.realtime.v1";
/** Close code the backend uses when a socket's authorization is revoked (S2-03). */
const AUTH_REVOKED_CLOSE = 4401;
const RECONNECT_BASE_MS = 1000;
const RECONNECT_MAX_MS = 30000;
/** How often the poller checks which pending commands are due. Each command waits its own backoff (pollDelayMs). */
const POLL_TICK_MS = 2000;
/** Polls per pending command before the page stops asking; about 5 minutes with the backoff above. */
const POLL_MAX_ATTEMPTS = 24;

export interface HomeContextValue {
  home: HomeSummary;
  role: Role;
  devices: DeviceView[];
  alerts: AlertSummary[];
  connection: StreamState | "loading";
  connectionReason: string | null;
  commands: TrackedCommand[];
  submitCommand: (device: DeviceView, capability: CapabilityKind, value: CommandValue) => Promise<CommandRecord>;
  confirmCommand: (commandId: string, approve: boolean) => Promise<CommandRecord>;
  /** Loads command records this browser did not send itself (plan steps) so REST polling follows them. */
  trackCommands: (commandIds: readonly string[]) => void;
  /** Echoed in x-csrf-token by every unsafe request (scenes write through it too). */
  csrfToken: string;
}

const HomeContext = createContext<HomeContextValue | null>(null);

interface Props {
  homeId: string;
  role: Role;
  csrfToken: string;
  onSessionLost: (notice: string) => void;
  children: ReactNode;
}

type RestState = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; home: HomeSummary; devices: DeviceView[] };

function isCommandRecord(payload: unknown): payload is CommandRecord {
  return typeof payload === "object" && payload !== null && "id" in payload && "status" in payload && "device_id" in payload;
}

function reconnectDelay(attempt: number): number {
  const base = Math.min(RECONNECT_MAX_MS, RECONNECT_BASE_MS * 2 ** attempt);
  return base / 2 + Math.random() * (base / 2);
}

export function HomeProvider({ homeId, role, csrfToken, onSessionLost, children }: Props) {
  const [rest, setRest] = useState<RestState>({ status: "loading" });
  const [cache, setCache] = useState<StreamCache>(() => createStreamCache(homeId));
  const cacheRef = useRef(cache);
  const [restCommands, setRestCommands] = useState<CommandMap>({});
  const expireRef = useRef(onSessionLost);
  expireRef.current = onSessionLost;

  const handleError = useCallback((error: unknown): Error => {
    if (error instanceof ApiError && error.status === 401) {
      expireRef.current("Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.");
    }
    return error instanceof Error ? error : new Error("Lỗi không xác định");
  }, []);

  // REST gives the first picture and the fallback when realtime is unavailable.
  const loadHome = useCallback(() => {
    apiRequest<HomeResponse>(`/api/v1/homes/${homeId}`)
      .then((response) => {
        const accepted = responseForHome(response, homeId);
        if (accepted === null) {
          setRest({ status: "error", message: "Phản hồi không khớp với nhà đang mở." });
          return;
        }
        setRest({ status: "ready", home: accepted.home, devices: accepted.devices });
      })
      .catch((error: unknown) => {
        handleError(error);
        setRest({ status: "error", message: error instanceof Error ? error.message : "Không tải được nhà." });
      });
  }, [homeId, handleError]);

  useEffect(() => {
    loadHome();
  }, [loadHome]);

  // Persisted command history: loaded from the server so it survives a reload. Records that arrive
  // over the stream are newer and win in upsert(), so the two sources never fight.
  useEffect(() => {
    // Guests may not read household command history (the server refuses it with 403).
    if (role === "guest") return;
    let active = true;
    apiRequest<CommandRecord[]>(`/api/v1/homes/${homeId}/commands?limit=50`)
      .then((records) => {
        if (!active) return;
        const own = recordsForHome(records, homeId);
        setRestCommands((current) => own.reduce((map, record) => upsert(map, fromRecord(record)), current));
      })
      .catch((error: unknown) => {
        handleError(error);
      });
    return () => {
      active = false;
    };
  }, [homeId, role, handleError]);

  // Realtime stream: snapshot first, then sequenced events. Reconnects with backoff. A desync
  // closes the socket so the next connection starts from a fresh snapshot.
  useEffect(() => {
    let stopped = false;
    let socket: WebSocket | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let attempt = 0;

    const scheduleReconnect = () => {
      timer = setTimeout(open, reconnectDelay(attempt));
      attempt += 1;
    };

    const open = () => {
      if (stopped) return;
      const scheme = window.location.protocol === "https:" ? "wss:" : "ws:";
      const url = `${scheme}//${window.location.host}/api/v1/homes/${homeId}/stream`;
      socket = new WebSocket(url, [STREAM_SUBPROTOCOL]);
      cacheRef.current = connectionOpened(cacheRef.current);
      setCache(cacheRef.current);

      socket.onmessage = (event: MessageEvent<unknown>) => {
        let message: unknown = null;
        try {
          message = JSON.parse(String(event.data));
        } catch {
          message = null;
        }
        const { cache: next, result } = applyMessage(cacheRef.current, message);
        cacheRef.current = next;
        setCache(next);
        if (result === "snapshot") attempt = 0;
        if (result === "desync") socket?.close(1000, "desync");
      };

      socket.onclose = (event: CloseEvent) => {
        socket = null;
        cacheRef.current = connectionLost(cacheRef.current);
        setCache(cacheRef.current);
        if (stopped) return;
        if (event.code === AUTH_REVOKED_CLOSE) {
          expireRef.current("Quyền truy cập nhà đã thay đổi hoặc phiên đã kết thúc.");
          return;
        }
        if (cacheRef.current.state === "incompatible") return;
        scheduleReconnect();
      };
    };

    open();
    return () => {
      stopped = true;
      if (timer !== undefined) clearTimeout(timer);
      socket?.close(1000, "unmount");
    };
  }, [homeId]);

  // Command status from REST: poll only commands that are not yet terminal, with a bound.
  const mergedCommands = useMemo(() => {
    let map = restCommands;
    for (const summary of Object.values(cache.commandUpdates)) {
      map = upsert(map, fromSummary(summary));
    }
    return map;
  }, [restCommands, cache.commandUpdates]);

  // Plan step commands are loaded once and retried here, not by a later render. The retries are
  // bounded and cancelled on unmount; a failed load never raises the page-level error.
  const requestedCommandIds = useRef<Set<string>>(new Set());
  const trackRetryTimers = useRef<Set<ReturnType<typeof setTimeout>>>(new Set());
  useEffect(() => {
    const timers = trackRetryTimers.current;
    return () => {
      for (const timer of timers) clearTimeout(timer);
      timers.clear();
    };
  }, []);
  const loadTrackedCommand = useCallback(
    function fetchTracked(commandId: string, attempt: number): void {
      apiRequest<CommandRecord>(`/api/v1/homes/${homeId}/commands/${commandId}`)
        .then((record) => {
          if (belongsToHome(record, homeId)) setRestCommands((map) => upsert(map, fromRecord(record)));
        })
        .catch((error: unknown) => {
          const status = error instanceof ApiError ? error.status : null;
          if (!isRetryableTrackError(status) || attempt >= TRACK_ATTEMPT_LIMIT) return;
          const timer = setTimeout(() => {
            trackRetryTimers.current.delete(timer);
            fetchTracked(commandId, attempt + 1);
          }, trackRetryDelayMs(attempt));
          trackRetryTimers.current.add(timer);
        });
    },
    [homeId],
  );
  const trackCommands = useCallback(
    (commandIds: readonly string[]) => {
      for (const commandId of commandIds) {
        if (requestedCommandIds.current.has(commandId)) continue;
        requestedCommandIds.current.add(commandId);
        loadTrackedCommand(commandId, 1);
      }
    },
    [loadTrackedCommand],
  );

  // Pending commands are polled with a bounded backoff (2 s, 4 s, 8 s, then 16 s). The realtime stream carries the
  // same updates and is merged above; polling stays as the fallback for a stream that is down or late, and it stops
  // after POLL_MAX_ATTEMPTS, so a lost command never polls forever and its last known status stays visible.
  const pollState = useRef<Record<string, { polls: number; nextAt: number }>>({});
  useEffect(() => {
    const timer = setInterval(() => {
      const now = Date.now();
      for (const command of Object.values(mergedCommands)) {
        if (isTerminal(command)) continue;
        const state = pollState.current[command.id] ?? { polls: 0, nextAt: 0 };
        if (state.polls >= POLL_MAX_ATTEMPTS || now < state.nextAt) continue;
        pollState.current[command.id] = { polls: state.polls + 1, nextAt: now + pollDelayMs(state.polls) };
        apiRequest<CommandRecord>(`/api/v1/homes/${homeId}/commands/${command.id}`)
          .then((record) => {
            if (!belongsToHome(record, homeId)) return;
            setRestCommands((map) => upsert(map, fromRecord(record)));
            if (cacheRef.current.seq === null && isTerminal(fromRecord(record))) loadHome();
          })
          .catch(handleError);
      }
    }, POLL_TICK_MS);
    return () => clearInterval(timer);
  }, [mergedCommands, homeId, handleError, loadHome]);

  const submitCommand = useCallback(
    async (device: DeviceView, capability: CapabilityKind, value: CommandValue): Promise<CommandRecord> => {
      const { status, payload } = await apiFetch(`/api/v1/homes/${homeId}/commands`, {
        method: "POST",
        body: { device_id: device.id, capability, value },
        csrfToken,
        headers: { "Idempotency-Key": crypto.randomUUID() },
      });
      // Policy rejections (403/409/422) still return the command record with its reasons.
      if (isCommandRecord(payload)) {
        if (belongsToHome(payload, homeId)) setRestCommands((map) => upsert(map, fromRecord(payload)));
        if (cacheRef.current.seq === null && isTerminal(fromRecord(payload))) loadHome();
        if (status === 202 || (status >= 400 && status < 500)) return payload;
      }
      const error = new ApiError(status, "HTTP_ERROR", "Không gửi được lệnh. Hãy thử lại.");
      handleError(error);
      throw error;
    },
    [homeId, csrfToken, handleError, loadHome],
  );

  const confirmCommand = useCallback(
    async (commandId: string, approve: boolean): Promise<CommandRecord> => {
      try {
        const record = await apiRequest<CommandRecord>(`/api/v1/homes/${homeId}/commands/${commandId}/confirmation`, {
          method: "POST",
          body: { approve },
          csrfToken,
        });
        if (belongsToHome(record, homeId)) setRestCommands((map) => upsert(map, fromRecord(record)));
        if (cacheRef.current.seq === null && isTerminal(fromRecord(record))) loadHome();
        return record;
      } catch (error) {
        throw handleError(error);
      }
    },
    [homeId, csrfToken, handleError, loadHome],
  );

  if (rest.status === "loading") return <p className="page-note" role="status">Đang tải nhà…</p>;
  if (rest.status === "error") return <p className="page-note page-note--error" role="alert">{rest.message}</p>;

  const live = cache.seq !== null;
  const devices = live ? Object.values(cache.devices) : rest.devices;
  const alerts = Object.values(cache.alerts);
  const connection: StreamState | "loading" = cache.state;
  const value: HomeContextValue = {
    home: rest.home,
    role,
    devices,
    alerts,
    connection,
    connectionReason: cache.reason,
    commands: sortedHistory(mergedCommands),
    submitCommand,
    confirmCommand,
    trackCommands,
    csrfToken,
  };

  return <HomeContext.Provider value={value}>{children}</HomeContext.Provider>;
}

export function useHome(): HomeContextValue {
  const value = useContext(HomeContext);
  if (value === null) throw new Error("useHome must be used inside HomeProvider");
  return value;
}

