import { Check, Clock, Play, ShieldAlert, X } from "lucide-react";
import type { CheckedStep, CommandRecord, PlanStepResult, Role, StoredPlanStep } from "../api/types";
import {
  PLAN_STATUS_LABEL,
  STEP_OUTCOME_LABEL,
  availableActions,
  canApprove,
  formatExpiry,
  isExpired,
  planOutcome,
  replyHeadline,
  stepStateLabel,
  stepTone,
  type PlanView,
  type Tone,
} from "../home/assistantPlan";
import type { PlanAction, ReplyEntry } from "../home/useAssistant";
import { CAPABILITY_LABEL, VERIFICATION_LABEL, formatValue, reasonText } from "../home/labels";

const TONE_CLASS: Record<Tone, string> = {
  success: "plan-tone plan-tone--success",
  warning: "plan-tone plan-tone--warning",
  danger: "plan-tone plan-tone--danger",
  info: "plan-tone plan-tone--info",
  neutral: "plan-tone plan-tone--neutral",
};

const ACTION_BUSY_LABEL: Record<PlanAction, string> = {
  approve: "Đang duyệt…",
  reject: "Đang từ chối…",
  execute: "Đang chạy từng bước…",
};

interface Props {
  entry: ReplyEntry;
  role: Role;
  now: number;
  onApprove: (entry: ReplyEntry) => void;
  onReject: (entry: ReplyEntry) => void;
  onExecute: (entry: ReplyEntry) => void;
  onOpenHistory: () => void;
}

/** One planned action set, shown as a card. Nothing here changes a device: buttons only send
 *  approve, reject or execute requests, and the server re-checks everything. */
export function PlanCard({ entry, role, now, onApprove, onReject, onExecute, onOpenHistory }: Props) {
  const { result, stored, pending, error, failure } = entry;
  const expiresAt = stored?.expires_at ?? result.expires_at;
  const expired = expiresAt !== null && isExpired(expiresAt, now);
  // Before approval the plan is pending with the steps as checked; after it, the stored record.
  const view: PlanView = stored ?? {
    status: "pending_approval",
    expires_at: expiresAt ?? "",
    steps: result.steps.map((step) => ({ needs_confirmation: step.outcome === "require_confirmation" })),
  };
  const actions = availableActions(view, role, now);
  const ownerNeeded = !canApprove(role, view.steps) && role !== "owner";
  const [replyLabel, replyTone] = replyHeadline(result, failure);
  const headline = stored ? PLAN_STATUS_LABEL[stored.status] : replyLabel;
  const tone: Tone = stored ? planOutcome(stored).tone : replyTone;
  const outcome = stored ? planOutcome(stored) : null;
  const busy = pending !== null;
  const hasPlan = result.can_run && result.digest !== null;

  return (
    <article className="plan-card" aria-label={`Kế hoạch: ${headline}`}>
      <header className="plan-card__head">
        <span className={TONE_CLASS[tone]}>{headline}</span>
        {expiresAt !== null && (view.status === "pending_approval" || view.status === "approved") && (
          <span className={expired ? "plan-card__expiry plan-card__expiry--expired" : "plan-card__expiry"}>
            <Clock size={14} aria-hidden="true" />
            {expired ? "Đã hết hạn" : `Hết hạn lúc ${formatExpiry(expiresAt)}`}
          </span>
        )}
      </header>

      <p className="plan-card__summary">{result.summary}</p>

      {result.questions.length > 0 && (
        <ul className="plan-card__questions" aria-label="Câu hỏi cần trả lời">
          {result.questions.map((question) => (
            <li key={question}>{question}</li>
          ))}
        </ul>
      )}

      {result.steps.length > 0 && (
        <ol className="plan-steps" aria-label="Các bước">
          {stored
            ? stored.steps.map((step, index) => (
                <StoredStepRow
                  key={`${step.device_id}-${index}`}
                  step={step}
                  result={stored.results[index]}
                  commands={entry.commands}
                />
              ))
            : result.steps.map((step, index) => <CheckedStepRow key={`${step.device_id}-${index}`} step={step} />)}
        </ol>
      )}

      {outcome !== null && (
        <p className={`plan-card__outcome ${TONE_CLASS[outcome.tone]}`} role="status">
          {outcome.text}
        </p>
      )}

      {error !== null && (
        <p className="plan-card__error" role="alert">
          {error}
        </p>
      )}

      {hasPlan && (
        <footer className="plan-card__actions">
          {ownerNeeded && view.status === "pending_approval" && !expired && (
            <p className="plan-card__note">
              <ShieldAlert size={14} aria-hidden="true" /> Kế hoạch có thao tác nhạy cảm, cần chủ nhà duyệt.
            </p>
          )}
          {expired && stored?.status !== "executing" && (
            <p className="plan-card__note">Đã hết hạn. Hãy yêu cầu lại để lập kế hoạch mới.</p>
          )}
          {view.status === "pending_approval" && (
            <div className="plan-card__buttons">
              {actions.approve && (
                <button type="button" className="button button--primary" disabled={busy} onClick={() => onApprove(entry)}>
                  <Check size={16} aria-hidden="true" /> {pending === "approve" ? ACTION_BUSY_LABEL.approve : "Duyệt kế hoạch"}
                </button>
              )}
              {actions.reject && (
                <button type="button" className="button" disabled={busy} onClick={() => onReject(entry)}>
                  <X size={16} aria-hidden="true" /> {pending === "reject" ? ACTION_BUSY_LABEL.reject : "Từ chối"}
                </button>
              )}
            </div>
          )}
          {actions.execute && (
            <div className="plan-card__buttons">
              <button type="button" className="button button--primary" disabled={busy} onClick={() => onExecute(entry)}>
                <Play size={16} aria-hidden="true" /> {pending === "execute" ? ACTION_BUSY_LABEL.execute : "Chạy kế hoạch"}
              </button>
            </div>
          )}
          {stored !== null && stored.status !== "pending_approval" && stored.status !== "approved" && (
            <div className="plan-card__buttons">
              <button type="button" className="button button--quiet" onClick={onOpenHistory}>
                Xem trong Lịch sử
              </button>
            </div>
          )}
          <p className="plan-card__note plan-card__note--muted">
            Kế hoạch đã lưu không sửa được. Muốn đổi, hãy yêu cầu lại.
          </p>
        </footer>
      )}
    </article>
  );
}

