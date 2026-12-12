// Phase 5C final animation lifecycle checks, judged on RENDERED curtain geometry (window.__livingCurtainDrawn, a
// read-only QA view of the drawn closures) and not only on REST values. One scenario per execution (SCENARIO env).
// Closure convention: 0 = fully open (position 100), 1 = fully closed (position 0).
//   RUN_ID=an1 SCENARIO=retarget node qa/phase5c-closeout-animation.mjs
// Scenarios: retarget | view-switch | home-switch | reload | guest-denial | floor-switch
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { BASE, launch, openLivingSession, waitForSceneReady, writeFailureDiagnostics } from "./lib.mjs";

const RUN_ID = process.env.RUN_ID;
const SCENARIO = process.env.SCENARIO;
if (!RUN_ID || !SCENARIO) throw new Error("RUN_ID and SCENARIO are required");
const OUT_DIR = process.env.OUT_DIR ?? join(import.meta.dirname, "../../docs/04_ui_ux_and_frontend/assets/v6-1-living");
const PREFIX = `phase5c-closeout-anim-${RUN_ID}-${SCENARIO}`;
const CURTAIN = "lh-curtain-living";
const API = "/api/v1/homes/home-living";
const TOLERANCE = 0.01;
const LIVING_PANELS = ["curtain-west", "curtain-east"];
mkdirSync(OUT_DIR, { recursive: true });

const out = { runId: RUN_ID, scenario: SCENARIO, measuredAt: new Date().toISOString(), steps: [], pageErrors: [], commandRequests: 0, blocked: null };
const save = () => writeFileSync(join(OUT_DIR, `${PREFIX}.json`), JSON.stringify(out, null, 2), { flag: "wx" });

const restPosition = (page) =>
  page.evaluate(
    async ([path, id]) => (await (await fetch(`${path}/devices/${id}`)).json()).capabilities.find((c) => c.kind === "position")?.value ?? null,
    [API, CURTAIN],
  );
const sendCommand = (page, value) =>
  page.evaluate(
    async ([path, id, v]) =>
      (await fetch(`${path}/commands`, { method: "POST", headers: { "content-type": "application/json", "x-csrf-token": "dev-csrf", "Idempotency-Key": crypto.randomUUID() }, body: JSON.stringify({ device_id: id, capability: "position", value: v }) })).status,
    [API, CURTAIN, value],
  );
// Rendered closures of the living curtain panels, read from the scene. Null when the Living 3D scene is not mounted.
const drawnClosures = (page) => page.evaluate(() => (window.__livingCurtainDrawn ? window.__livingCurtainDrawn() : null));

// Settled when every living panel's drawn closure is within tolerance of the confirmed closure.
async function waitForRenderedSettle(page, position, timeoutMs = 60000) {
  const target = 1 - position / 100;
  const started = Date.now();
  const deadline = started + timeoutMs;
  let last = null;
  while (Date.now() < deadline) {
    last = await drawnClosures(page);
    // Only the living-room panels are compared with the living target; the other rooms' panels are reported separately.
    const values = last ? LIVING_PANELS.map((k) => last[k]).filter((v) => v !== undefined) : [];
    if (values.length !== LIVING_PANELS.length) {
      await page.waitForTimeout(250);
      continue;
    }
    if (values.every((v) => Math.abs(v - target) < TOLERANCE)) return { settled: true, drawn: last, settleMs: Date.now() - started };
    await page.waitForTimeout(250);
  }
  return { settled: false, drawn: last, settleMs: Date.now() - started };
}

async function waitForPosition(page, value, timeoutMs = 20000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if ((await restPosition(page)) === value) return true;
    await page.waitForTimeout(250);
  }
  return false;
}

