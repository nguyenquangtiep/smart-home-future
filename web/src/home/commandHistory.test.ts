import { describe, expect, it } from "vitest";
import {
  DEFAULT_HISTORY_FILTERS,
  buildHistoryParams,
  changeHistoryFilters,
  customRangeError,
  describeHistoryPage,
  hasActiveHistoryFilters,
} from "./commandHistory";

describe("buildHistoryParams", () => {
  it("sends only the page and page size when every filter has its default", () => {
    expect(buildHistoryParams(DEFAULT_HISTORY_FILTERS).toString()).toBe("page=1&page_size=20");
  });

  it("maps each filter to the server parameter name", () => {
    const params = buildHistoryParams({
      ...DEFAULT_HISTORY_FILTERS,
      search: "  đèn  ",
      status: "failed",
      deviceId: "dev-living-light",
      roomId: "room-living",
      range: "last_7_days",
      sort: "oldest",
      pageSize: 50,
      page: 3,
    });
    expect(params.get("q")).toBe("đèn");
    expect(params.get("status")).toBe("failed");
    expect(params.get("device_id")).toBe("dev-living-light");
    expect(params.get("room_id")).toBe("room-living");
    expect(params.get("range")).toBe("last_7_days");
    expect(params.get("sort")).toBe("oldest");
    expect(params.get("page_size")).toBe("50");
    expect(params.get("page")).toBe("3");
  });

  it("sends the custom dates only with the custom range", () => {
    const withDates = { ...DEFAULT_HISTORY_FILTERS, dateFrom: "2026-12-01", dateTo: "2026-12-03" };
    expect(buildHistoryParams(withDates).has("from")).toBe(false);
    const custom = buildHistoryParams({ ...withDates, range: "custom" });
    expect(custom.get("from")).toBe("2026-12-01");
    expect(custom.get("to")).toBe("2026-12-03");
  });

  it("treats a blank search as no search", () => {
    expect(buildHistoryParams({ ...DEFAULT_HISTORY_FILTERS, search: "   " }).has("q")).toBe(false);
  });
});

describe("changeHistoryFilters", () => {
  it("returns to the first page when a filter changes", () => {
    const onPageFive = { ...DEFAULT_HISTORY_FILTERS, page: 5 };
    expect(changeHistoryFilters(onPageFive, { status: "succeeded" }).page).toBe(1);
    expect(changeHistoryFilters(onPageFive, { pageSize: 10 }).page).toBe(1);
  });

  it("keeps the filters and moves only the page when paging", () => {
    const filtered = { ...DEFAULT_HISTORY_FILTERS, status: "failed" as const, page: 1 };
    const next = changeHistoryFilters(filtered, { page: 2 });
    expect(next).toEqual({ ...filtered, page: 2 });
  });
});

describe("customRangeError", () => {
  it("asks for both dates", () => {
    expect(customRangeError("", "2026-12-03")).not.toBeNull();
    expect(customRangeError("2026-12-01", "")).not.toBeNull();
  });

  it("refuses a range that ends before it starts and accepts a single day", () => {
    expect(customRangeError("2026-12-03", "2026-12-01")).not.toBeNull();
    expect(customRangeError("2026-12-01", "2026-12-01")).toBeNull();
  });
});

describe("hasActiveHistoryFilters", () => {
  it("is false for the defaults and true once any filter differs", () => {
    expect(hasActiveHistoryFilters(DEFAULT_HISTORY_FILTERS)).toBe(false);
    expect(hasActiveHistoryFilters({ ...DEFAULT_HISTORY_FILTERS, search: "abc" })).toBe(true);
    expect(hasActiveHistoryFilters({ ...DEFAULT_HISTORY_FILTERS, pageSize: 50 })).toBe(true);
    expect(hasActiveHistoryFilters({ ...DEFAULT_HISTORY_FILTERS, search: "   " })).toBe(false);
  });
});

describe("describeHistoryPage", () => {
  it("states the visible range of the page", () => {
    expect(describeHistoryPage(1, 10, 12)).toBe("Hiển thị 1–10 trong 12 lệnh.");
    expect(describeHistoryPage(2, 10, 12)).toBe("Hiển thị 11–12 trong 12 lệnh.");
  });

  it("explains an empty result and a page beyond the last one", () => {
    expect(describeHistoryPage(1, 10, 0)).toBe("Không có lệnh nào khớp bộ lọc.");
    expect(describeHistoryPage(3, 10, 12)).toBe("Trang này không có lệnh.");
  });
});
