import { useEffect, useMemo, useState } from "react";
import { Check, Clock, Play, ShieldAlert, X } from "lucide-react";
import type { CheckedStep, CommandRecord, PlanStepResult, Role, StoredPlanStep } from "../api/types";
import {
  formatExpiry,
  isExpired,
  answerFacts,
  planActions,
  planHeadline,
  planOutcome,
  planProgress,
  planProgressText,
  planStartedRun,
  replyHeadline,
  temporalLabel,
  stepDisplay,
  stepOutcomeLabel,
  type PlanView,
  type Tone,
} from "../home/assistantPlan";
import type { ReplyEntry, RunOptions } from "../home/useAssistant";
import { useHome } from "../home/HomeProvider";
import type { TrackedCommand } from "../home/commandTracking";
import { CAPABILITY_LABEL, VERIFICATION_LABEL, formatValue, reasonText } from "../home/labels";
import { ConfirmDialog } from "./ConfirmDialog";

const TONE_CLASS: Record<Tone, string> = {
  success: "plan-tone plan-tone--success",
  warning: "plan-tone plan-tone--warning",
  danger: "plan-tone plan-tone--danger",
  info: "plan-tone plan-tone--info",
  neutral: "plan-tone plan-tone--neutral",
};

interface Props {
  entry: ReplyEntry;
  role: Role;
  now: number;
  onRun: (entry: ReplyEntry, options: RunOptions) => void;
  onReject: (entry: ReplyEntry) => void;
  onOpenHistory: () => void;
}

/** One planned action set, shown as a card. Nothing here changes a device: the buttons send
 *  approve-then-execute or reject requests, and the server re-checks everything. */
