import { useEffect, useMemo, useState } from "react";
import type { CommandRecord } from "../api/types";
import { ApiError } from "../api/client";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { useHome } from "../home/HomeProvider";
import {
  DEFAULT_HISTORY_FILTERS,
  HISTORY_PAGE_SIZES,
  HISTORY_RANGE_LABEL,
  HISTORY_SORT_LABEL,
  buildHistoryParams,
  changeHistoryFilters,
  customRangeError,
  describeHistoryPage,
  hasActiveHistoryFilters,
  type HistoryFilters,
  type HistoryPageSize,
  type HistoryRangeKey,
  type HistorySortKey,
} from "../home/commandHistory";
import { fromRecord, isTerminal } from "../home/commandTracking";
import { useCommandHistory, useDebouncedValue, type CommandHistoryState } from "../home/useCommandHistory";
import {
  CAPABILITY_LABEL,
  COMMAND_STATUS_LABEL,
  VERIFICATION_LABEL,
  formatValue,
  reasonText,
} from "../home/labels";
import type { CommandHistoryPage } from "../api/types";

const SEARCH_DEBOUNCE_MS = 300;
const FALLBACK_TIMEZONE = "Asia/Ho_Chi_Minh";
const STATUS_OPTIONS = Object.keys(COMMAND_STATUS_LABEL) as (keyof typeof COMMAND_STATUS_LABEL)[];

export function CommandsPage() {
  const { role } = useHome();
  if (role === "guest") {
    return (
      <div className="page">
        <section className="card" aria-labelledby="history-title">
          <h2 id="history-title">Lịch sử lệnh</h2>
          <p className="muted">
            Khách không xem được lịch sử lệnh của nhà. Trạng thái thiết bị vẫn hiển thị ở trang Tổng quan.
          </p>
        </section>
      </div>
    );
  }
  return <HistoryPanel />;
}

