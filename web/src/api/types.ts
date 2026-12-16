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
  actor_id?: string;
  /** Who decided the approval (approve or refuse); null when nobody did. Absent in older payloads. */
  confirmed_by?: string | null;
  dispatched_at?: string | null;
}

/** One actionable request of GET /api/v1/homes/{id}/approvals (owner only, V5.0.3). */
export interface PendingApproval {
  command: CommandRecord;
  requester_name: string;
  requester_role: Role | null;
  device_name: string;
  room_id: string | null;
  room_name: string | null;
  safety: "normal" | "high_power" | "security" | null;
  expires_at: string | null;
}

export interface PendingApprovals {
  count: number;
  items: PendingApproval[];
}

/** One page of GET /api/v1/homes/{id}/command-history. */
export type CommandSource = "manual" | "assistant_plan" | "scene" | "agent" | "automation" | "unknown";

export interface HistoryCommandRecord extends CommandRecord {
  /** Server-projected source, absent on older responses. */
  source?: CommandSource;
}

export interface CommandHistoryPage {
  items: HistoryCommandRecord[];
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

// Plan wire types mirror src/smarthome/agent/plan.py (PlanResult, CheckedStep) and
// src/smarthome/control/plans.py (StoredPlan, PlanStep, PlanStepResult).
export type PlanCheckStatus =
  | "ready"
  | "needs_confirmation"
  | "rejected"
  // Phase 6B (C-6B-11): a denial by the person's role or home, and a denial by a control policy.
  | "authorization_denied"
  | "policy_denied"
  | "clarify"
  | "unsupported"
  | "llm_unavailable"
  | "invalid_output"
  // V5.0.3: a recommendation for later (never runnable), a status answer, a withdrawn request.
  | "advisory"
  | "answered"
  | "cancelled";
export type StepOutcome = "allow" | "require_confirmation" | "deny";
export interface CheckedStep {
  device_id: string;
  device_name: string | null;
  capability: CapabilityKind;
  value: CommandValue;
  why: string;
  outcome: StepOutcome;
  reason_code: string | null;
  reason_message: string | null;
  /** The device policy itself asked for confirmation of this step (lock, door, ...). */
  policy_confirmation?: boolean;
  /** The device already holds the requested state: the step is left out, nothing is sent. */
  already_satisfied?: boolean;
}
/** Response of POST /api/v1/homes/{id}/plans. Planning runs nothing. */
export interface PlanResult {
  plan_id: string;
  status: PlanCheckStatus;
  summary: string;
  steps: CheckedStep[];
  questions: string[];
  can_run: boolean;
  provider: string | null;
  model: string | null;
  latency_ms: number;
  /** Set only when the plan was stored for approval. */
  expires_at: string | null;
  digest: string | null;
  /** True when the person withdrew the request in this turn (V5.0.3). */
  cancelled?: boolean;
  /** Set only when the server withdrew this plan in this turn, after it confirmed the withdrawal. */
  withdrawn_plan_id?: string | null;
  /** The pending plan put on hold while a correction is completed (ADR 0016, 19). */
  held_plan_id?: string | null;
  /** V5.0.3: "deterministic" = handled by rules without an AI call; "llm" = the model was asked. */
  route?: "deterministic" | "llm" | null;
  /** Extra lines: device status answers, skipped devices, advisory notes. */
  details?: string[];
  /** True for a goal-oriented recommendation ("Tôi thấy nóng quá"). */
  recommendation?: boolean;
  /** Set when the request is about a later time: the reply is advisory only. */
  temporal?: TemporalIntent | null;
  /** Stable guardrail reason codes that shaped this reply. */
  guardrails?: string[];
  /** Structured conversation context, signed by the server: send both back with the next turn. */
  context?: ConversationContext;
  context_token?: string | null;
}

export interface TemporalIntent {
  kind: "now" | "future";
  at: string | null;
  day: "today" | "tomorrow" | null;
  in_minutes: number | null;
}

/** Mirrors src/smarthome/agent/context.py. Opaque to the client: echoed back unchanged. */
export type ConversationContext = Record<string, unknown>;

/** A plan the server still holds, returned after a reload with a fresh signed context for it. */
export interface OutstandingPlan {
  plan: StoredPlan;
  context: ConversationContext;
  context_token: string;
}

/** One earlier turn sent with POST /plans (V5.0.3). Untrusted context for the model only. */
export interface ConversationTurn {
  role: "user" | "assistant";
  text: string;
}
export type StoredPlanStatus =
  | "pending_approval"
  | "approved"
  | "executing"
  | "succeeded"
  | "stopped"
  | "blocked"
  | "rejected"
  | "expired"
  | "interrupted"
  | "awaiting_replacement";
export type PlanStepState =
  | "pending"
  | "succeeded"
  | "already_satisfied"
  | "awaiting_confirmation"
  | "stopped"
  | "not_run";
export interface StoredPlanStep {
  device_id: string;
  device_name: string;
  capability: CapabilityKind;
  value: CommandValue;
  /** Owner-approval gate: a member cannot approve this plan while it is true. */
  needs_confirmation: boolean;
  /** Independent device-policy requirement for this step (absent on servers before ADR 0015, 19). */
  policy_confirmation?: boolean;
}
export interface PlanStepResult {
  position: number;
  status: PlanStepState;
  command_id: string | null;
  reason: string | null;
}
/** Response of GET and of the approve, reject and execute endpoints. */
export interface StoredPlan {
  id: string;
  home_id: string;
  status: StoredPlanStatus;
  created_by: string;
  created_at: string;
  expires_at: string;
  steps: StoredPlanStep[];
  digest: string;
  results: PlanStepResult[];
  approved_by: string | null;
  blocked_reason: string | null;
  verified: number;
  total: number;
}

// ---- AI governance (G3). Mirrors smarthome.agent.interactions and smarthome.agent.governance. ----

/** Outcome of one planning request. "ready" means every step is allowed; it does not mean executed. */
export type AiPlanStatus =
  | "ready"
  | "needs_confirmation"
  | "rejected"
  | "authorization_denied"
  | "policy_denied"
  | "clarify"
  | "unsupported"
  | "llm_unavailable"
  | "invalid_output"
  | "advisory"
  | "answered"
  | "cancelled";

export interface AiValidationSummary {
  proposed_steps: number;
  allowed: number;
  require_confirmation: number;
  denied: number;
  reason_codes: string[];
}

export interface AiInteraction {
  id: string;
  home_id: string;
  actor_user_id: string;
  created_at: string;
  provider: "anthropic" | "gemini" | null;
  model: string | null;
  status: AiPlanStatus;
  error_code: string | null;
  latency_ms: number;
  input_tokens: number | null;
  output_tokens: number | null;
  validation: AiValidationSummary;
  policy_version: string;
  plan_id: string | null;
  /** The backend's authoritative classification. The UI shows it and never re-derives it. */
  outcome: AiInteractionOutcome;
}

export interface AiInteractionPage {
  items: AiInteraction[];
  next_cursor: string | null;
}

export interface GovernanceStatusCount {
  status: string;
  count: number;
}

/** InteractionOutcome in smarthome/agent/interactions.py (computed by the backend). */
export type AiInteractionOutcome =
  | "planned"
  | "policy_rejected"
  | "no_plan"
  | "invalid_output"
  | "provider_failure"
  | "ai_disabled"
  | "unknown"
  // V5.0.3: handled by the deterministic router; never a provider attempt.
  | "deterministic";

export interface GovernanceOutcomeCount {
  outcome: AiInteractionOutcome;
  count: number;
}

export interface GovernanceModelUsage {
  provider: string;
  model: string;
  requests: number;
  provider_attempts: number;
  provider_failures: number;
  invalid_outputs: number;
  p50_latency_ms: number | null;
  p95_latency_ms: number | null;
}

export interface GovernanceTokenUsage {
  records: number;
  reported_records: number;
  coverage: number | null;
  input_tokens: number | null;
  output_tokens: number | null;
}

export interface GovernanceSummary {
  from_date: string | null;
  to_date: string | null;
  policy_version: string;
  total: number;
  status_counts: GovernanceStatusCount[];
  ready_count: number;
  stored_plan_count: number;
  stored_plan_outcomes: GovernanceStatusCount[];
  outcome_counts: GovernanceOutcomeCount[];
  /** Records that prove a provider was called: the denominator of both provider rates. */
  provider_attempts: number;
  provider_failure_count: number;
  /** null when there was no provider attempt in the range. */
  provider_failure_rate: number | null;
  invalid_output_count: number;
  invalid_output_rate: number | null;
  ai_disabled_count: number;
  unknown_outcome_count: number;
  /** Application latency: every record, including disabled AI. */
  p50_latency_ms: number | null;
  p95_latency_ms: number | null;
  /** Provider-attempt latency: only records that prove a provider call; null without any. */
  provider_p50_latency_ms: number | null;
  provider_p95_latency_ms: number | null;
  models: GovernanceModelUsage[];
  tokens: GovernanceTokenUsage;
  daily: { day: string; count: number }[];
  policy_versions: { policy_version: string; count: number }[];
  retention_days: number;
  /** V5.0.3: may be absent when talking to an older server. */
  routing?: GovernanceRouting;
  retention_enforcement: "manual";
}

/** RoutingSummary in smarthome/agent/governance.py. Deterministic requests are not provider attempts. */
export interface GovernanceRouting {
  routes: { route: "deterministic" | "llm" | "unknown"; count: number }[];
  deterministic_count: number;
  llm_count: number;
  executable_plan_count: number;
  advisory_count: number;
  answered_count: number;
  clarify_count: number;
  cancelled_count: number;
  guardrails: { code: string; count: number }[];
  deterministic_p50_latency_ms: number | null;
  deterministic_p95_latency_ms: number | null;
}


// ---- AI quota (V5.0.2) ------------------------------------------------------------------------

export type QuotaPool = "private" | "demo";

export interface QuotaAllowance {
  limit: number;
  /** The caller's own provider attempts only (a failed call counts; a refused request does not). */
  used: number;
  /** Effective availability: the smallest of the caller's own allowance and any shared buffer. */
  remaining: number;
}

/** The caller's own provider attempts today. limit/remaining are null without a personal cap. */
export interface PersonalUsage {
  used: number;
  limit: number | null;
  remaining: number | null;
}

/** What the limits leave open now, after shared buffers. Not a guarantee that a request will run. */
export interface AvailableNow {
  /** Daily headroom until the provider day resets (ignores the rolling minute). */
  today: number;
  /** Headroom in the last 60 seconds only: temporary pressure, it recovers as the window moves. */
  rolling_minute: number;
  /** The caller's own attempt is running, so a second one is refused. */
  in_flight: boolean;
}

/**
 * GET /ai-quota: the caller's own allowance, for the AI Assistant (API v1).
 * `personal`, `available_now`, `rolling_minute_limit` are the primary contract. The other daily and
 * minute fields are legacy: they stay for existing clients and the UI does not read them.
 */
export interface AssistantQuota {
  enabled: boolean;
  pool: QuotaPool;
  day: string;
  resets_at: string;
  timezone: string;
  personal?: PersonalUsage;
  available_now?: AvailableNow;
  rolling_minute_limit?: number;
  today: QuotaAllowance;
  minute: QuotaAllowance;
  /** Legacy: the caller's own daily allowance alone; null when there is no personal cap. */
  personal_remaining: number | null;
  /** Legacy: True when a shared daily buffer is what limits today.remaining. */
  shared_limited: boolean;
  in_flight: boolean;
}

export interface PoolQuota {
  pool: QuotaPool;
  daily: QuotaAllowance;
  in_flight: number;
  completed: number;
  released: number;
  denied: number;
  estimated_tokens: number;
  reported_attempts: number;
  reported_input_tokens: number;
  reported_output_tokens: number;
  token_reporting_coverage: number | null;
}

export interface QuotaLimits {
  provider_daily: number;
  provider_per_minute: number;
  provider_tokens_per_minute: number;
  reserved_daily: number;
  global_daily: number;
  global_per_minute: number;
  private_daily: number;
  demo_daily: number;
  visitor_daily: number;
  visitor_per_minute: number;
  concurrency: number;
  tokens_per_minute: number;
  max_prompt_chars: number;
}

/** GET /ai-quota/summary (owners). A demo owner gets visibility "demo" and no system totals. */
export interface QuotaSummary {
  enabled: boolean;
  visibility: "system" | "demo";
  day: string;
  resets_at: string;
  timezone: string;
  system: { daily: QuotaAllowance; minute: QuotaAllowance; tokens_minute: QuotaAllowance } | null;
  pools: PoolQuota[];
  denied: { pool: QuotaPool; scope: string; count: number }[];
  provider_attempts: number;
  limits: QuotaLimits;
}

/** Personal preference as the owner sees it (ADR 0017). `unset` covers a deleted preference too. */
export type PreferenceStatus = "unset" | "active" | "disabled" | "expired";

export interface PreferenceItem {
  key: string;
  label: string;
  unit: string;
  minimum: number;
  maximum: number;
  step: number;
  status: PreferenceStatus;
  value: number | null;
  version: number | null;
  updated_at: string | null;
  expires_at: string | null;
}

export interface SavingSettings {
  saving_paused: boolean;
}
