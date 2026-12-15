import { useEffect, useLayoutEffect, useMemo, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { ArrowDown, MessageSquarePlus, Send, Sparkles } from "lucide-react";
import { PlanCard } from "../components/PlanCard";
import { PreferencesPanel } from "../components/PreferencesPanel";
import { useHome } from "../home/HomeProvider";
import { quotaDetailLines, quotaLine, quotaView, quotaWaitNote, suggestCommands } from "../home/assistantPlan";
import { outstandingPlans, useAssistant } from "../home/useAssistant";
import { useViewportFill } from "../home/useViewportFill";
import { isNearBottom } from "../home/chatScroll";

const MAX_MESSAGE_LENGTH = 500;
const MAX_COMPOSER_PX = 160;

interface Props {
  /** True while the assistant tab is shown (the page stays mounted when hidden). */
  active: boolean;
  onOpenHistory: () => void;
}

/** Vietnamese assistant, laid out as a chat: the thread scrolls on its own and the composer stays
 *  at the bottom of the visible viewport. It plans only; the person confirms before anything runs,
 *  and the server rechecks the policy before any device is touched. */
export function AssistantPage({ active, onOpenHistory }: Props) {
  const { home, role, devices, csrfToken } = useHome();
  const assistant = useAssistant(home.id, csrfToken);
  const [draft, setDraft] = useState("");
  const [atBottom, setAtBottom] = useState(true);
  const [unseen, setUnseen] = useState(false);
  const [preferencesOpen, setPreferencesOpen] = useState(false);
  const suggestions = useMemo(() => suggestCommands(devices), [devices]);
  const pageRef = useRef<HTMLDivElement>(null);
  const threadRef = useRef<HTMLElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const atBottomRef = useRef(true);
  const forceScroll = useRef(false);
  useViewportFill(pageRef, active);

  const scrollToLatest = (smooth: boolean) => {
    const thread = threadRef.current;
    if (thread === null) return;
    thread.scrollTo({ top: thread.scrollHeight, behavior: smooth ? "smooth" : "auto" });
    setUnseen(false);
  };

  // New content: follow it when the reader is at the bottom (or just sent a message); otherwise
  // keep their place and offer the jump button.
  const contentKey = `${assistant.entries.length}:${assistant.sending}`;
  useLayoutEffect(() => {
    if (assistant.entries.length === 0) return;
    if (forceScroll.current || atBottomRef.current) {
      forceScroll.current = false;
      scrollToLatest(false);
    } else {
      setUnseen(true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [contentKey]);

  // Coming back to the tab: the viewport may have changed; keep the latest message in view.
  useEffect(() => {
    if (active && atBottomRef.current) scrollToLatest(false);
  }, [active]);

  // The allowance is shared with other visitors and other tabs, so reload it when the tab is shown.
  const wasActive = useRef(active);
  useEffect(() => {
    if (active && !wasActive.current) void assistant.refreshQuota();
    wasActive.current = active;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active]);

  const onThreadScroll = () => {
    const thread = threadRef.current;
    if (thread === null) return;
    const near = isNearBottom(thread.scrollTop, thread.clientHeight, thread.scrollHeight);
    atBottomRef.current = near;
    setAtBottom(near);
    if (near) setUnseen(false);
  };

  // The composer grows with its text up to a limit, then scrolls inside itself.
  useLayoutEffect(() => {
    const input = inputRef.current;
    if (input === null) return;
    input.style.height = "auto";
    input.style.height = `${Math.min(input.scrollHeight, MAX_COMPOSER_PX)}px`;
  }, [draft]);

  const blocked = assistant.blockedUntil !== null;
  const canSend = draft.trim().length > 0 && !assistant.sending && !blocked;

  const submit = (text: string) => {
    // A second Enter or click while a request is in flight is ignored, never queued.
    if (!text.trim() || assistant.sending || blocked) return;
    forceScroll.current = true;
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

  const startOver = () => {
    void assistant.newConversation();
    setDraft("");
    atBottomRef.current = true;
    setAtBottom(true);
    setUnseen(false);
    inputRef.current?.focus();
  };

  const allowance = quotaLine(assistant.quota);
  const quotaOn = assistant.quota !== null && assistant.quota.enabled;
  const waitNote = assistant.quota !== null && quotaOn ? quotaWaitNote(assistant.quota) : null;
  const detailLines = assistant.quota !== null && quotaOn ? quotaDetailLines(assistant.quota) : [];
  const quotaEmpty = !(assistant.quota !== null && quotaOn && quotaView(assistant.quota).availableToday > 0);
  const empty = assistant.entries.length === 0;

  return (
    <div className="page assistant-page" ref={pageRef}>
      <header className="assistant-page__head">
        <div className="assistant-page__title">
          <h1 className="page-title">Trợ lý</h1>
          <p className="page-sub">Bạn luôn xác nhận trước khi trợ lý thực hiện.</p>
        </div>
        {role !== "guest" ? (
          <button
            type="button"
            className="button"
            aria-expanded={preferencesOpen}
            onClick={() => setPreferencesOpen((open) => !open)}
          >
            <span>Sở thích của tôi</span>
          </button>
        ) : null}
        <button
          type="button"
          className="button"
          onClick={startOver}
          disabled={empty && !assistant.sending}
          title="Bắt đầu cuộc trò chuyện mới; các kế hoạch đang chờ sẽ bị hủy"
        >
          <MessageSquarePlus size={16} aria-hidden="true" /> <span>Cuộc trò chuyện mới</span>
        </button>
      </header>

      {preferencesOpen && role !== "guest" ? (
        <PreferencesPanel homeId={home.id} role={role} csrfToken={csrfToken} />
      ) : null}

      <div className="assistant">
        <div className="assistant__viewport">
        <section
          className="assistant__thread"
          aria-label="Cuộc trò chuyện"
          aria-live="polite"
          ref={threadRef}
          onScroll={onThreadScroll}
          tabIndex={0}
        >
          {empty && (
            <div className="assistant__empty">
              <Sparkles size={28} aria-hidden="true" />
              <p>Thử một yêu cầu, ví dụ:</p>
              <p className="assistant__example">“Bật điều hòa và đặt nhiệt độ 27 độ.”</p>
              {suggestions.length > 0 && (
                <ul className="assistant__suggestions" aria-label="Gợi ý yêu cầu">
                  {suggestions.map((suggestion) => (
                    <li key={suggestion}>
                      <button
                        type="button"
                        className="chip"
                        disabled={assistant.sending}
                        onClick={() => {
                          setDraft(suggestion);
                          inputRef.current?.focus();
                        }}
                      >
                        {suggestion}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
          {assistant.entries.map((entry, index) =>
            entry.kind === "user" ? (
              <div key={entry.id} className="assistant__bubble assistant__bubble--user">
                <p>{entry.text}</p>
              </div>
            ) : (
              <div key={entry.id} className="assistant__bubble assistant__bubble--assistant">
                <PlanCard
                  entry={entry}
                  role={role}
                  now={assistant.now}
                  outstanding={outstandingPlans(assistant.entries, entry.id)}
                  onRun={(target, options) => void assistant.run(target, options)}
                  onReject={(target) => void assistant.reject(target)}
                  // Only the latest turn may answer the withdrawal question: an old question is answered.
                  isLatest={index === assistant.entries.length - 1}
                  onSend={(text) => void assistant.send(text)}
                  onOpenHistory={onOpenHistory}
                />
              </div>
            ),
          )}
          {assistant.sending && (
            <p className="assistant__status" role="status">
              Đang lập kế hoạch…
            </p>
          )}
        </section>

        {(!atBottom || unseen) && !empty && (
          <button type="button" className="assistant__jump" onClick={() => scrollToLatest(true)}>
            <ArrowDown size={16} aria-hidden="true" /> {unseen ? "Tin nhắn mới" : "Tin nhắn mới nhất"}
          </button>
        )}
        </div>

        <form className="assistant__composer" onSubmit={onSubmit}>
          <label className="visually-hidden" htmlFor="assistant-input">
            Yêu cầu của bạn
          </label>
          <span id="assistant-input-hint" className="visually-hidden">
            Enter để gửi, Shift+Enter để xuống dòng.
          </span>
          <textarea
            id="assistant-input"
            ref={inputRef}
            lang="vi"
            rows={1}
            maxLength={MAX_MESSAGE_LENGTH}
            placeholder="Nhập yêu cầu…"
            aria-describedby="assistant-input-hint"
            value={draft}
            enterKeyHint="send"
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={onKeyDown}
          />
          <button type="submit" className="button button--primary" disabled={!canSend} aria-label="Gửi">
            <Send size={16} aria-hidden="true" /> <span className="assistant__send-text">Gửi</span>
          </button>
        </form>
        {detailLines.length > 0 && (
          <details className="assistant__quota-detail">
            <summary>Chi tiết hạn mức</summary>
            <ul>
              {detailLines.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          </details>
        )}
        <p className="assistant__meta">
          {allowance !== null && (
            <span
              className={quotaEmpty ? "assistant__quota assistant__quota--empty" : "assistant__quota"}
              role="status"
            >
              {allowance}
            </span>
          )}
          {waitNote !== null && <span className="assistant__quota assistant__quota--empty">{waitNote}</span>}
          {blocked && (
            <span className="assistant__quota assistant__quota--empty" role="status">
              Tạm khóa gửi tới khi hết thời gian chờ hạn mức.
            </span>
          )}
          <span className="assistant__privacy">Cuộc trò chuyện chỉ có trong phiên này và mất khi tải lại trang.</span>
        </p>
      </div>
    </div>
  );
}