function HistoryPanel() {
  const { home, devices, commands, confirmCommand, role } = useHome();
  const [filters, setFilters] = useState<HistoryFilters>(DEFAULT_HISTORY_FILTERS);
  const [searchInput, setSearchInput] = useState("");
  const [reloads, setReloads] = useState(0);
  const [deciding, setDeciding] = useState<{ command: CommandRecord; approve: boolean } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // The search box waits for a pause in typing before it changes the query.
  const debouncedSearch = useDebouncedValue(searchInput, SEARCH_DEBOUNCE_MS);
  useEffect(() => {
    setFilters((current) =>
      current.search === debouncedSearch.trim() ? current : changeHistoryFilters(current, { search: debouncedSearch }),
    );
  }, [debouncedSearch]);

  const rangeError = filters.range === "custom" ? customRangeError(filters.dateFrom, filters.dateTo) : null;
  const params = useMemo(() => buildHistoryParams(filters), [filters]);
  // Live changes to commands of this session refresh the page, as do a retry or a decision.
  const liveSignature = useMemo(() => commands.map((c) => `${c.id}:${c.status}`).join("|"), [commands]);
  const state = useCommandHistory(home.id, params, `${liveSignature}#${reloads}`, rangeError === null);

  const deviceName = (id: string) => devices.find((d) => d.id === id)?.name ?? id;
  const shown: CommandHistoryPage | null = state.status === "ready" ? state.page : previousPage(state);
  const timezone = shown?.timezone ?? FALLBACK_TIMEZONE;

  const update = (patch: Partial<HistoryFilters>) => setFilters((current) => changeHistoryFilters(current, patch));

  const decide = async (command: CommandRecord, approve: boolean) => {
    setNotice(null);
    try {
      const record = await confirmCommand(command.id, approve);
      setNotice(`Lệnh: ${COMMAND_STATUS_LABEL[record.status]}.`);
      setReloads((n) => n + 1);
    } catch (error) {
      setNotice(error instanceof ApiError ? error.message : "Không xử lý được xác nhận. Hãy thử lại.");
    }
  };

  const totalPages = shown?.total_pages ?? 1;

  return (
    <div className="page">
      <section className="card" aria-labelledby="history-title">
        <div className="history-head">
          <h2 id="history-title">Lịch sử lệnh</h2>
          {hasActiveHistoryFilters(filters) || searchInput !== "" ? (
            <button
              type="button"
              className="button"
              onClick={() => {
                setSearchInput("");
                setFilters(DEFAULT_HISTORY_FILTERS);
              }}
            >
              Xóa bộ lọc
            </button>
          ) : null}
        </div>
        <p className="muted small">
          Trạng thái lấy từ máy chủ. "Chưa xác minh" nghĩa là chưa đủ bằng chứng thiết bị đã đổi trạng thái; không có nghĩa là lệnh thất bại.
        </p>

        <form className="history-filters" role="search" onSubmit={(event) => event.preventDefault()}>
          <label className="history-field history-field--search">
            <span>Tìm kiếm</span>
            <input
              type="search"
              value={searchInput}
              placeholder="Mã lệnh, tên thiết bị, thao tác"
              maxLength={80}
              onChange={(event) => setSearchInput(event.target.value)}
            />
          </label>
          <label className="history-field">
            <span>Trạng thái</span>
            <select value={filters.status} onChange={(e) => update({ status: e.target.value as HistoryFilters["status"] })}>
              <option value="">Tất cả</option>
              {STATUS_OPTIONS.map((status) => (
                <option key={status} value={status}>
                  {COMMAND_STATUS_LABEL[status]}
                </option>
              ))}
            </select>
          </label>
          <label className="history-field">
            <span>Thiết bị</span>
            <select value={filters.deviceId} onChange={(e) => update({ deviceId: e.target.value })}>
              <option value="">Tất cả</option>
              {devices.map((device) => (
                <option key={device.id} value={device.id}>
                  {device.name}
                </option>
              ))}
            </select>
          </label>
          <label className="history-field">
            <span>Phòng</span>
            <select value={filters.roomId} onChange={(e) => update({ roomId: e.target.value })}>
              <option value="">Tất cả</option>
              {home.rooms.map((room) => (
                <option key={room.id} value={room.id}>
                  {room.name}
                </option>
              ))}
            </select>
          </label>
          <label className="history-field">
            <span>Thời gian</span>
            <select value={filters.range} onChange={(e) => update({ range: e.target.value as HistoryRangeKey })}>
              {(Object.keys(HISTORY_RANGE_LABEL) as HistoryRangeKey[]).map((key) => (
                <option key={key} value={key}>
                  {HISTORY_RANGE_LABEL[key]}
                </option>
              ))}
            </select>
          </label>
          {filters.range === "custom" && (
            <>
              <label className="history-field">
                <span>Từ ngày</span>
                <input type="date" value={filters.dateFrom} onChange={(e) => update({ dateFrom: e.target.value })} />
              </label>
              <label className="history-field">
                <span>Đến ngày</span>
                <input type="date" value={filters.dateTo} onChange={(e) => update({ dateTo: e.target.value })} />
              </label>
            </>
          )}
          <label className="history-field">
            <span>Sắp xếp</span>
            <select value={filters.sort} onChange={(e) => update({ sort: e.target.value as HistorySortKey })}>
              {(Object.keys(HISTORY_SORT_LABEL) as HistorySortKey[]).map((key) => (
                <option key={key} value={key}>
                  {HISTORY_SORT_LABEL[key]}
                </option>
              ))}
            </select>
          </label>
        </form>

        {rangeError !== null && <p className="page-note" role="alert">{rangeError}</p>}
        {notice !== null && <p className="page-note" role="status">{notice}</p>}

        <p className="history-summary small muted" role="status" aria-live="polite">
          {state.status === "error" || shown === null
            ? state.status === "error" ? "" : "Đang tải lịch sử…"
            : `${describeHistoryPage(shown.page, shown.page_size, shown.total)} Múi giờ: ${timezone}.`}
        </p>

        {state.status === "error" && (
          <div className="history-error" role="alert">
            <p>{state.message}</p>
            <button type="button" className="button" onClick={() => setReloads((n) => n + 1)}>
              Thử lại
            </button>
          </div>
        )}

        {shown !== null && shown.items.length > 0 && (
          <div
            className={`table-wrap history-wrap${state.status === "loading" ? " history-wrap--busy" : ""}`}
            aria-busy={state.status === "loading"}
          >
            <table className="table history-table">
              <thead>
                <tr>
                  <th scope="col">Thời điểm</th>
                  <th scope="col">Thiết bị</th>
                  <th scope="col">Yêu cầu</th>
                  <th scope="col">Trạng thái</th>
                  <th scope="col">Ghi chú</th>
                  <th scope="col">Mã lệnh</th>
                  <th scope="col">Thao tác</th>
                </tr>
              </thead>
              <tbody>
                {shown.items.map((command) => (
                  <tr key={command.id}>
                    <td data-label="Thời điểm">{formatTime(command.created_at, timezone)}</td>
                    <td data-label="Thiết bị">{deviceName(command.device_id)}</td>
                    <td data-label="Yêu cầu">
                      {CAPABILITY_LABEL[command.capability]} → {formatValue(command.capability, command.value)}
                    </td>
                    <td data-label="Trạng thái">{COMMAND_STATUS_LABEL[command.status]}</td>
                    <td data-label="Ghi chú" className="small">
                      {command.reasons.length > 0
                        ? command.reasons.map((reason) => reasonText(reason.code, reason.message)).join(" ")
                        : command.verification !== null
                          ? VERIFICATION_LABEL[command.verification]
                          : "—"}
                    </td>
                    <td data-label="Mã lệnh">
                      <code title={command.id}>{command.id.slice(0, 8)}</code>
                    </td>
                    <td data-label="Thao tác">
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
                      {isTerminal(fromRecord(command)) && <span className="muted small">Đã đóng</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {state.status === "ready" && shown !== null && shown.items.length === 0 && (
          <p className="muted">
            {hasActiveHistoryFilters(filters) ? "Không có lệnh nào khớp bộ lọc." : "Chưa có lệnh nào trong nhà."}
          </p>
        )}

        {shown !== null && shown.total > 0 && (
          <nav className="history-pager" aria-label="Phân trang lịch sử">
            <label className="history-field history-field--compact">
              <span>Mỗi trang</span>
              <select
                value={filters.pageSize}
                onChange={(e) => update({ pageSize: Number(e.target.value) as HistoryPageSize })}
              >
                {HISTORY_PAGE_SIZES.map((size) => (
                  <option key={size} value={size}>
                    {size}
                  </option>
                ))}
              </select>
            </label>
            <button
              type="button"
              className="button"
              disabled={filters.page <= 1}
              onClick={() => update({ page: filters.page - 1 })}
            >
              Trang trước
            </button>
            <span className="small">
              Trang {shown.page} / {totalPages}
            </span>
            <button
              type="button"
              className="button"
              disabled={filters.page >= totalPages}
              onClick={() => update({ page: filters.page + 1 })}
            >
              Trang sau
            </button>
          </nav>
        )}
      </section>

      {deciding !== null && (
        <ConfirmDialog
          title={deciding.approve ? "Duyệt lệnh?" : "Từ chối lệnh?"}
          body={`${deviceName(deciding.command.device_id)}: ${CAPABILITY_LABEL[deciding.command.capability]} → ${formatValue(deciding.command.capability, deciding.command.value)}.`}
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

/** While a new page loads, the previous rows stay visible (dimmed) instead of flashing empty. */
function previousPage(state: CommandHistoryState): CommandHistoryPage | null {
  if (state.status === "loading") return state.previous;
  return null;
}

/** Formats an ISO UTC timestamp in the timezone the server used for the calendar filters. */
function formatTime(iso: string, timezone: string): string {
  try {
    return new Intl.DateTimeFormat("vi-VN", {
      timeZone: timezone,
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    }).format(new Date(iso));
  } catch {
    return iso;
  }
}