async function openLivingScene(page) {
  await page.goto(BASE, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await waitForSceneReady(page, { timeoutMs: 120000 });
}

const browser = await launch();
const session = await openLivingSession(browser, SCENARIO === "guest-denial" ? "guest" : "owner", { width: 1440, height: 900 }, {});
const { context, page } = session;
page.on("pageerror", (e) => out.pageErrors.push(String(e.message).slice(0, 160)));
page.on("request", (req) => {
  if (req.method() === "POST" && req.url().includes("/commands")) out.commandRequests += 1;
});

try {
  if (SCENARIO === "retarget") {
    await openLivingScene(page);
    out.steps.push({ keysSeen: Object.keys((await drawnClosures(page)) ?? {}) });
    // Sequence: fully open, then close. Each step waits for the CONFIRMED REST value first, so the rendered check
    // cannot pass on a state that was already drawn. The move toward closed is sampled while it is in progress, then a
    // new confirmed target (fully open) interrupts it.
    await sendCommand(page, 100);
    await waitForPosition(page, 100);
    await waitForRenderedSettle(page, 100);
    await sendCommand(page, 0);
    await waitForPosition(page, 0);
    // Wait until the rendered fabric has actually left the open position (the stream can deliver the confirmed value
    // after REST), then sample while it is still in motion.
    const movingDeadline = Date.now() + 20000;
    while (Date.now() < movingDeadline && ((await drawnClosures(page))?.["curtain-west"] ?? 0) < 0.05) await page.waitForTimeout(100);
    await page.waitForTimeout(300);
    const midValue = (await drawnClosures(page))?.["curtain-west"] ?? null;
    const status = await sendCommand(page, 100);
    const confirmedBack = await waitForPosition(page, 100);
    const settle = await waitForRenderedSettle(page, 100);
    out.steps.push({ midMovementClosureWest: midValue, midMovementInProgress: midValue !== null && midValue > 0.02 && midValue < 0.98, retargetRequestStatus: status, confirmedTargetReached: confirmedBack, backendPosition: await restPosition(page), renderedSettled: settle.settled, settleMs: settle.settleMs, drawn: settle.drawn });
  }

  if (SCENARIO === "view-switch") {
    await openLivingScene(page);
    await sendCommand(page, 50);
    // One view toggle sits in the stage toolbar; its label names the view it switches to.
    const toggle = page.locator(".stage__actions button.button").filter({ hasText: /Sơ đồ 2D|Mô hình 3D/ });
    await toggle.click();
    await page.waitForTimeout(300);
    await toggle.click();
    await waitForSceneReady(page, { timeoutMs: 120000 });
    const settle = await waitForRenderedSettle(page, 50);
    out.steps.push({ backendPosition: await restPosition(page), renderedSettled: settle.settled, settleMs: settle.settleMs, drawn: settle.drawn });
  }

  if (SCENARIO === "home-switch") {
    // A real second home is needed: the single-home session makes the house choice a view toggle only.
    await context.route("**/api/v1/auth/session", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          user: { id: "user-owner", email: "user-owner@dev.invalid", display_name: "owner" },
          homes: [
            { id: "home-living", name: "Nhà Living (giả lập)", role: "owner" },
            { id: "home-demo", name: "Nhà mẫu (giả lập)", role: "owner" },
          ],
          csrf_token: "dev-csrf",
        }),
      }),
    );
    await openLivingScene(page);
    await sendCommand(page, 0);
    await page.waitForTimeout(300);
    await page.getByRole("button", { name: "Nhà mẫu hiện tại", exact: true }).first().click();
    await page.waitForTimeout(2000);
    const heading = await page.locator("#stage-title").textContent().catch(() => null);
    out.steps.push({ otherHomeStageHeading: heading, otherHomeLivingScenePresent: (await drawnClosures(page)) !== null });
    await page.getByRole("button", { name: "Nhà Living", exact: true }).first().click();
    await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
    await waitForSceneReady(page, { timeoutMs: 120000 });
    const settle = await waitForRenderedSettle(page, 0);
    out.steps.push({ backendPosition: await restPosition(page), renderedSettled: settle.settled, settleMs: settle.settleMs, drawn: settle.drawn });
  }

  if (SCENARIO === "reload") {
    await openLivingScene(page);
    await sendCommand(page, 0);
    await page.waitForTimeout(300);
    await page.reload({ waitUntil: "networkidle" });
    await page.waitForSelector(".device-card", { timeout: 30000 });
    await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
    await waitForSceneReady(page, { timeoutMs: 120000 });
    const settle = await waitForRenderedSettle(page, 0);
    out.steps.push({ backendPosition: await restPosition(page), renderedSettled: settle.settled, settleMs: settle.settleMs, drawn: settle.drawn });
  }

  if (SCENARIO === "floor-switch") {
    await openLivingScene(page);
    await sendCommand(page, 100);
    await waitForPosition(page, 100);
    await waitForRenderedSettle(page, 100);
    await sendCommand(page, 0);
    await waitForPosition(page, 0);
    const movingDeadline = Date.now() + 20000;
    while (Date.now() < movingDeadline && ((await drawnClosures(page))?.["curtain-west"] ?? 0) < 0.05) await page.waitForTimeout(100);
    const midValue = (await drawnClosures(page))?.["curtain-west"] ?? null;
    // Floor buttons: switch to the upper floor and back while the fabric is moving.
    await page.getByRole("button", { name: "Tầng lầu", exact: true }).first().click();
    await page.waitForTimeout(800);
    await page.getByRole("button", { name: "Tầng trệt", exact: true }).first().click();
    await page.waitForTimeout(300);
    const settle = await waitForRenderedSettle(page, 0);
    out.steps.push({ midMovementClosureWest: midValue, midMovementInProgress: midValue !== null && midValue > 0.02 && midValue < 0.98, backendPosition: await restPosition(page), renderedSettled: settle.settled, settleMs: settle.settleMs, drawn: settle.drawn });
  }

  if (SCENARIO === "guest-denial") {
    // The guest session cannot set state, so the check records the confirmed value and the rendered closures before
    // and after a denied command. Both must stay put.
    await openLivingScene(page);
    const backendBefore = await restPosition(page);
    const before = await drawnClosures(page);
    const status = await sendCommand(page, backendBefore === 0 ? 100 : 0);
    await page.waitForTimeout(3000);
    const after = await drawnClosures(page);
    out.steps.push({ guestRole: "guest", guestCommandStatus: status, backendBefore, backendAfter: await restPosition(page), drawnBefore: before, drawnAfter: after, drawnUnchanged: JSON.stringify(before) === JSON.stringify(after) });
  }
} catch (error) {
  out.blocked = String(error.message ?? error).slice(0, 300);
  await writeFailureDiagnostics(page, OUT_DIR, `${PREFIX}-blocked`).catch(() => {});
} finally {
  save();
  console.log(`DONE ${SCENARIO} blocked=${out.blocked ? "yes" : "no"} pageErrors=${out.pageErrors.length} steps=${out.steps.length}`);
  await context.close();
  await browser.close();
}
