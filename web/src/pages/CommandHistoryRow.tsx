import type { HistoryCommandRecord, Role } from "../api/types";
import {
  COMMAND_SOURCE_HINT,
  COMMAND_SOURCE_LABEL,
  approvalText,
  approvalTrace,
  commandSource,
  historyAction,
  historyNotes,
  personLabel,
} from "../home/commandTrace";
import { COMMAND_STATUS_LABEL, VERIFICATION_LABEL, commandSentNote, commandText } from "../home/labels";

export interface CommandHistoryRowProps {
  command: HistoryCommandRecord;
  deviceName: string;
  time: string;
  role: Role;
  /** The signed-in user's ID, used only to label their own commands "Bạn". */
  viewerId: string | null;
  demoHome: boolean;
  onOpenApprovals: () => void;
}

/**
 * One row of the command history. "Nguồn & duyệt" keeps the source, the requester and the approval apart from the
 * execution result ("Trạng thái"), so a succeeded command can never read as still waiting for the owner.
 */
export function CommandHistoryRow({ command, deviceName, time, role, viewerId, demoHome, onOpenApprovals }: CommandHistoryRowProps) {
  const source = commandSource(command);
  const requester = personLabel(command.actor_id, viewerId, demoHome);
  const approval = approvalTrace(command);
  const notes = historyNotes(command);
  const action = historyAction(command.status, role);
  const sentNote = commandSentNote(command.status);

  return (
    <tr>
      <td data-label="Thời điểm">{time}</td>
      <td data-label="Thiết bị">{deviceName}</td>
      <td data-label="Yêu cầu">{commandText(command.capability, command.value)}</td>
      <td data-label="Nguồn & duyệt" className="small">
        <div className="history-trace">
          <span className="chip history-trace__source" title={COMMAND_SOURCE_HINT[source]}>
            {COMMAND_SOURCE_LABEL[source]}
          </span>
          <span>Người gửi: {requester.text}</span>
          <span className={approval.kind === "pending" ? "history-trace__pending" : undefined}>
            {approvalText(approval, viewerId, demoHome)}
          </span>
        </div>
      </td>
      <td data-label="Trạng thái">
        {COMMAND_STATUS_LABEL[command.status]}
        {/* M-06: a refused command is kept as a record, but it was never sent to the device. */}
        {sentNote !== null && <span className="small muted"> · {sentNote}</span>}
      </td>
      <td data-label="Ghi chú" className="small">
        {notes.length > 0 ? notes.join(" ") : "—"}
        {command.verification !== null && (
          <details className="activity__details">
            <summary>Chi tiết</summary>
            <span>{VERIFICATION_LABEL[command.verification]}</span>
          </details>
        )}
      </td>
      <td data-label="Mã lệnh">
        <code title={command.id}>{command.id.slice(0, 8)}</code>
      </td>
      <td data-label="Thao tác">
        {action === "open_approvals" && (
          <button type="button" className="link-button" onClick={onOpenApprovals}>
            Mở Phê duyệt
          </button>
        )}
        {action === "wait_for_owner" && <span className="muted small">Chờ chủ nhà duyệt</span>}
        {action === "in_progress" && <span className="muted small">Đang xử lý</span>}
        {action === "none" && <span className="muted small">Không có thao tác</span>}
      </td>
    </tr>
  );
}
