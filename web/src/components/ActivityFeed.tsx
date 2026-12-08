import { useHome } from "../home/HomeProvider";
import { COMMAND_STATUS_LABEL, CAPABILITY_LABEL, VERIFICATION_LABEL, formatValue, reasonText } from "../home/labels";

const MAX_ITEMS = 6;

/** Recent commands from the server-backed history. Shows the status the server reported, nothing more. */
export function ActivityFeed() {
  const { commands, devices } = useHome();
  const recent = commands.slice(0, MAX_ITEMS);
  const nameOf = (id: string) => devices.find((d) => d.id === id)?.name ?? id;

  return (
    <section className="card activity" aria-labelledby="activity-title">
      <div className="section-head">
        <h2 id="activity-title">Hoạt động gần đây</h2>
        <p className="muted small">Trạng thái do máy chủ báo về. Lệnh đang chờ không được tính là thành công.</p>
      </div>
      {recent.length === 0 ? (
        <p className="muted">Chưa có lệnh nào trong phiên này.</p>
      ) : (
        <ol className="activity__list">
          {recent.map((command) => (
            <li key={command.id} className="activity__item">
              <span className="activity__time small muted">
                {new Date(command.updatedAt).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" })}
              </span>
              <span className="activity__text">
                <strong>{nameOf(command.deviceId)}</strong> · {CAPABILITY_LABEL[command.capability]}:{" "}
                {formatValue(command.capability, command.value)}
              </span>
              <span className="activity__status">
                {COMMAND_STATUS_LABEL[command.status]}
                {command.verification !== null && ` · ${VERIFICATION_LABEL[command.verification]}`}
                {command.reasonCodes.length > 0 &&
                  ` · ${command.reasonCodes.map((code, i) => reasonText(code, command.reasonMessages[i])).join(" ")}`}
              </span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
