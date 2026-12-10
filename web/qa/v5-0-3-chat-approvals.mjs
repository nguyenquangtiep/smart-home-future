// V5.0.3 QA: multi-turn chat, long-thread layout, one-step confirm-and-run, owner self-confirmation,
// member explanation, approval centre (desktop and mobile) and the 3D navigation regression.
// Needs a local backend with the dev identity and a deterministic mock planner (never live AI),
// served through Vite. Sign-in is the browser-side session stub of lib.mjs.
// Example: BASE_URL=http://127.0.0.1:5173/ OUT=../../docs/08_quality_assurance/assets/v5-0-3 node v5-0-3-chat-approvals.mjs
import { BASE, launch, openSession } from "./lib.mjs";

const OUT = process.env.OUT ?? ".";
const API = `${BASE}api/v1/homes/home-demo`;
const DESKTOP = { width: 1440, height: 900 };
const PHONE = { width: 390, height: 844 };
const results = [];
const browser = await launch();

function check(name, ok, detail = "") {
  results.push({ name, ok, detail });
  console.log(`${ok ? "PASS" : "FAIL"} ${name}${detail ? ` — ${detail}` : ""}`);
}

async function nav(page, name, mobile) {
  const scope = page.locator(mobile ? "nav.nav--bottom" : "nav.nav--side");
  await scope.getByRole("button", { name: new RegExp(`^${name}`) }).click();
}

async function send(page, text) {
  const before = await page.locator(".plan-card").count();
  const input = page.getByLabel("Yêu cầu của bạn");
  await input.fill(text);
  await input.press("Enter");
  await page.waitForFunction((n) => document.querySelectorAll(".plan-card").length > n, before, { timeout: 15000 });
}

/** The composer is fully inside the visible viewport and the page itself does not need scrolling. */
async function composerVisible(page) {
  return page.evaluate(() => {
    const box = document.querySelector(".assistant__composer").getBoundingClientRect();
    const vh = window.visualViewport ? window.visualViewport.height : window.innerHeight;
    const nav = document.querySelector(".nav--bottom");
    const navTop = nav && getComputedStyle(nav).display !== "none" ? nav.getBoundingClientRect().top : vh;
    return { ok: box.top >= 0 && box.bottom <= Math.min(vh, navTop) + 1, bottom: Math.round(box.bottom), limit: Math.round(Math.min(vh, navTop)) };
  });
}

async function memberRequestsUnlock() {
  const response = await fetch(`${API}/commands`, {
    method: "POST",
    headers: { "content-type": "application/json", "x-dev-user": "user-member", origin: BASE.replace(/\/$/, "") },
    body: JSON.stringify({ device_id: "dev-front-lock", capability: "lock", value: "unlocked" }),
  });
  return (await response.json()).status;
}

// 1-4. Desktop owner: clarification, correction, long thread, confirm-and-run.
{
  const { context, page } = await openSession(browser, "owner", DESKTOP);
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto(BASE);
  await nav(page, "Trợ lý", false);
  await send(page, "Bật điều hòa và đặt nhiệt độ 27 độ.");
  check("clarifying question is asked", (await page.locator(".plan-card").last().innerText()).includes("phòng nào"));
  await send(page, "Phòng khách nha.");
  const plan = await page.locator(".plan-card").last().innerText();
  check("multi-turn answer becomes the living-room AC plan at 27°C", plan.includes("Điều hòa phòng khách") && plan.includes("27°C"), plan.split("\n")[0]);
  check("one 'Xác nhận và thực hiện' action", (await page.getByRole("button", { name: "Xác nhận và thực hiện" }).count()) === 1);
  await page.screenshot({ path: `${OUT}/01_desktop_multiturn_plan.png` });

  await send(page, "À không, đổi thành 25 độ.");
  const cards = page.locator(".plan-card");
  const oldCard = await cards.nth((await cards.count()) - 2).innerText();
  check("correction replaces the earlier plan", oldCard.includes("Đã thay bằng yêu cầu mới"));
  check("corrected plan uses 25°C", (await cards.last().innerText()).includes("25°C"));
  await page.screenshot({ path: `${OUT}/02_desktop_correction_supersedes.png` });

  for (let i = 0; i < 6; i += 1) await send(page, i % 2 ? "Phòng khách nha." : "Bật điều hòa và đặt nhiệt độ 27 độ.");
  const visible = await composerVisible(page);
  check("long thread: composer stays visible (desktop)", visible.ok, `bottom=${visible.bottom} limit=${visible.limit}`);
  const pageScroll = await page.evaluate(() => document.scrollingElement.scrollHeight - window.innerHeight);
  check("long thread: the page itself does not scroll", pageScroll <= 2, `overflow=${pageScroll}px`);
  await page.locator(".assistant__thread").evaluate((el) => el.scrollTo({ top: 0 }));
  await page.locator(".assistant__jump").waitFor({ timeout: 3000 });
  check("reading older messages shows the jump button", true);
  await page.screenshot({ path: `${OUT}/03_desktop_long_thread_jump.png` });
  await page.locator(".assistant__jump").click();
  await page.waitForTimeout(600);

  await page.getByRole("button", { name: "Xác nhận và thực hiện" }).last().click();
  await page.locator(".plan-card").last().locator(".plan-card__outcome", { hasText: "Đã chạy xong" }).waitFor({ timeout: 15000 });
  check("confirm-and-run approves and executes in one action", true);
  await page.screenshot({ path: `${OUT}/04_desktop_confirm_and_run_done.png` });

  await send(page, "Bật đèn và mở khóa cửa chính.");
  await page.getByRole("button", { name: "Xác nhận và thực hiện" }).last().click();
  const dialog = page.getByRole("alertdialog");
  await dialog.waitFor();
  check("owner gets a self-confirmation dialog for the sensitive step", (await dialog.innerText()).includes("Khóa cửa chính"));
  await page.screenshot({ path: `${OUT}/05_desktop_owner_self_confirm.png` });
  await dialog.getByRole("button", { name: "Xác nhận và thực hiện" }).click();
  await page.locator(".plan-card").last().locator(".plan-card__outcome", { hasText: "Đã chạy xong" }).waitFor({ timeout: 15000 });
  check("owner's self-confirmed sensitive plan runs without another owner", true);

  await page.getByRole("button", { name: "Cuộc trò chuyện mới" }).click();
  check("new conversation clears the thread", (await page.locator(".plan-card").count()) === 0);
  check("no page errors (desktop owner)", errors.length === 0, errors.join(" | "));
  await context.close();
}