function CheckedStepRow({ step }: { step: CheckedStep }) {
  const reason = step.outcome === "deny" ? reasonText(step.reason_code ?? "", step.reason_message ?? undefined) : null;
  return (
    <li className="plan-step">
      <div className="plan-step__main">
        <span className="plan-step__device">{step.device_name ?? "Thiết bị không rõ"}</span>
        <span className="plan-step__detail">
          {CAPABILITY_LABEL[step.capability]}: <strong>{formatValue(step.capability, step.value)}</strong>
        </span>
      </div>
      <span className={`plan-step__badge plan-step__badge--${step.outcome}`}>
        {STEP_OUTCOME_LABEL[step.outcome]}
      </span>
      {reason !== null && <p className="plan-step__reason">{reason}</p>}
    </li>
  );
}

function StoredStepRow({
  step,
  result,
  commands,
}: {
  step: StoredPlanStep;
  result: PlanStepResult | undefined;
  commands: Record<string, CommandRecord>;
}) {
  const state: PlanStepResult = result ?? { position: 0, status: "pending", command_id: null, reason: null };
  const record = state.command_id ? commands[state.command_id] : undefined;
  return (
    <li className="plan-step">
      <div className="plan-step__main">
        <span className="plan-step__device">{step.device_name}</span>
        <span className="plan-step__detail">
          {CAPABILITY_LABEL[step.capability]}: <strong>{formatValue(step.capability, step.value)}</strong>
        </span>
        {record?.verification && (
          <span className="plan-step__evidence">{VERIFICATION_LABEL[record.verification]}</span>
        )}
      </div>
      <span className={`plan-step__badge plan-step__badge--${stepTone(state.status)}`}>
        {state.status === "succeeded" ? <Check size={14} aria-hidden="true" /> : null}
        {stepStateLabel(state)}
      </span>
    </li>
  );
}
