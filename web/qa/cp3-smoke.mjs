// V6 CP3/CP4 browser smoke test: plan lifecycle in the assistant. Real Chrome through playwright-core.
// Dev identity headers only (no real sign-in). Local API in memory mode, clean state per run.
// Each plan is identified by the id that appears after an action, never by list position.
import { chromium } from "playwright-core";
import fs from "node:fs";

const CHROME = "C:/Program Files/Google/Chrome/Application/chrome.exe";
const BASE = "http://localhost:5173/";
const HOME = "home-demo";
const OUT = process.env.OUT_DIR ?? "shots";
const WAIT = 30_000;
fs.mkdirSync(OUT, { recursive: true });

const USERS = { owner: "user-owner", member: "user-member" };
const results = [];
function check(name, ok, detail = "") {
  results.push({ name, ok: Boolean(ok), detail });
  console.log(ok ? "PASS" : "FAIL", name, detail ? `— ${detail}` : "");
}

async function open(browser, user, viewport, mobile = false) {
  const context = await browser.newContext({ viewport, isMobile: mobile, hasTouch: mobile, extraHTTPHeaders: { "X-Dev-User": USERS[user] } });
  await context.route("**/api/v1/auth/session", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        user: { id: USERS[user], email: `${USERS[user]}@dev.invalid`, display_name: user },
        homes: [{ id: HOME, name: "Nhà mẫu (giả lập)", role: user }],
        csrf_token: "dev-csrf",
      }),
    }),
  );
  const page = await context.newPage();
  await page.goto(BASE);
  await page.getByRole("button", { name: /Trợ lý/ }).first().click();
  return { context, page };
}

async function say(page, text) {
  await page.getByPlaceholder("Nhập yêu cầu…").fill(text);
  await page.getByRole("button", { name: "Gửi", exact: true }).click();
  await page.getByText("Đang lập kế hoạch…").waitFor({ state: "detached", timeout: WAIT }).catch(() => undefined);
}

async function pendingIds(context) {
  const resp = await context.request.get(`${BASE}api/v1/homes/${HOME}/plans`);
  return (await resp.json()).filter((p) => p.plan.status === "pending_approval").map((p) => p.plan.id);
}

async function planStatus(context, planId) {
  const resp = await context.request.get(`${BASE}api/v1/homes/${HOME}/plans/${planId}`);
  return (await resp.json()).status;
}

/** Ask for an action and return the id of the plan it created (the one not waiting before). */
async function newPlanAfter(context, page, text) {
  const before = new Set(await pendingIds(context));
  await say(page, text);
  await page.waitForTimeout(400);
  const after = await pendingIds(context);
  return after.find((id) => !before.has(id)) ?? null;
}

const run = (page) => page.getByRole("button", { name: "Thực hiện", exact: true });
const confirmCancel = (page) => page.getByRole("button", { name: "Có, hủy kế hoạch" }).last();
const keepPlan = (page) => page.getByRole("button", { name: "Không, giữ lại" }).last();

