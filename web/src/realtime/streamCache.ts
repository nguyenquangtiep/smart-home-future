// Client-side cache of one home's realtime stream. Mirrors the reference algorithm in
// src/smarthome/realtime/client.py (LLD P0-08 section 4):
//   - the first message of a connection must be a snapshot; it replaces the whole cache;
//   - an event applies only when seq == last + 1 in the same home and stream;
//   - duplicates are ignored, gaps and foreign streams force a reconnect for a fresh snapshot;
//   - losing the connection keeps the data but marks it not live. It never means "device offline".
// Pure functions only: no WebSocket, no React. Command success is never inferred here.

import type { AlertSummary, CommandSummary, DeviceView } from "../api/types";

export const SCHEMA_VERSION = 1;

const TERMINAL_STATUSES = new Set([
  "succeeded",
  "failed",
  "rejected",
  "cancelled",
  "expired",
  "timed_out",
  "interrupted",
]);

export type StreamState = "connecting" | "live" | "offline" | "desync" | "incompatible";

export interface StreamCache {
  homeId: string;
  streamId: string | null;
  seq: number | null;
  state: StreamState;
  reason: string | null;
  devices: Record<string, DeviceView>;
  activeCommands: Record<string, CommandSummary>;
  /** Every command seen on this connection, with its last reported status. */
  commandUpdates: Record<string, CommandSummary>;
  alerts: Record<string, AlertSummary>;
}

export type ApplyResult = "snapshot" | "applied" | "duplicate" | "desync" | "incompatible" | "ignored";

export function createStreamCache(homeId: string): StreamCache {
  return {
    homeId,
    streamId: null,
    seq: null,
    state: "connecting",
    reason: null,
    devices: {},
    activeCommands: {},
    commandUpdates: {},
    alerts: {},
  };
}

/** A new connection opened: the next message must be a snapshot. Data is kept. */
export function connectionOpened(cache: StreamCache): StreamCache {
  return { ...cache, state: "connecting", reason: null };
}

/** The socket closed. Keep the last data, but it is no longer live. */
export function connectionLost(cache: StreamCache): StreamCache {
  if (cache.state !== "connecting" && cache.state !== "live") return cache;
  return { ...cache, state: "offline" };
}

function stop(
  cache: StreamCache,
  state: "desync" | "incompatible",
  reason: string,
): { cache: StreamCache; result: ApplyResult } {
  return { cache: { ...cache, state, reason }, result: state };
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** Apply one decoded message. Returns the next cache and what happened to the message. */
export function applyMessage(
  cache: StreamCache,
  message: unknown,
): { cache: StreamCache; result: ApplyResult } {
  if (cache.state === "desync" || cache.state === "incompatible") {
    return { cache, result: "ignored" };
  }
  if (!isObject(message)) return stop(cache, "incompatible", "NOT_AN_OBJECT");
  const { schema_version, type, home_id, stream_id, seq, data } = message;
  if (schema_version !== SCHEMA_VERSION) return stop(cache, "incompatible", "SCHEMA_VERSION");
  if (type === "snapshot") return applySnapshot(cache, message);
  if (type !== "device.view" && type !== "command.updated" && type !== "safety.alert") {
    return stop(cache, "incompatible", "UNKNOWN_TYPE");
  }
  if (cache.state !== "live") return stop(cache, "desync", "EVENT_BEFORE_SNAPSHOT");
  if (home_id !== cache.homeId) return stop(cache, "desync", "WRONG_HOME");
  if (stream_id !== cache.streamId) return stop(cache, "desync", "STREAM_CHANGED");
  if (typeof seq !== "number" || cache.seq === null) return stop(cache, "desync", "BAD_SEQ");
  if (seq <= cache.seq) return { cache, result: "duplicate" };
  if (seq !== cache.seq + 1) return stop(cache, "desync", "SEQ_GAP");
  const next = applyEvent(cache, type, data);
  if (next === null) return stop(cache, "desync", "BAD_PAYLOAD");
  return { cache: { ...next, seq }, result: "applied" };
}

function applySnapshot(
  cache: StreamCache,
  message: Record<string, unknown>,
): { cache: StreamCache; result: ApplyResult } {
  if (cache.state === "live") return stop(cache, "desync", "UNEXPECTED_SNAPSHOT");
  if (message.home_id !== cache.homeId) return stop(cache, "desync", "WRONG_HOME");
  const data = message.data;
  if (!isObject(data) || !Array.isArray(data.devices)) return stop(cache, "desync", "BAD_PAYLOAD");
  const devices = data.devices as DeviceView[];
  const activeCommands = (data.active_commands ?? []) as CommandSummary[];
  const alerts = (data.alerts ?? []) as AlertSummary[];
  const next: StreamCache = {
    ...cache,
    streamId: typeof message.stream_id === "string" ? message.stream_id : null,
    seq: typeof message.seq === "number" ? message.seq : null,
    state: "live",
    reason: null,
    devices: Object.fromEntries(devices.map((d) => [d.id, d])),
    activeCommands: Object.fromEntries(activeCommands.map((c) => [c.id, c])),
    commandUpdates: {
      ...cache.commandUpdates,
      ...Object.fromEntries(activeCommands.map((c) => [c.id, c])),
    },
    alerts: Object.fromEntries(alerts.map((a) => [a.id, a])),
  };
  return { cache: next, result: "snapshot" };
}

function applyEvent(cache: StreamCache, type: unknown, data: unknown): StreamCache | null {
  if (!isObject(data)) return null;
  if (type === "device.view") {
    const device = data.device as DeviceView | undefined;
    if (!device) return null;
    return { ...cache, devices: { ...cache.devices, [device.id]: device } };
  }
  if (type === "command.updated") {
    const command = data.command as CommandSummary | undefined;
    if (!command) return null;
    const active = { ...cache.activeCommands };
    if (TERMINAL_STATUSES.has(command.status)) delete active[command.id];
    else active[command.id] = command;
    return {
      ...cache,
      activeCommands: active,
      commandUpdates: { ...cache.commandUpdates, [command.id]: command },
    };
  }
  const alert = data.alert as AlertSummary | undefined;
  if (!alert) return null;
  const alerts = { ...cache.alerts };
  if (alert.state === "resolved") delete alerts[alert.id];
  else alerts[alert.id] = alert;
  return { ...cache, alerts };
}
