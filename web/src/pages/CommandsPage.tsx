import { useState } from "react";
import { ApiError } from "../api/client";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { useHome } from "../home/HomeProvider";
import type { TrackedCommand } from "../home/commandTracking";
import { isTerminal } from "../home/commandTracking";
import { COMMAND_STATUS_LABEL, CAPABILITY_LABEL, VERIFICATION_LABEL, formatValue, reasonText } from "../home/labels";

export function CommandsPage() {
  const { commands, devices, role, confirmCommand } = useHome();
  const [deciding, setDeciding] = useState<{ command: TrackedCommand; approve: boolean } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const deviceName = (id: string) => devices.find((d) => d.id === id)?.name ?? id;

  const decide = async (command: TrackedCommand, approve: boolean) => {
    setNotice(null);
    try {
      const record = await confirmCommand(command.id, approve);
      setNotice(`Lệnh: ${COMMAND_STATUS_LABEL[record.status]}.`);
    } catch (error) {
      setNotice(error instanceof ApiError ? error.message : "Không xử lý được xác nhận. Hãy thử lại.");
    }
  };

  return (
    <div className="page">
      <section className="card" aria-labelledby="history-title">
        <h2 id="history-title">Lịch sử lệnh</h2>
        <p className="muted small">
          Trạng thái lấy từ máy chủ. "Chưa xác minh" nghĩa là chưa đủ bằng chứng thiết bị đã đổi trạng thái; không có nghĩa là lệnh thất bại.
        </p>
        {notice !== null && <p className="page-note" role="status">{notice}</p>}
        {commands.length === 0 ? (
          <p className="muted">Chưa có lệnh nào trong phiên này hoặc trong luồng trực tiếp.</p>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">Thiết bị</th>
                  <th scope="col">Yêu cầu</th>
                  <th scope="col">Trạng thái</th>
                  <th scope="col">Ghi chú</th>
                  <th scope="col">Thao tác</th>
                </tr>
              </thead>
              <tbody>
                {commands.map((command) => (
                  <tr key={command.id}>
                    <td>{deviceName(command.deviceId)}</td>
                    <td>
                      {CAPABILITY_LABEL[command.capability]} → {formatValue(command.capability, command.value)}
                    </td>
                    <td>{COMMAND_STATUS_LABEL[command.status]}</td>
                    <td className="small">
                      {command.reasonCodes.length > 0
                        ? command.reasonCodes.map((code, index) => reasonText(code, command.reasonMessages[index])).join(" ")
                        : command.verification !== null
                          ? VERIFICATION_LABEL[command.verification]
                          : "—"}
                    </td>
                    <td>
                      {command.status === "awaiting_confirmation" && role === "owner" && (
                        <span className="row-actions">
                          <button type="button" className="button button--primary" onClick={() => setDeciding({ command, approve: true })}>
                            Duyệt
                          </button>
                          <button type="button" className="button" onClick={() => setDeciding({ command, approve: false })}>
                            Từ chối
                          </button>
                        </span>
                      )}
                      {command.status === "awaiting_confirmation" && role !== "owner" && (
                        <span className="muted small">Chờ chủ nhà</span>
                      )}
                      {isTerminal(command) && <span className="muted small">Đã đóng</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {deciding !== null && (
        <ConfirmDialog
          title={deciding.approve ? "Duyệt lệnh?" : "Từ chối lệnh?"}
          body={`${deviceName(deciding.command.deviceId)}: ${CAPABILITY_LABEL[deciding.command.capability]} → ${formatValue(deciding.command.capability, deciding.command.value)}.`}
          confirmLabel={deciding.approve ? "Duyệt" : "Từ chối"}
          onCancel={() => setDeciding(null)}
          onConfirm={() => {
            const target = deciding;
            setDeciding(null);
            void decide(target.command, target.approve);
          }}
        />
      )}
    </div>
  );
}