async function main() {
  const browser = await chromium.launch({ executablePath: CHROME, headless: true });
  try {
    const desk = await open(browser, "owner", { width: 1440, height: 900 });
    const { page, context } = desk;

    // S1: explicit cancellation withdraws the linked plan, shown only after the server confirms.
    const p1 = await newPlanAfter(context, page, "Bật đèn phòng khách giúp tôi.");
    check("S1 plan created and waiting", p1 !== null);
    await say(page, "Thôi, hủy đi.");
    await page.getByText("Đã hủy kế hoạch đang chờ").last().waitFor({ timeout: WAIT });
    check("S1 cancellation text shown after server confirmation", true);
    check("S1 server status is rejected", (await planStatus(context, p1)) === "rejected", `status=${await planStatus(context, p1)}`);
    await page.screenshot({ path: `${OUT}/desk-1-explicit-cancel.png` });

    // S2: ambiguous decline asks first; "Không, giữ lại" keeps the plan.
    const p2 = await newPlanAfter(context, page, "Bật đèn phòng khách giúp tôi.");
    await say(page, "Để tôi tự bật sau, cảm ơn.");
    await confirmCancel(page).waitFor({ timeout: WAIT });
    check("S2 ambiguous decline asks before withdrawing", (await planStatus(context, p2)) === "pending_approval");
    await page.screenshot({ path: `${OUT}/desk-2-ambiguous-ask.png` });
    await keepPlan(page).click();
    await page.getByText("Giữ nguyên kế hoạch đang chờ").last().waitFor({ timeout: WAIT });
    check("S2 negative answer keeps the plan pending on the server", (await planStatus(context, p2)) === "pending_approval");

    // S3: the affirmative answer withdraws exactly the referenced plan.
    await say(page, "Để tôi tự bật sau, cảm ơn.");
    await confirmCancel(page).waitFor({ timeout: WAIT });
    await confirmCancel(page).click();
    await page.getByText("Đã hủy kế hoạch đang chờ").last().waitFor({ timeout: WAIT });
    check("S3 affirmative answer withdraws the referenced plan", (await planStatus(context, p2)) === "rejected", `status=${await planStatus(context, p2)}`);

    // S4: replacement is chosen by the person; the other plan is withdrawn only after that.
    const oldPlan = await newPlanAfter(context, page, "Bật đèn phòng khách giúp tôi.");
    await run(page).last().waitFor({ timeout: WAIT });
    const newPlan = await newPlanAfter(context, page, "Bật đèn phòng ngủ giúp tôi.");
    check("S4 two plans waiting at once", oldPlan !== null && newPlan !== null);
    await run(page).last().click();
    await page.getByText("Kế hoạch này có thay một kế hoạch đang chờ không?").waitFor({ timeout: WAIT });
    check("S4 choice shown on the new plan", true);
    check("S4 nothing withdrawn before the person chooses", (await planStatus(context, oldPlan)) === "pending_approval");
    await page.screenshot({ path: `${OUT}/desk-4-replacement-choice.png` });
    await page.getByRole("button", { name: /Thay:/ }).first().click();
    await page.waitForTimeout(1500);
    check("S4 replaced plan withdrawn by the server after confirmation", (await planStatus(context, oldPlan)) === "rejected", `status=${await planStatus(context, oldPlan)}`);
    check("S4 replacing plan approved and run by the server (Thay runs it)", ["approved", "succeeded"].includes(await planStatus(context, newPlan)), `status=${await planStatus(context, newPlan)}`);
    await page.screenshot({ path: `${OUT}/desk-4-replacement-done.png` });

    // S5: reload restores the outstanding plan from the server; the conversation text is not restored.
    const p5 = await newPlanAfter(context, page, "Tắt đèn phòng ngủ giúp tôi.");
    await page.reload();
    await page.getByRole("button", { name: /Trợ lý/ }).first().click();
    await page.waitForTimeout(1500);
    check("S5 reload restores the outstanding plan card", p5 !== null && (await page.getByRole("button", { name: "Thực hiện", exact: true }).count()) >= 1, `plan=${String(p5).slice(0, 8)}`);
    check("S5 user's earlier message is not restored", (await page.getByText("Tắt đèn phòng ngủ giúp tôi.").count()) === 0);
    await page.screenshot({ path: `${OUT}/desk-5-reload-restored.png` });

    // S7: unrelated plans remain intact when another one is cancelled.
    const keepId = await newPlanAfter(context, page, "Tắt đèn phòng ngủ giúp tôi.");
    const cancelId = await newPlanAfter(context, page, "Bật đèn phòng khách giúp tôi.");
    await say(page, "Thôi, hủy đi.");
    await page.getByText("Đã hủy kế hoạch đang chờ").last().waitFor({ timeout: WAIT });
    check("S7 cancelled plan is withdrawn", (await planStatus(context, cancelId)) === "rejected");
    check("S7 unrelated pending plan intact", (await planStatus(context, keepId)) === "pending_approval");

    // S8: another member cannot see the owner's plan and cannot withdraw it.
    const member = await open(browser, "member", { width: 1440, height: 900 });
    await member.page.waitForTimeout(1000);
    check("S8 member does not see the owner's plan card", (await member.page.getByRole("button", { name: "Thực hiện", exact: true }).count()) === 0);
    const cross = await member.context.request.post(`${BASE}api/v1/homes/${HOME}/plans/${keepId}/reject`, { headers: { Origin: BASE.replace(/\/$/, "") } });
    check("S8 member cannot withdraw the owner's plan", cross.status() === 403 || cross.status() === 404, `status=${cross.status()}`);
    await member.context.close();

    // S6: not run. Reproducing a refused cancellation in the browser needs a plan that the server
    // already ran; the backend tests cover that path and no browser evidence is claimed here.

    // Mobile: the withdrawal question on a 390 x 844 screen.
    const mob = await open(browser, "owner", { width: 390, height: 844 }, true);
    await newPlanAfter(mob.context, mob.page, "Bật đèn phòng ngủ giúp tôi.");
    await say(mob.page, "Để tôi tự bật sau, cảm ơn.");
    const askShown = await confirmCancel(mob.page).waitFor({ timeout: WAIT }).then(() => true, () => false);
    check("mobile ambiguous ask shown", askShown);
    await mob.page.screenshot({ path: `${OUT}/mobile-2-ambiguous-ask.png` });
    await mob.context.close();
    await desk.context.close();
  } finally {
    await browser.close();
  }
  const failed = results.filter((r) => !r.ok);
  console.log(`\nSUMMARY ${results.length - failed.length}/${results.length} passed`);
  fs.writeFileSync(`${OUT}/results.json`, JSON.stringify(results, null, 2));
  if (failed.length) process.exitCode = 1;
}

main().catch((error) => {
  console.error("RUN ERROR", error.message.split("\n")[0]);
  process.exitCode = 2;
});
