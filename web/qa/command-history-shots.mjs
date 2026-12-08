// Browser check and screenshots of the command history page (paginated, filtered, responsive).
// Prerequisites: API on 127.0.0.1:8000 with dev identity, Vite on BASE, and at least one page of
// commands created by the member user. The auth session is stubbed in the browser only (see lib.mjs);
// data, filters and pagination go through the real API.
import { mkdirSync } from "node:fs";
import { BASE, launch, openSession } from "./lib.mjs";

const OUT = process.env.SHOTS_DIR ?? "../docs/08_quality_assurance/assets/command-history";
mkdirSync(OUT, { recursive: true });

const results = [];
const check = (name, ok, detail = "") => {
  results.push({ name, ok });
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? `  (${detail})` : ""}`);
};

const todayInVietnam = new Intl.DateTimeFormat("en-CA", {
  timeZone: "Asia/Ho_Chi_Minh",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
}).format(new Date());

async function openHistory(page) {
  await page.goto(BASE);
  await page
    .locator('nav[aria-label="Điều hướng chính"]:visible button', { hasText: "Lịch sử" })
    .first()
    .click();
  await page.locator("#history-title").waitFor();
}

const summary = (page) => page.locator(".history-summary");
const summaryText = async (page) => (await summary(page).innerText()).trim();
async function waitSummary(page, expected) {
  await page.waitForFunction(
    (text) => document.querySelector(".history-summary")?.textContent?.includes(text),
    expected,
    { timeout: 10000 },
  );
}

const browser = await launch();
const errors = [];
try {
  // ---- Desktop -----------------------------------------------------------------------------
  const desktop = await openSession(browser, "member", { width: 1440, height: 900 });
  desktop.page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(msg.text());
  });
  await openHistory(desktop.page);
  await waitSummary(desktop.page, "trong 27 lệnh");
  check("default page shows 1–20 of 27", (await summaryText(desktop.page)).includes("Hiển thị 1–20 trong 27 lệnh"));
  await desktop.page.screenshot({ path: `${OUT}/01-desktop-default.png`, fullPage: true });

  await desktop.page.getByRole("button", { name: "Trang sau" }).click();
  await waitSummary(desktop.page, "21–27");
  check("next page shows 21–27", true);
  await desktop.page.screenshot({ path: `${OUT}/02-desktop-page-2.png`, fullPage: true });

  await desktop.page.getByLabel("Thiết bị").selectOption("dev-living-light");
  await waitSummary(desktop.page, "trong 14 lệnh");
  const pageAfterFilter = await desktop.page.locator(".history-pager span.small").innerText();
  check("device filter resets to page 1 with 14 matches", pageAfterFilter.includes("Trang 1 /"), pageAfterFilter.trim());
  await desktop.page.screenshot({ path: `${OUT}/03-desktop-filter-device.png`, fullPage: true });

  await desktop.page.getByLabel("Thiết bị").selectOption("");
  await desktop.page.getByLabel("Tìm kiếm").fill("Đèn phòng ngủ");
  await waitSummary(desktop.page, "trong 6 lệnh");
  check("search by device name (debounced) finds 6 bedroom-light commands", true);

  await desktop.page.getByLabel("Tìm kiếm").fill("zzz-không-tồn-tại");
  await waitSummary(desktop.page, "Không có lệnh nào khớp bộ lọc");
  check("no-match search shows the empty message", true);
  await desktop.page.screenshot({ path: `${OUT}/04-desktop-empty-search.png`, fullPage: true });

  await desktop.page.getByLabel("Tìm kiếm").fill("");
  await desktop.page.getByLabel("Thời gian").selectOption("custom");
  await desktop.page.getByLabel("Từ ngày").fill(todayInVietnam);
  await desktop.page.getByLabel("Đến ngày").fill(todayInVietnam);
  await waitSummary(desktop.page, "trong 27 lệnh");
  check("custom range of today (Vietnam date) contains all 27", true);

  await desktop.page.getByLabel("Đến ngày").fill("2000-01-01");
  await desktop.page.getByText("Ngày bắt đầu phải trước").waitFor({ timeout: 5000 });
  check("reversed custom range is refused in the page, not sent", true);
  await desktop.page.screenshot({ path: `${OUT}/05-desktop-custom-range-error.png`, fullPage: true });

  await desktop.page.getByRole("button", { name: "Xóa bộ lọc" }).click();
  await waitSummary(desktop.page, "Hiển thị 1–20 trong 27 lệnh");
  check("clear filters restores the default view", true);

  await desktop.page.getByLabel("Mỗi trang").selectOption("50");
  await waitSummary(desktop.page, "Hiển thị 1–27 trong 27 lệnh");
  check("page size 50 shows all 27 on one page", true);
  await desktop.page.getByLabel("Mỗi trang").selectOption("10");
  await waitSummary(desktop.page, "Hiển thị 1–10 trong 27 lệnh");
  check("page size 10 shows 1–10", true);

  // Error state: the request fails, the page says so and offers a retry. The browser logs the
  // aborted request as a console error; that one injected error is dropped below, nothing else.
  const errorMark = errors.length;
  await desktop.context.route("**/command-history**", (route) => route.abort());
  await desktop.page.getByLabel("Thiết bị").selectOption("dev-living-tv");
  await desktop.page.getByText("Không tải được lịch sử lệnh").waitFor({ timeout: 10000 });
  check("failed request shows an error with retry", true);
  await desktop.context.unroute("**/command-history**");
  errors.splice(errorMark);
  await desktop.page.getByRole("button", { name: "Thử lại" }).click();
  await waitSummary(desktop.page, "trong 4 lệnh");
  check("retry loads the TV commands again", true);
  await desktop.context.close();

  // ---- Mobile (390 px) ---------------------------------------------------------------------
  const mobile = await openSession(browser, "member", { width: 390, height: 844 }, { mobile: true, scale: 2 });
  mobile.page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(msg.text());
  });
  await openHistory(mobile.page);
  await waitSummary(mobile.page, "trong 27 lệnh");
  const headVisible = await mobile.page.locator(".history-table thead").isVisible();
  const cellLabelVisible = await mobile.page.locator('.history-table td[data-label="Thiết bị"]').first().isVisible();
  check("mobile hides the table header and labels each cell", !headVisible && cellLabelVisible);
  const overflow = await mobile.page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  check("mobile has no horizontal page overflow", overflow <= 0, `overflow=${overflow}px`);
  await mobile.page.screenshot({ path: `${OUT}/06-mobile-list.png`, fullPage: true });
  await mobile.context.close();

  // ---- Guest: the History entry is not offered at all --------------------------------------
  const guest = await openSession(browser, "guest", { width: 1440, height: 900 });
  await guest.page.goto(BASE);
  await guest.page.locator('nav[aria-label="Điều hướng chính"]:visible').first().waitFor();
  const guestHasHistory = await guest.page
    .locator('nav[aria-label="Điều hướng chính"]:visible button', { hasText: "Lịch sử" })
    .count();
  check("guest navigation does not offer command history", guestHasHistory === 0);
  await guest.context.close();

  check("no browser console errors during the run", errors.length === 0, errors.slice(0, 3).join(" | "));
} finally {
  await browser.close();
}

const failed = results.filter((r) => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} checks passed`);
if (failed.length > 0) process.exitCode = 1;
