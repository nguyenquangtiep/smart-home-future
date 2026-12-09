// Wire types mirror the backend contracts: src/smarthome/domain/state.py, control/commands.py,
// realtime/contracts.py. Keep them in step with the Python models; the UI never invents values.

export type Role = "owner" | "member" | "guest";

export type CapabilityKind =
  | "on_off"
  | "brightness"
  | "position"
  | "target_temperature"
  | "hvac_mode"
  | "lock"
  | "temperature"
  | "humidity"
  | "occupancy"
  | "power";

export type CommandValue = boolean | number | string;

/** DisplayStatus from the backend (domain/state.py). The UI must not add statuses. */
export type DisplayStatus = "confirmed" | "simulated" | "pending" | "stale" | "unknown" | "offline";

export type Connectivity = "online" | "offline" | "unknown";

export interface CapabilityView {
  kind: CapabilityKind;
  status: DisplayStatus;
  value: CommandValue | null;
  source: "reported" | "simulated" | null;
  observed_at: string | null;
  pending_value: CommandValue | null;
  pending_command_id: string | null;
  quality_reason: string | null;
}

export interface Placement {
  room_id: string;
  position: [number, number, number];
  rotation_y_deg: number;
}

export interface DeviceView {
  id: string;
  name: string;
  type: string;
  room_id: string;
  manufacturer: string;
  model: string;
  gateway: string;
  placement: Placement | null;
  connectivity: Connectivity;
  last_seen: string | null;
  capabilities: CapabilityView[];
}

export interface Room {
  id: string;
  floor_id: string;
  name: string;
  footprint: [number, number, number, number];
}

export interface HomeSummary {
  id: string;
  name: string;
  floors: { id: string; name: string; level: number }[];
  rooms: Room[];
  simulated: boolean;
}

export interface HomeResponse {
  home: HomeSummary;
  devices: DeviceView[];
}

export type CommandStatus =
  | "requested"
  | "awaiting_confirmation"
  | "rejected"
  | "dispatching"
  | "dispatched"
  | "succeeded"
  | "timed_out"
  | "failed"
  | "cancelled"
  | "expired"
  | "interrupted";

export interface Reason {
  code: string;
  message: string;
}

/** REST shape returned by POST /commands and GET /commands/{id}. */
export interface CommandRecord {
  id: string;
  home_id: string;
  device_id: string;
  capability: CapabilityKind;
  value: CommandValue;
  status: CommandStatus;
  reasons: Reason[];
  created_at: string;
  updated_at: string;
  confirmation_expires_at: string | null;
  verification: "correlated" | "state_match" | null;
  verified_value: CommandValue | null;
}

/** One page of GET /api/v1/homes/{id}/command-history. */
export interface CommandHistoryPage {
  items: CommandRecord[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  /** IANA timezone that the calendar filters were interpreted in. */
  timezone: string;
}

/** Compact shape carried by realtime command.updated events and snapshots. */
export interface CommandSummary {
  id: string;
  device_id: string;
  capability: CapabilityKind;
  value: CommandValue;
  status: CommandStatus;
  created_at: string;
  updated_at: string;
  reasons: string[];
  verification: "correlated" | "state_match" | null;
  verified_value: CommandValue | null;
  confirmation_expires_at: string | null;
}

export interface AlertSummary {
  id: string;
  code:
    | "GATEWAY_OFFLINE"
    | "DEVICE_UNAVAILABLE"
    | "STATE_UNVERIFIABLE"
    | "COMMAND_UNVERIFIED"
    | "STORAGE_DEGRADED"
    | "ALERT_LIMIT";
  severity: "warning" | "critical";
  state: "active" | "resolved";
  occurred_at: string;
  device_id: string | null;
  command_id: string | null;
}

export interface SessionHome {
  id: string;
  name: string;
  role: Role;
}

export type DemoRole = "owner" | "member" | "guest";

export interface DemoOptionsResponse {
  roles: DemoRole[];
}

export interface SessionResponse {
  user: { id: string; email: string; display_name: string };
  homes: SessionHome[];
  csrf_token: string;
}

export interface SceneStep {
  device_id: string;
  capability: CapabilityKind;
  value: CommandValue;
}

export interface Scene {
  id: string;
  home_id: string;
  name: string;
  steps: SceneStep[];
  created_at: string;
  updated_at: string;
}

export type SceneStepStatus = "pending" | "succeeded" | "awaiting_confirmation" | "stopped" | "not_run";

export type SceneRunStatus = "running" | "succeeded" | "stopped" | "interrupted";

export interface SceneRunStep extends SceneStep {
  position: number;
  device_name: string;
  status: SceneStepStatus;
  command_id: string | null;
  reason: string | null;
}

export interface SceneRun {
  id: string;
  home_id: string;
  scene_id: string;
  scene_name: string;
  status: SceneRunStatus;
  actor_id: string;
  origin: string;
  idempotency_key: string | null;
  steps: SceneRunStep[];
  started_at: string;
  finished_at: string | null;
  verified: number;
  total: number;
}
