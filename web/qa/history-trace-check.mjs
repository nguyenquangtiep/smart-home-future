// Browser check of the History page's "Nguồn & duyệt" column and state-aware notes (retest issues #6 and #7).
// Prerequisites: Vite on BASE_URL proxying /api to a local API started with SMARTHOME_DEV_IDENTITY_ENABLED=true.
// Only GET /command-history and the auth session are answered from synthetic fixtures below; home, devices and
// realtime come from the local API. No command, approval or device action is sent. Both URLs must be literal
// loopback http:// addresses, checked before the browser starts.
import { mkdirSync } from "node:fs";
import { launch } from "./lib.mjs";
import { confineContextToOrigin, guardLoopbackUrlsOrExit, startRunWatchdog } from "./loopbackGuard.mjs";

const { BASE_URL } = guardLoopbackUrlsOrExit({ BASE_URL: process.env.BASE_URL ?? "http://127.0.0.1:5199/" });
const OUT = process.env.OUT ?? "C:/tmp/history-trace-shots";
mkdirSync(OUT, { recursive: true });
startRunWatchdog(180000);

const ROLE_USER = { owner: "user-owner", member: "user-member", guest: "user-guest" };
// Synthetic, non-demo IDs: they must render masked, never raw.
const OTHER_PERSON = "a1b2c3d4-0000-4000-8000-00000000abcd";
const OTHER_APPROVER = "e5f6a7b8-0000-4000-8000-00000000ef01";
const CONFIRMATION_REQUIRED = {
  code: "CONFIRMATION_REQUIRED",
  message: "Thao tác trên Khóa cửa chính (security) cần chủ nhà xác nhận.",
};

let seq = 0;
function row(patch) {
  seq += 1;
  const minute = String(59 - seq).padStart(2, "0");
  return {
    id: `fixture-${String(seq).padStart(2, "0")}-0000-4000-8000-000000000000`,
    home_id: "home-demo",
    device_id: "dev-front-lock",
    capability: "lock",
    value: "unlocked",
    status: "succeeded",
    reasons: [],
    created_at: `2026-12-16T01:${minute}:00Z`,
    updated_at: `2026-12-16T01:${minute}:30Z`,
    dispatched_at: null,
    completed_at: `2026-12-16T01:${minute}:30Z`,
    confirmation_expires_at: null,
    confirmed_by: null,
    correlation_id: null,
    verification: null,
    verified_value: null,
    actor_id: "user-member",
    origin: "ui",
    source: "manual",
    ...patch,
  };
}

const FIXTURES = {
  completedUnlock: row({ reasons: [CONFIRMATION_REQUIRED], confirmed_by: "user-owner", verification: "correlated", verified_value: "unlocked" }),
  pending: row({ status: "awaiting_confirmation", reasons: [CONFIRMATION_REQUIRED], completed_at: null, confirmation_expires_at: "2026-12-16T02:30:00Z" }),
  refused: row({ status: "cancelled", reasons: [{ code: "REJECTED_BY_OWNER", message: "Chủ nhà đã từ chối." }], confirmed_by: "user-owner" }),
  expired: row({ status: "expired", reasons: [{ code: "CONFIRMATION_EXPIRED", message: "Hết hạn xác nhận." }] }),
  failedAfterApproval: row({ status: "failed", reasons: [{ code: "GATEWAY_ERROR", message: "Cổng thiết bị từ chối lệnh." }], confirmed_by: OTHER_APPROVER, actor_id: OTHER_PERSON }),
  legacyMissing: row({ reasons: [CONFIRMATION_REQUIRED], confirmed_by: null, verification: "state_match", verified_value: "unlocked" }),
  manualLight: row({ device_id: "dev-living-light", capability: "on_off", value: true, verification: "correlated", verified_value: true }),
  planStep: row({ device_id: "dev-bedroom-light", capability: "on_off", value: false, source: "assistant_plan", verification: "state_match", verified_value: false }),
  sceneStep: row({ device_id: "dev-living-curtain", capability: "position", value: 40, source: "scene", status: "timed_out", reasons: [{ code: "NOT_VERIFIED", message: "Thiết bị chưa báo trạng thái khớp lệnh trong thời gian chờ." }] }),
  automation: row({ device_id: "dev-living-ac", capability: "on_off", value: false, origin: "automation", source: "automation", actor_id: OTHER_PERSON }),
  legacyPayload: row({ device_id: "dev-living-tv", capability: "on_off", value: true, origin: undefined, actor_id: undefined, confirmed_by: undefined, source: undefined }),
};
const ITEMS = Object.values(FIXTURES);

