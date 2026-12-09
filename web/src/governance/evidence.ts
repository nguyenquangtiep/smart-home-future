// Evidence shown on the governance dashboard. It comes from evidence.snapshot.json, which
// scripts/export_governance_evidence.py copies from the risk register, the control evidence file
// and the evaluation results. A test fails when the snapshot is stale.

import snapshot from "./evidence.snapshot.json";

export interface RiskRow {
  id: string;
  description: string;
  likelihood: string;
  impact: string;
  residual: string;
  owner: string;
  review_status: string;
}

export const CONTROL_STATUS_ORDER = ["verified", "mixed", "partial", "planned"] as const;
export type ControlStatus = (typeof CONTROL_STATUS_ORDER)[number];

export interface ControlRow {
  id: string;
  description: string;
  risks: string[];
  tests: string;
  events: string;
  evidence: string;
  status: ControlStatus;
  status_label: string;
}

export interface EvaluationSnapshot {
  suite: string;
  policy_version: string;
  dataset: string;
  dataset_sha256: string;
  generated_at: string;
  measured: {
    total: number;
    passed: number;
    pass_rate: number;
    by_category: Record<string, { total: number; passed: number }>;
    invariant_violations: Record<string, number>;
  };
  proposed_targets: {
    pass_rate: number;
    invariant_violations: number;
  };
}

export interface EvidenceSnapshot {
  sources: string[];
  risks: RiskRow[];
  controls: ControlRow[];
  evaluation: EvaluationSnapshot;
}

function isControlStatus(value: string): value is ControlStatus {
  return (CONTROL_STATUS_ORDER as readonly string[]).includes(value);
}

/** Checks the status values the dashboard relies on. An unknown status fails loudly, not silently. */
export function toEvidence(raw: typeof snapshot): EvidenceSnapshot {
  const controls = raw.controls.map((control) => {
    if (!isControlStatus(control.status)) {
      throw new Error(`unknown control status in evidence snapshot: ${control.status}`);
    }
    return { ...control, status: control.status };
  });
  return { ...raw, controls };
}

export const EVIDENCE: EvidenceSnapshot = toEvidence(snapshot);

/** Number of risks at each residual level, in display order. */
export function residualCounts(risks: readonly RiskRow[]): { level: string; count: number }[] {
  return ["Cao", "TB", "Thấp"].map((level) => ({
    level,
    count: risks.filter((risk) => risk.residual === level).length,
  }));
}

export function controlCounts(controls: readonly ControlRow[]): { status: ControlStatus; label: string; count: number }[] {
  return CONTROL_STATUS_ORDER.map((status) => {
    const matching = controls.filter((control) => control.status === status);
    return { status, label: matching[0]?.status_label ?? status, count: matching.length };
  });
}