export function PlanCard({ entry, role, now, onRun, onReject, onOpenHistory }: Props) {
  const { result, stored, pending, error, failure, superseded } = entry;
  const [confirming, setConfirming] = useState(false);
  // Live command records (realtime, then polling). A plan record is a snapshot, so steps read these.
  const { commands: trackedCommands, trackCommands } = useHome();
  const liveById = useMemo(
    () => Object.fromEntries(trackedCommands.map((command) => [command.id, command])),
    [trackedCommands],
  );
  // Plan steps create commands this browser never sent: load them so REST polling follows them
  // even when the realtime connection is down.
  const stepCommandIds = useMemo(
    () => (stored?.results ?? []).flatMap((step) => (step.command_id !== null ? [step.command_id] : [])),
    [stored],
  );
  useEffect(() => {
    if (stepCommandIds.length > 0) trackCommands(stepCommandIds);
  }, [stepCommandIds, trackCommands]);
  const expiresAt = stored?.expires_at ?? result.expires_at;
  const expired = expiresAt !== null && isExpired(expiresAt, now);
  // Before approval the plan is pending with the steps as checked; after it, the stored record.
  const view: PlanView = stored ?? {
    status: "pending_approval",
    expires_at: expiresAt ?? "",
    steps: result.steps.map((step) => ({ needs_confirmation: step.outcome === "require_confirmation" })),
  };
  const actions = planActions(view, { role, superseded }, now);
  const [replyLabel, replyTone] = replyHeadline(result, failure, role);
  const live = view.status === "pending_approval" || view.status === "approved";
  // A superseded plan that never ran reads as replaced; one that ran keeps its real outcome.
  const replaced = superseded && live;
  const progress = stored ? planProgress(stored, liveById) : null;
  const storedHeadline = stored !== null && progress !== null ? planHeadline(stored, progress) : null;
  const headline = replaced ? "Đã thay bằng yêu cầu mới" : storedHeadline?.label ?? replyLabel;
  const tone: Tone = replaced ? "neutral" : storedHeadline?.tone ?? replyTone;
  // Once a run started, the outcome is counted from the reconciled steps; before that, the plan status speaks.
  const outcome =
    stored && progress && !replaced
      ? planStartedRun(stored.status)
        ? { tone, text: planProgressText(progress) }
        : planOutcome(stored)
      : null;
  const busy = pending !== null;
  const hasPlan = result.can_run && result.digest !== null;
  const sensitiveSteps = result.steps.filter((step) => step.outcome === "require_confirmation");

  const startRun = () => {
    if (actions.selfConfirm) setConfirming(true);
    else onRun(entry, { confirmSensitive: false });
  };

  // Answers, questions and refusals without steps read as plain conversation, not as a plan card.
  if (stored === null && result.steps.length === 0) {
    const needsNotice = tone === "danger" || tone === "warning";
    return (
      <article className="assistant__reply" aria-label="Trả lời của trợ lý">
        {needsNotice && <p className={`assistant__notice assistant__notice--${tone}`}>{headline}</p>}
        {result.summary && <p className="assistant__say">{result.summary}</p>}
        {answerFacts(result).length > 0 && (
          // The facts an answer is about (for example each device's state). Routing and provider metadata stay hidden.
          <ul className="assistant__details">
            {answerFacts(result).map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        )}
        {result.status === "advisory" && (
          // Future advice is never an action: it must read differently from a plan that can run now.
          <p className="plan-card__tags">
            <span className="plan-card__tag plan-card__tag--advisory">
              {temporalLabel(result.temporal) ? `${temporalLabel(result.temporal)} · ` : ""}Chỉ là gợi ý
            </span>
          </p>
        )}
        {result.questions.length > 0 && (
          <ul className="plan-card__questions" aria-label="Câu hỏi cần trả lời">
            {result.questions.map((question) => (
              <li key={question}>{question}</li>
            ))}
          </ul>
        )}
        {error !== null && (
          <p className="plan-card__error" role="alert">
            {error}
          </p>
        )}
      </article>
    );
  }

  return (
    <article className="plan-card" aria-label={`Kế hoạch: ${headline}`}>
      <header className="plan-card__head">
        <span className={TONE_CLASS[tone]}>{headline}</span>
        {expiresAt !== null && live && !replaced && (
          <span className={expired ? "plan-card__expiry plan-card__expiry--expired" : "plan-card__expiry"}>
            <Clock size={14} aria-hidden="true" />
            {expired ? "Đã hết hạn" : `Hết hạn lúc ${formatExpiry(expiresAt)}`}
          </span>
        )}
      </header>

      {result.status === "advisory" && (
        // Future advice is never an action: it must read differently from a plan that can run now.
        <p className="plan-card__tags">
          <span className="plan-card__tag plan-card__tag--advisory">
            {temporalLabel(result.temporal) ? `${temporalLabel(result.temporal)} · ` : ""}Chỉ là gợi ý
          </span>
        </p>
      )}

      <p className="plan-card__summary">{result.summary}</p>

      {result.questions.length > 0 && (
        <ul className="plan-card__questions" aria-label="Câu hỏi cần trả lời">
          {result.questions.map((question) => (
            <li key={question}>{question}</li>
          ))}
        </ul>
      )}

      {result.details && result.details.length > 0 && (
        <ul className="plan-card__details">
          {result.details.map((line) => (
            <li key={line}>{line}</li>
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
                  live={liveById}
                />
              ))
            : result.steps.map((step, index) => (
                <CheckedStepRow
                  key={`${step.device_id}-${index}`}
                  step={step}
                  role={role}
                  advisory={result.status === "advisory"}
                />
              ))}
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
          {replaced && (
            <p className="plan-card__note">Kế hoạch này đã được thay bằng yêu cầu sau và sẽ không được thực hiện.</p>
          )}
          {actions.block === "owner_required" && (
            <p className="plan-card__note">
              <ShieldAlert size={14} aria-hidden="true" /> Kế hoạch có thao tác nhạy cảm cần chủ nhà xác nhận. Trợ lý
              không chuyển kế hoạch của bạn cho người khác. Hãy điều khiển thiết bị đó ở trang Tổng quan để gửi yêu cầu
              vào mục Phê duyệt của chủ nhà, hoặc nhờ chủ nhà tự yêu cầu.
            </p>
          )}
          {actions.selfConfirm && (
            <p className="plan-card__note">
              <ShieldAlert size={14} aria-hidden="true" /> Có thao tác nhạy cảm. Bạn là chủ nhà nên có thể tự xác nhận;
              hệ thống sẽ hỏi lại trước khi thực hiện.
            </p>
          )}
          {expired && live && !replaced && (
            <p className="plan-card__note">Đã hết hạn. Hãy yêu cầu lại để lập kế hoạch mới.</p>
          )}
          {(actions.run || actions.reject) && (
            <div className="plan-card__buttons">
              {actions.run && (
                <button type="button" className="button button--primary" disabled={busy} onClick={startRun}>
                  <Play size={16} aria-hidden="true" /> {pending === "run" ? "Đang thực hiện…" : "Thực hiện"}
                </button>
              )}
              {actions.reject && (
                <button type="button" className="button" disabled={busy} onClick={() => onReject(entry)}>
                  <X size={16} aria-hidden="true" /> {pending === "reject" ? "Đang hủy…" : "Hủy kế hoạch"}
                </button>
              )}
            </div>
          )}
          {stored !== null && !live && stored.status !== "rejected" && (
            <div className="plan-card__buttons">
              <button type="button" className="button button--quiet" onClick={onOpenHistory}>
                Xem trong Lịch sử
              </button>
            </div>
          )}
        </footer>
      )}

      {confirming && (
        <ConfirmDialog
          title="Xác nhận thao tác nhạy cảm?"
          body={`Bạn sắp thực hiện: ${sensitiveSteps
            .map((step) => `${step.device_name ?? step.device_id} — ${CAPABILITY_LABEL[step.capability]}: ${formatValue(step.capability, step.value)}`)
            .join("; ")}. Hệ thống kiểm tra lại quyền và trạng thái thiết bị trước khi gửi lệnh.`}
          confirmLabel="Xác nhận và thực hiện"
          onCancel={() => setConfirming(false)}
          onConfirm={() => {
            setConfirming(false);
            onRun(entry, { confirmSensitive: true });
          }}
        />
      )}
    </article>
  );
}

function CheckedStepRow({ step, role, advisory }: { step: CheckedStep; role: Role; advisory: boolean }) {
  const reason = step.outcome === "deny" ? reasonText(step.reason_code ?? "", step.reason_message ?? undefined) : null;
  return (
    <li className="plan-step">
      <div className="plan-step__main">
        <span className="plan-step__device">{step.device_name ?? "Thiết bị không rõ"}</span>
        <span className="plan-step__detail">
          {CAPABILITY_LABEL[step.capability]}: <strong>{formatValue(step.capability, step.value)}</strong>
        </span>
      </div>
      {advisory && step.outcome !== "deny" ? (
        // A recommendation for later is checked again when it is actually requested.
        <span className="plan-step__badge">Sẽ kiểm tra lại khi thực hiện</span>
      ) : (
        <span className={`plan-step__badge plan-step__badge--${step.already_satisfied ? "allow" : step.outcome}`}>
          {step.already_satisfied ? "Đã đúng sẵn" : stepOutcomeLabel(step.outcome, role)}
        </span>
      )}
      {reason !== null && <p className="plan-step__reason">{reason}</p>}
    </li>
  );
}

function StoredStepRow({
  step,
  result,
  commands,
  live,
}: {
  step: StoredPlanStep;
  result: PlanStepResult | undefined;
  commands: Record<string, CommandRecord>;
  live: Record<string, TrackedCommand>;
}) {
  const state: PlanStepResult = result ?? { position: 0, status: "pending", command_id: null, reason: null };
  const record = state.command_id ? commands[state.command_id] : undefined;
  const liveCommand = state.command_id ? live[state.command_id] : undefined;
  const display = stepDisplay(state, liveCommand);
  const evidence = liveCommand?.verification ?? record?.verification ?? null;
  return (
    <li className="plan-step">
      <div className="plan-step__main">
        <span className="plan-step__device">{step.device_name}</span>
        <span className="plan-step__detail">
          {CAPABILITY_LABEL[step.capability]}: <strong>{formatValue(step.capability, step.value)}</strong>
        </span>
      </div>
      <span className={`plan-step__badge plan-step__badge--${display.tone}`}>
        {display.tone === "success" ? <Check size={14} aria-hidden="true" /> : null}
        {display.label}
      </span>
      {evidence !== null && (
        <details className="plan-step__details">
          <summary>Chi tiết</summary>
          <span>{VERIFICATION_LABEL[evidence]}</span>
        </details>
      )}
    </li>
  );
}
