import type { CommandStatus } from "../api/types";

export const HISTORY_PAGE_SIZES = [10, 20, 50] as const;
export type HistoryPageSize = (typeof HISTORY_PAGE_SIZES)[number];

export type HistoryRangeKey = "all" | "today" | "last_7_days" | "last_30_days" | "custom";
export type HistorySortKey = "newest" | "oldest";

/** Everything the history page can filter or page by. Mirrors the query of GET command-history. */
export interface HistoryFilters {
  search: string;
  status: CommandStatus | "";
  deviceId: string;
  roomId: string;
  range: HistoryRangeKey;
  /** ISO calendar dates (YYYY-MM-DD), read only when range is "custom". */
  dateFrom: string;
  dateTo: string;
  sort: HistorySortKey;
  pageSize: HistoryPageSize;
  page: number;
}

export const DEFAULT_HISTORY_FILTERS: HistoryFilters = {
  search: "",
  status: "",
  deviceId: "",
  roomId: "",
  range: "all",
  dateFrom: "",
  dateTo: "",
  sort: "newest",
  pageSize: 20,
  page: 1,
};

export const HISTORY_RANGE_LABEL: Record<HistoryRangeKey, string> = {
  all: "Mọi thời điểm",
  today: "Hôm nay",
  last_7_days: "7 ngày qua",
  last_30_days: "30 ngày qua",
  custom: "Khoảng tùy chọn",
};

export const HISTORY_SORT_LABEL: Record<HistorySortKey, string> = {
  newest: "Mới nhất trước",
  oldest: "Cũ nhất trước",
};

/** Message for an incomplete or reversed custom range, or null when the range is usable. */
export function customRangeError(dateFrom: string, dateTo: string): string | null {
  if (dateFrom === "" || dateTo === "") return "Chọn đủ ngày bắt đầu và ngày kết thúc.";
  if (dateFrom > dateTo) return "Ngày bắt đầu phải trước hoặc trùng ngày kết thúc.";
  return null;
}

/** Query string for the server. Defaults are omitted so the URL stays short and readable. */
export function buildHistoryParams(filters: HistoryFilters): URLSearchParams {
  const params = new URLSearchParams();
  params.set("page", String(filters.page));
  params.set("page_size", String(filters.pageSize));
  if (filters.sort !== "newest") params.set("sort", filters.sort);
  const search = filters.search.trim();
  if (search !== "") params.set("q", search);
  if (filters.status !== "") params.set("status", filters.status);
  if (filters.deviceId !== "") params.set("device_id", filters.deviceId);
  if (filters.roomId !== "") params.set("room_id", filters.roomId);
  if (filters.range !== "all") params.set("range", filters.range);
  if (filters.range === "custom") {
    params.set("from", filters.dateFrom);
    params.set("to", filters.dateTo);
  }
  return params;
}

/** Changing any filter or the page size returns to page 1. Only paging keeps the page. */
export function changeHistoryFilters(
  current: HistoryFilters,
  patch: Partial<HistoryFilters>,
): HistoryFilters {
  const pagingOnly = Object.keys(patch).every((key) => key === "page");
  return { ...current, ...patch, page: pagingOnly ? (patch.page ?? current.page) : 1 };
}

export function hasActiveHistoryFilters(filters: HistoryFilters): boolean {
  return (
    filters.search.trim() !== "" ||
    filters.status !== "" ||
    filters.deviceId !== "" ||
    filters.roomId !== "" ||
    filters.range !== "all" ||
    filters.sort !== "newest" ||
    filters.pageSize !== DEFAULT_HISTORY_FILTERS.pageSize
  );
}

/** "Hiển thị 11–12 trong 12 lệnh" for a page of results. */
export function describeHistoryPage(page: number, pageSize: number, total: number): string {
  if (total === 0) return "Không có lệnh nào khớp bộ lọc.";
  const first = (page - 1) * pageSize + 1;
  if (first > total) return "Trang này không có lệnh.";
  const last = Math.min(page * pageSize, total);
  return `Hiển thị ${first}–${last} trong ${total} lệnh.`;
}
