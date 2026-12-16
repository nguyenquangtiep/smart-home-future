// Command history for one home, merged from two sources: REST responses (this browser sent the
// command) and realtime command.updated events. The newer update wins. Nothing here marks a
// command as succeeded unless the server reported it.

import type {
  CapabilityKind,
  CommandRecord,
  CommandStatus,
  CommandSummary,
  CommandValue,
  Reason,
} from "../api/types";
import { TERMINAL_COMMAND_STATUSES } from "./labels";

export interface TrackedCommand {
  id: string;
  deviceId: string;
  capability: CapabilityKind;
  value: CommandValue;
  status: CommandStatus;
  reasonCodes: string[];
  reasonMessages: string[];
  verification: "correlated" | "state_match" | null;
  verifiedValue: CommandValue | null;
  updatedAt: string;
  confirmationExpiresAt: string | null;
}

export type CommandMap = Record<string, TrackedCommand>;

export function fromRecord(record: CommandRecord): TrackedCommand {
  return {
    id: record.id,
    deviceId: record.device_id,
    capability: record.capability,
    value: record.value,
    status: record.status,
    reasonCodes: record.reasons.map((reason: Reason) => reason.code),
    reasonMessages: record.reasons.map((reason: Reason) => reason.message),
    verification: record.verification,
    verifiedValue: record.verified_value,
    updatedAt: record.updated_at,
    confirmationExpiresAt: record.confirmation_expires_at,
  };
}

export function fromSummary(summary: CommandSummary): TrackedCommand {
  return {
    id: summary.id,
    deviceId: summary.device_id,
    capability: summary.capability,
    value: summary.value,
    status: summary.status,
    reasonCodes: summary.reasons,
    reasonMessages: [],
    verification: summary.verification,
    verifiedValue: summary.verified_value,
    updatedAt: summary.updated_at,
    confirmationExpiresAt: summary.confirmation_expires_at,
  };
}

function time(value: string): number {
  const parsed = Date.parse(value);
  return Number.isNaN(parsed) ? 0 : parsed;
}

/** Keeps the entry with the later updated_at. An older update never overwrites a newer one. */
export function upsert(map: CommandMap, command: TrackedCommand): CommandMap {
  const current = map[command.id];
  if (current !== undefined && time(current.updatedAt) > time(command.updatedAt)) return map;
  return { ...map, [command.id]: command };
}

export function isTerminal(command: TrackedCommand): boolean {
  return TERMINAL_COMMAND_STATUSES.has(command.status);
}

/** Newest first. */
export function sortedHistory(map: CommandMap): TrackedCommand[] {
  return Object.values(map).sort((a, b) => time(b.updatedAt) - time(a.updatedAt));
}

/** Newest tracked command for one device and capability (the list is newest first). */
export function latestCommandFor(
  commands: TrackedCommand[],
  deviceId: string,
  kind: CapabilityKind,
): TrackedCommand | undefined {
  return commands.find((c) => c.deviceId === deviceId && c.capability === kind);
}

/** How many times one command record is requested before the tracker gives up for this session. */
export const TRACK_ATTEMPT_LIMIT = 4;

/** Network failures (no HTTP status), throttling and server errors may succeed later. A 4xx such as
 *  404 (not this visitor's command) or 403 never will, so they are not retried. */
export function isRetryableTrackError(status: number | null): boolean {
  return status === null || status === 429 || status >= 500;
}

/** Wait before the next attempt, after `attempt` failed attempts: 1 s, 2 s, 4 s, capped at 8 s. */
export function trackRetryDelayMs(attempt: number): number {
  return Math.min(1000 * 2 ** (attempt - 1), 8000);
}

/** Wait between two status polls of a pending command, after `polls` polls already made: 2 s, 4 s, 8 s, then 16 s. */
export function pollDelayMs(polls: number): number {
  return Math.min(2000 * 2 ** polls, 16000);
}