// 5-6. Mobile member: long thread with composer visible; sensitive plan explained, not transferred.
{
  const { context, page } = await openSession(browser, "member", PHONE, { mobile: true });
  await page.goto(BASE);
  await nav(page, "Trợ lý", true);
  for (let i = 0; i < 6; i += 1) await send(page, i % 2 ? "Phòng khách nha." : "Bật điều hòa và đặt nhiệt độ 27 độ.");
  const visible = await composerVisible(page);
  check("long thread: composer stays visible (mobile)", visible.ok, `bottom=${visible.bottom} limit=${visible.limit}`);
  await page.screenshot({ path: `${OUT}/06_mobile_long_thread.png` });
  await page.setViewportSize({ width: 390, height: 520 }); // a virtual keyboard shrinks the viewport
  await page.waitForTimeout(300);
  const small = await composerVisible(page);
  check("composer stays visible after the viewport shrinks", small.ok, `bottom=${small.bottom} limit=${small.limit}`);
  await page.setViewportSize(PHONE);
  await send(page, "Bật đèn và mở khóa cửa chính.");
  const card = await page.locator(".plan-card").last().innerText();
  check("member sensitive plan: explained, no run button", card.includes("không chuyển kế hoạch") && !card.includes("Xác nhận và thực hiện"));
  await page.locator(".plan-card").last().scrollIntoViewIfNeeded();
  await page.screenshot({ path: `${OUT}/07_mobile_member_sensitive_explained.png` });
  await context.close();
}

// 7-9. Approval centre: a member's manual unlock request, decided by the owner.
check("member manual unlock waits for the owner", (await memberRequestsUnlock()) === "awaiting_confirmation");
await memberRequestsUnlock();
{
  const { context, page } = await openSession(browser, "owner", DESKTOP);
  await page.goto(BASE);
  const badge = page.locator("nav.nav--side .nav__badge");
  await badge.waitFor({ timeout: 10000 });
  check("navigation badge shows the pending count", (await badge.innerText()).trim() === "2");
  await nav(page, "Phê duyệt", false);
  await page.locator(".approval-card").first().waitFor();
  const text = await page.locator(".approval-card").first().innerText();
  check("approval card shows requester, device, room, risk", ["Thành viên", "Khóa cửa chính", "Phòng khách", "An ninh"].every((t) => text.includes(t)));
  await page.screenshot({ path: `${OUT}/08_desktop_approval_centre.png` });
  await page.locator(".approval-card").first().getByRole("button", { name: "Phê duyệt" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Phê duyệt" }).click();
  await page.getByText("Đã phê duyệt").waitFor({ timeout: 10000 });
  await page.waitForFunction(() => document.querySelectorAll(".approval-card").length === 1, null, { timeout: 10000 });
  check("approved request leaves the list", true);
  await context.close();
}
{
  const { context, page } = await openSession(browser, "owner", PHONE, { mobile: true });
  await page.goto(BASE);
  await nav(page, "Phê duyệt", true);
  await page.locator(".approval-card").first().waitFor();
  await page.screenshot({ path: `${OUT}/09_mobile_approval_centre.png`, fullPage: false });
  await page.locator(".approval-card").first().getByRole("button", { name: "Từ chối" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Từ chối" }).click();
  await page.getByText("Không có yêu cầu nào đang chờ").waitFor({ timeout: 10000 });
  check("rejected request leaves the list; empty state shown", true);
  await page.screenshot({ path: `${OUT}/10_mobile_approval_centre_empty.png` });
  await context.close();
}
{
  const { context, page } = await openSession(browser, "member", DESKTOP);
  await page.goto(BASE);
  check("members have no approval centre entry", (await page.locator("nav.nav--side").getByRole("button", { name: /^Phê duyệt/ }).count()) === 0);
  const status = await page.evaluate(async () => (await fetch("/api/v1/homes/home-demo/approvals")).status);
  check("approval endpoint refuses members", status === 403, `status=${status}`);
  await context.close();
}

// 10. 3D regression: switch between 3D, assistant and approvals, then back to 3D.
{
  const { context, page } = await openSession(browser, "owner", DESKTOP);
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto(BASE);
  await nav(page, "Mô hình 3D", false);
  await page.locator("canvas").first().waitFor({ timeout: 30000 });
  await nav(page, "Trợ lý", false);
  await nav(page, "Phê duyệt", false);
  await nav(page, "Mô hình 3D", false);
  await page.waitForTimeout(1500);
  const canvases = await page.locator("canvas:visible").count();
  check("3D canvas is still shown after navigation", canvases >= 1, `canvases=${canvases}`);
  check("no page errors during 3D navigation (removeChild regression)", errors.length === 0, errors.join(" | "));
  await page.screenshot({ path: `${OUT}/11_desktop_3d_after_navigation.png` });
  await context.close();
}

await browser.close();
const failed = results.filter((r) => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} checks passed`);
process.exit(failed.length === 0 ? 0 : 1);