const results = [];
const check = (name, ok, detail = "") => {
  results.push({ name, ok });
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? `  (${detail})` : ""}`);
};

async function openAs(browser, role, viewport, mobile = false) {
  const context = await browser.newContext({
    viewport,
    isMobile: mobile,
    hasTouch: mobile,
    deviceScaleFactor: mobile ? 2 : 1,
    extraHTTPHeaders: { "X-Dev-User": ROLE_USER[role] },
  });
  await confineContextToOrigin(context, BASE_URL.origin);
  await context.route("**/api/v1/auth/session", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        user: { id: ROLE_USER[role], email: `${ROLE_USER[role]}@dev.invalid`, display_name: role },
        homes: [{ id: "home-demo", name: "Nhà mẫu (giả lập)", role }],
        csrf_token: "dev-csrf",
      }),
    }),
  );
  const historyQueries = [];
  await context.route("**/api/v1/homes/home-demo/command-history**", (route) => {
    if (route.request().method() !== "GET") return route.abort();
    const url = new URL(route.request().url());
    historyQueries.push(url.search);
    const pageSize = Number(url.searchParams.get("page_size") ?? "20");
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ items: ITEMS, total: ITEMS.length, page: 1, page_size: pageSize, total_pages: 1, timezone: "Asia/Ho_Chi_Minh" }),
    });
  });
  // Nothing in this run may change state: any unsafe request fails the run.
  const unsafe = [];
  context.on("request", (request) => {
    if (!["GET", "HEAD", "OPTIONS"].includes(request.method())) unsafe.push(`${request.method()} ${request.url()}`);
  });
  const page = await context.newPage();
  const errors = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(msg.text());
  });
  return { context, page, errors, unsafe, historyQueries };
}

async function openHistory(page) {
  await page.goto(BASE_URL.href);
  const nav = page.locator('nav[aria-label="Điều hướng chính"]:visible');
  await nav.first().waitFor({ timeout: 20000 });
  const direct = nav.locator("button", { hasText: "Lịch sử" });
  if ((await direct.count()) === 0 || !(await direct.first().isVisible())) {
    await nav.locator("button", { hasText: "Thêm" }).first().click();
  }
  await page.locator("button:visible", { hasText: "Lịch sử" }).first().click();
  await page.locator("#history-title").waitFor();
  await page.waitForFunction(() => document.querySelectorAll(".history-table tbody tr").length > 0, null, { timeout: 15000 });
}

const rowFor = (page, fixture) => page.locator(".history-table tbody tr", { has: page.locator(`code[title="${fixture.id}"]`) });
const cell = (page, fixture, label) => rowFor(page, fixture).locator(`td[data-label="${label}"]`);
const text = async (locator) => (await locator.innerText()).replace(/\s+/g, " ").trim();

async function commonChecks(session, label) {
  const { page } = session;
  const body = await page.locator(".history-table").innerText();
  check(`${label}: 'Đã đóng' is gone`, !body.includes("Đã đóng"));
  check(`${label}: rows rendered`, (await page.locator(".history-table tbody tr").count()) === ITEMS.length);

  const done = await text(rowFor(page, FIXTURES.completedUnlock));
  check(`${label}: completed unlock does not ask for owner confirmation`, !done.includes("cần chủ nhà xác nhận") && !done.includes("Chờ phê duyệt"), done);
  check(`${label}: completed unlock shows evidenced approver`, (await text(cell(page, FIXTURES.completedUnlock, "Nguồn & duyệt"))).includes("Đã duyệt: Chủ nhà (demo)"));
  check(`${label}: completed unlock keeps result Thành công`, (await text(cell(page, FIXTURES.completedUnlock, "Trạng thái"))).includes("Thành công"));
  check(`${label}: approval shows no time`, !/Đã duyệt[^\n]*\d{1,2}:\d{2}/.test(await text(cell(page, FIXTURES.completedUnlock, "Nguồn & duyệt"))));
  await cell(page, FIXTURES.completedUnlock, "Ghi chú").locator("summary").click();
  check(`${label}: verification detail preserved`, (await text(cell(page, FIXTURES.completedUnlock, "Ghi chú"))).includes("Thiết bị báo cáo đúng lệnh này"));

  const pendingNotes = await text(cell(page, FIXTURES.pending, "Ghi chú"));
  check(`${label}: pending row keeps the confirmation reason`, pendingNotes.includes("cần chủ nhà xác nhận"), pendingNotes);
  check(`${label}: pending trace says waiting`, (await text(cell(page, FIXTURES.pending, "Nguồn & duyệt"))).includes("Đang chờ chủ nhà duyệt"));
  check(`${label}: refusal reason and refuser`, (await text(rowFor(page, FIXTURES.refused))).includes("Chủ nhà đã từ chối.") && (await text(cell(page, FIXTURES.refused, "Nguồn & duyệt"))).includes("Từ chối: Chủ nhà (demo)"));
  check(`${label}: expired says nobody approved`, (await text(cell(page, FIXTURES.expired, "Nguồn & duyệt"))).includes("Không ai duyệt trước khi hết hạn"));
  check(`${label}: failure reason kept with masked approver`, (await text(rowFor(page, FIXTURES.failedAfterApproval))).includes("Cổng thiết bị từ chối lệnh.") && (await text(cell(page, FIXTURES.failedAfterApproval, "Nguồn & duyệt"))).includes("Đã duyệt: Người dùng #"));
  check(`${label}: legacy missing approver evidence`, (await text(cell(page, FIXTURES.legacyMissing, "Nguồn & duyệt"))).includes("Không có bản ghi người duyệt"));
  check(`${label}: manual source`, (await text(cell(page, FIXTURES.manualLight, "Nguồn & duyệt"))).includes("Thủ công"));
  check(`${label}: plan source`, (await text(cell(page, FIXTURES.planStep, "Nguồn & duyệt"))).includes("Trợ lý · kế hoạch"));
  check(`${label}: scene source`, (await text(cell(page, FIXTURES.sceneStep, "Nguồn & duyệt"))).includes("Cảnh"));
  check(`${label}: automation source`, (await text(cell(page, FIXTURES.automation, "Nguồn & duyệt"))).includes("Tự động hóa"));
  const legacy = await text(cell(page, FIXTURES.legacyPayload, "Nguồn & duyệt"));
  check(`${label}: legacy payload neutral labels`, legacy.includes("Không rõ nguồn") && legacy.includes("Người gửi: Không rõ") && legacy.includes("Chưa rõ thông tin duyệt"), legacy);
  const html = await page.content();
  check(`${label}: raw person IDs never rendered`, !html.includes(OTHER_PERSON) && !html.includes(OTHER_APPROVER) && !html.includes("9b7d2c4e"));
  check(`${label}: paging and filter controls still present`, (await page.getByLabel("Mỗi trang").count()) === 1 && (await page.getByLabel("Trạng thái").count()) === 1 && (await page.getByLabel("Sắp xếp").count()) === 1);
  check(`${label}: history query keeps paging params`, session.historyQueries.some((q) => q.includes("page=1") && q.includes("page_size=20")));
}

const browser = await launch();
try {
  // ---- Member, desktop -------------------------------------------------------------------
  const member = await openAs(browser, "member", { width: 1440, height: 900 });
  await openHistory(member.page);
  check("member desktop: trace column header", (await member.page.locator(".history-table thead th", { hasText: "Nguồn & duyệt" }).count()) === 1);
  await commonChecks(member, "member desktop");
  check("member desktop: no approval link", (await member.page.getByRole("button", { name: "Mở Phê duyệt" }).count()) === 0);
  check("member desktop: pending says wait for owner", (await text(cell(member.page, FIXTURES.pending, "Thao tác"))).includes("Chờ chủ nhà duyệt"));
  const pageOverflow = await member.page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  const tableOverflow = await member.page.evaluate(() => { const w = document.querySelector(".history-wrap"); return w ? w.scrollWidth - w.clientWidth : -1; });
  check("member desktop: no page overflow", pageOverflow <= 0, `page=${pageOverflow}px table-wrap=${tableOverflow}px`);
  await member.page.screenshot({ path: `${OUT}/01-member-desktop.png`, fullPage: true });
  check("member desktop: no console errors", member.errors.length === 0, member.errors.slice(0, 3).join(" | "));
  check("member desktop: no unsafe requests", member.unsafe.length === 0, member.unsafe.join(" | "));
  await member.context.close();

  // ---- Owner, desktop: the approval link stays for the pending row only ---------------------
  const owner = await openAs(browser, "owner", { width: 1440, height: 900 });
  await openHistory(owner.page);
  check("owner desktop: exactly one approval link (pending row)", (await owner.page.getByRole("button", { name: "Mở Phê duyệt" }).count()) === 1);
  check("owner desktop: link sits in the pending row", (await cell(owner.page, FIXTURES.pending, "Thao tác").getByRole("button", { name: "Mở Phê duyệt" }).count()) === 1);
  check("owner desktop: finished rows have no action", (await text(cell(owner.page, FIXTURES.completedUnlock, "Thao tác"))) === "Không có thao tác");
  check("owner desktop: no console errors", owner.errors.length === 0, owner.errors.slice(0, 3).join(" | "));
  check("owner desktop: no unsafe requests", owner.unsafe.length === 0, owner.unsafe.join(" | "));
  await owner.context.close();

  // ---- Member, narrow phone ---------------------------------------------------------------
  const phone = await openAs(browser, "member", { width: 360, height: 780 }, true);
  await openHistory(phone.page);
  await commonChecks(phone, "member 360px");
  check("member 360px: header hidden, trace cell labelled", !(await phone.page.locator(".history-table thead").isVisible()) && (await cell(phone.page, FIXTURES.completedUnlock, "Nguồn & duyệt").isVisible()));
  const phoneOverflow = await phone.page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  check("member 360px: no horizontal page overflow", phoneOverflow <= 0, `overflow=${phoneOverflow}px`);
  await rowFor(phone.page, FIXTURES.completedUnlock).scrollIntoViewIfNeeded();
  await phone.page.screenshot({ path: `${OUT}/02-member-360-completed-unlock.png` });
  await phone.page.screenshot({ path: `${OUT}/03-member-360-full.png`, fullPage: true });
  check("member 360px: no console errors", phone.errors.length === 0, phone.errors.slice(0, 3).join(" | "));
  check("member 360px: no unsafe requests", phone.unsafe.length === 0, phone.unsafe.join(" | "));
  await phone.context.close();

  // ---- Guest: History is still not offered -------------------------------------------------
  const guest = await openAs(browser, "guest", { width: 1440, height: 900 });
  await guest.page.goto(BASE_URL.href);
  await guest.page.locator('nav[aria-label="Điều hướng chính"]:visible').first().waitFor({ timeout: 20000 });
  check("guest: no History entry", (await guest.page.locator('nav[aria-label="Điều hướng chính"]:visible button', { hasText: "Lịch sử" }).count()) === 0);
  check("guest: history never requested", guest.historyQueries.length === 0);
  await guest.context.close();
} finally {
  await browser.close();
}

const failed = results.filter((r) => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} checks passed`);
if (failed.length > 0) process.exitCode = 1;
