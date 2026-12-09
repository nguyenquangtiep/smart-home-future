import { useMemo, useState, type FormEvent, type KeyboardEvent } from "react";
import { Send, Sparkles } from "lucide-react";
import { PlanCard } from "../components/PlanCard";
import { useHome } from "../home/HomeProvider";
import { quotaLine, suggestCommands } from "../home/assistantPlan";
import type { Role } from "../api/types";
import { useAssistant, type ReplyEntry } from "../home/useAssistant";

const MAX_MESSAGE_LENGTH = 500;

interface Props {
  onOpenHistory: () => void;
}

/** Vietnamese assistant. It plans only: every plan waits for the person's approval, and the
 *  server rechecks the policy before any device is touched. */
export function AssistantPage({ onOpenHistory }: Props) {
  const { home, role, devices, csrfToken } = useHome();
  const assistant = useAssistant(home.id, csrfToken);
  const [draft, setDraft] = useState("");
  const suggestions = useMemo(() => suggestCommands(devices), [devices]);

  const submit = (text: string) => {
    if (assistant.sending || assistant.blockedUntil !== null) return;
    setDraft("");
    void assistant.send(text);
  };

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    submit(draft);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    // Enter sends; Shift+Enter starts a new line. Composition (IME) input is not sent early.
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit(draft);
    }
  };

  const blocked = assistant.blockedUntil !== null;
  const canSend = draft.trim().length > 0 && !assistant.sending && !blocked;
  const allowance = quotaLine(assistant.quota);

  return (
    <div className="page assistant-page">
      <header className="page-head">
        <div>
          <h1 className="page-title">Trợ lý</h1>
          <p className="page-sub">
            Nói hoặc gõ yêu cầu bằng tiếng Việt. Trợ lý chỉ lập kế hoạch; bạn duyệt rồi mới chạy.
          </p>
        </div>
      </header>

      <div className="assistant">
        <section className="assistant__thread" aria-label="Cuộc trò chuyện" aria-live="polite">
          {assistant.entries.length === 0 && (
            <div className="assistant__empty">
              <Sparkles size={28} aria-hidden="true" />
              <p>Thử một yêu cầu, ví dụ:</p>
              <p className="assistant__example">“Tắt đèn phòng khách và đặt điều hòa phòng ngủ ở 26 độ.”</p>
            </div>
          )}
          {assistant.entries.map((entry) =>
            entry.kind === "user" ? (
              <div key={entry.id} className="assistant__bubble assistant__bubble--user">
                <p>{entry.text}</p>
              </div>
            ) : (
              <ReplyView
                key={entry.id}
                entry={entry}
                role={role}
                now={assistant.now}
                onApprove={assistant.approve}
                onReject={assistant.reject}
                onExecute={assistant.execute}
                onOpenHistory={onOpenHistory}
              />
            ),
          )}
          {assistant.sending && (
            <p className="assistant__status" role="status">
              Đang lập kế hoạch…
            </p>
          )}
        </section>

        {suggestions.length > 0 && (
          <ul className="assistant__suggestions" aria-label="Gợi ý yêu cầu">
            {suggestions.map((suggestion) => (
              <li key={suggestion}>
                <button
                  type="button"
                  className="chip"
                  disabled={assistant.sending}
                  onClick={() => setDraft(suggestion)}
                >
                  {suggestion}
                </button>
              </li>
            ))}
          </ul>
        )}

        {allowance !== null && (
          <p
            className={
              assistant.quota?.enabled && assistant.quota.today.remaining > 0
                ? "assistant__quota"
                : "assistant__quota assistant__quota--empty"
            }
            role="status"
          >
            {allowance}
          </p>
        )}
        {blocked && (
          <p className="assistant__quota assistant__quota--empty" role="status">
            Tạm khóa gửi cho tới khi hết thời gian chờ hạn mức.
          </p>
        )}

        <form className="assistant__composer" onSubmit={onSubmit}>
          <label className="visually-hidden" htmlFor="assistant-input">
            Yêu cầu của bạn
          </label>
          <textarea
            id="assistant-input"
            lang="vi"
            rows={2}
            maxLength={MAX_MESSAGE_LENGTH}
            placeholder="Nhập yêu cầu…"
            value={draft}
            disabled={assistant.sending}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={onKeyDown}
          />
          <button type="submit" className="button button--primary" disabled={!canSend}>
            <Send size={16} aria-hidden="true" /> <span>Gửi</span>
          </button>
        </form>
        <p className="assistant__privacy">
          Cuộc trò chuyện chỉ hiện trong phiên làm việc này và mất khi tải lại trang.
        </p>
      </div>
    </div>
  );
}

function ReplyView({
  entry,
  role,
  now,
  onApprove,
  onReject,
  onExecute,
  onOpenHistory,
}: {
  entry: ReplyEntry;
  role: Role;
  now: number;
  onApprove: (entry: ReplyEntry) => void;
  onReject: (entry: ReplyEntry) => void;
  onExecute: (entry: ReplyEntry) => void;
  onOpenHistory: () => void;
}) {
  // The card covers every planning outcome: a plan, a refusal, a question, or an unavailable model.
  return (
    <div className="assistant__bubble assistant__bubble--assistant">
      <PlanCard
        entry={entry}
        role={role}
        now={now}
        onApprove={onApprove}
        onReject={onReject}
        onExecute={onExecute}
        onOpenHistory={onOpenHistory}
      />
    </div>
  );
}
