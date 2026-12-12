// Phase 5C closure checks on RENDERED living-room curtain geometry (window.__livingCurtainDrawn, read-only).
// Each scenario waits for a real intermediate rendered position before the disruption, then compares the settled
// geometry with the confirmed REST value. One scenario per execution (SCENARIO env), sequential.
// Closure convention: 0 = fully open (position 100), 1 = fully closed (position 0).
//   RUN_ID=cl1 SCENARIO=room node qa/phase5c-close-lifecycle.mjs
// Scenarios: room | home | tab | quality | reduced
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { BASE, launch, openLivingSession, waitForSceneReady, writeFailureDiagnostics } from "./lib.mjs";

const RUN_ID = process.env.RUN_ID;
const SCENARIO = process.env.SCENARIO;
if (!RUN_ID || !SCENARIO) throw new Error("RUN_ID and SCENARIO are required");
const OUT_DIR = process.env.OUT_DIR ?? join(import.meta.dirname, "../../docs/04_ui_ux_and_frontend/assets/v6-1-living");
const PREFIX = `phase5c-close-${RUN_ID}-${SCENARIO}`;
const CURTAIN = "lh-curtain-living";
const API = "/api/v1/homes/home-living";
const LIVING_PANELS = ["curtain-west", "curtain-east"];
const TOLERANCE = 0.01;
mkdirSync(OUT_DIR, { recursive: true });

const out = { runId: RUN_ID, scenario: SCENARIO, measuredAt: new Date().toISOString(), steps: [], pageErrors: [], commandRequests: 0, blocked: null };
const save = () => writeFileSync(join(OUT_DIR, `${PREFIX}.json`), JSON.stringify(out, null, 2), { flag: "wx" });

const restPosition = (page) =>
  page.evaluate(async ([path, id]) => (await (await fetch(`${path}/devices/${id}`)).json()).capabilities.find((c) => c.kind === "position")?.value ?? null, [API, CURTAIN]);
const sendCommand = (page, value) =>
  page.evaluate(
    async ([path, id, v]) => (await fetch(`${path}/commands`, { method: "POST", headers: { "content-type": "application/json", "x-csrf-token": "dev-csrf", "Idempotency-Key": crypto.randomUUID() }, body: JSON.stringify({ device_id: id, capability: "position", value: v }) })).status,
    [API, CURTAIN, value],
  );
const drawnClosures = (page) => page.evaluate(() => (window.__livingCurtainDrawn ? window.__livingCurtainDrawn() : null));
const westDrawn = async (page) => (await drawnClosures(page))?.["curtain-west"] ?? null;

async function waitForPosition(page, value, timeoutMs = 20000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if ((await restPosition(page)) === value) return true;
    await page.waitForTimeout(250);
  }
  return false;
}
// Waits until the rendered closure is in motion: strictly between the endpoints.
async function waitForMotion(page, timeoutMs = 30000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const v = await westDrawn(page);
    if (v !== null && v > 0.05 && v < 0.95) return v;
    await page.waitForTimeout(100);
  }
  return null;
}
// Waits for the living panels to settle at the confirmed closure.
async function waitForRenderedSettle(page, position, timeoutMs = 60000) {
  const target = 1 - position / 100;
  const started = Date.now();
  let last = null;
  while (Date.now() - started < timeoutMs) {
    last = await drawnClosures(page);
    const values = last ? LIVING_PANELS.map((k) => last[k]) : [];
    if (values.length === LIVING_PANELS.length && values.every((v) => v !== undefined && Math.abs(v - target) < TOLERANCE)) return { settled: true, settleMs: Date.now() - started, drawn: last };
    await page.waitForTimeout(250);
  }
  return { settled: false, settleMs: Date.now() - started, drawn: last };
}

async function openLivingScene(page, base = BASE) {
  await page.goto(base, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await waitForSceneReady(page, { timeoutMs: 120000 });
}

const browser = await launch();
const twoHomes = SCENARIO === "home";
const session = await openLivingSession(browser, "owner", { width: 1440, height: 900 }, {});
const { context, page } = session;
// Records stream snapshots so a command is sent only once the page's stream is connected. The server limits WebSocket
// handshakes per IP (20 per 60 s); a page that cannot connect updates its confirmed value only later.
await context.addInitScript(() => {
  const Native = window.WebSocket;
  window.__snapshots = 0;
  window.WebSocket = class extends Native {
    constructor(...args) {
      super(...args);
      this.addEventListener("message", (event) => {
        if (typeof event.data === "string" && event.data.includes('"snapshot"')) window.__snapshots += 1;
      });
    }
  };
});
const streamReady = async (timeoutMs = 20000) => {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if ((await page.evaluate(() => window.__snapshots ?? 0)) > 0) return true;
    await page.waitForTimeout(300);
  }
  return false;
};
page.on("pageerror", (e) => out.pageErrors.push(String(e.message).slice(0, 160)));
page.on("request", (req) => {
  if (req.method() === "POST" && req.url().includes("/commands")) out.commandRequests += 1;
});
if (twoHomes) {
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
}

try {
  if (SCENARIO === "room") {
    await openLivingScene(page);
    await sendCommand(page, 100);
    await waitForPosition(page, 100);
    await waitForRenderedSettle(page, 100);
    const commandsBeforeMove = out.commandRequests;
    await sendCommand(page, 0);
    await waitForPosition(page, 0);
    const mid = await waitForMotion(page);
    out.steps.push({ intermediateBeforeRoomSwitch: mid, inMotion: mid !== null });
    // Room selection control in the 3D inspection panel (it moves the view to the chosen room).
    await page.locator("details.inspect > summary", { hasText: "Kiểm tra chi tiết" }).click({ timeout: 60000 });
    // The first select in the inspection panel is the room chooser ("Chọn phòng để xem ngang mắt" is its empty option).
    const roomSelect = page.locator("details.inspect select").first();
    await roomSelect.selectOption({ index: 2 });
    await page.waitForTimeout(1500);
    const duringRoom = await westDrawn(page);
    await roomSelect.selectOption({ index: 1 });
    await page.waitForTimeout(500);
    await roomSelect.selectOption({ index: 0 });
    const settle = await waitForRenderedSettle(page, 0);
    out.steps.push({ closureDuringRoomSwitch: duringRoom, backendPosition: await restPosition(page), renderedSettled: settle.settled, settleMs: settle.settleMs, drawn: settle.drawn, unintendedCommandsDuringSwitch: out.commandRequests - commandsBeforeMove - 1 });
  }

  if (SCENARIO === "home") {
    // Choose the Living home explicitly first; the session otherwise opens on the other home.
    await page.goto(BASE, { waitUntil: "networkidle" });
    await page.waitForSelector(".device-card", { timeout: 30000 });
    await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
    // The house choice sits in the 3D stage toolbar.
    await page.getByRole("button", { name: "Nhà Living", exact: true }).first().waitFor({ timeout: 60000 });
    await page.getByRole("button", { name: "Nhà Living", exact: true }).first().click();
    await waitForSceneReady(page, { timeoutMs: 120000 });
    out.steps.push({ streamConnectedBeforeMove: await streamReady() });
    await sendCommand(page, 100);
    await waitForPosition(page, 100);
    await waitForRenderedSettle(page, 100);
    await sendCommand(page, 0);
    await waitForPosition(page, 0);
    const series = [];
    for (let i = 0; i < 12; i += 1) {
      series.push(Math.round((await westDrawn(page)) * 1000) / 1000);
      await page.waitForTimeout(500);
    }
    // In motion means a sample strictly between the endpoints was seen before the switch.
    const midSample = series.find((v) => v !== null && v > 0.05 && v < 0.95) ?? null;
    out.steps.push({ intermediateBeforeHomeSwitch: midSample, inMotion: midSample !== null, drawnSeriesEvery500ms: series });
    await page.getByRole("button", { name: "Nhà mẫu hiện tại", exact: true }).first().click();
    await page.waitForTimeout(2000);
    out.steps.push({ otherHomeStage: await page.locator("#stage-title").textContent().catch(() => null), otherHomeLivingGeometryPresent: (await drawnClosures(page)) !== null });
    await page.getByRole("button", { name: "Nhà Living", exact: true }).first().click();
    await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
    await waitForSceneReady(page, { timeoutMs: 120000 });
    const settle = await waitForRenderedSettle(page, 0);
    out.steps.push({ backendPosition: await restPosition(page), renderedSettled: settle.settled, settleMs: settle.settleMs, drawn: settle.drawn });
  }

  if (SCENARIO === "tab") {
    await openLivingScene(page);
    await sendCommand(page, 100);
    await waitForPosition(page, 100);
    await waitForRenderedSettle(page, 100);
    await sendCommand(page, 0);
    await waitForPosition(page, 0);
    const mid = await waitForMotion(page);
    // Background the page: open another tab in front, then check whether this page reports hidden.
    const cdp = await context.newCDPSession(page);
    const other = await context.newPage();
    await other.goto("about:blank");
    await other.bringToFront();
    await page.waitForTimeout(1500);
    const beforeFreeze = await westDrawn(page);
    const visibilityHidden = await page.evaluate(() => document.visibilityState);
    // If headless Chrome kept this page visible, freeze the page through the lifecycle API: a real background-tab
    // state in which the page stops running frames.
    let frozen = false;
    if (visibilityHidden === "visible") {
      await cdp.send("Page.setWebLifecycleState", { state: "frozen" });
      frozen = true;
    }
    await page.waitForTimeout(4000);
    const lifecycle = await page.evaluate(() => ({ state: document.readyState }));
    await cdp.send("Page.setWebLifecycleState", { state: "active" }).catch(() => {});
    await page.bringToFront();
    await other.close();
    // Series after resume: shows whether the fabric continued from its pre-freeze value or had already finished.
    const afterResume = [];
    for (let i = 0; i < 6; i += 1) {
      afterResume.push(await westDrawn(page));
      await page.waitForTimeout(500);
    }
    const settle = await waitForRenderedSettle(page, 0);
    out.steps.push({ midMovementClosure: mid, closureBeforeFreeze: beforeFreeze, visibilityWhileBackground: visibilityHidden, frozenByLifecycleApi: frozen, documentStateAfterFreeze: lifecycle.state, afterResumeSeries: afterResume, backendPosition: await restPosition(page), renderedSettled: settle.settled, settleMs: settle.settleMs, drawn: settle.drawn });
  }

  if (SCENARIO === "quality") {
    await openLivingScene(page);
    await sendCommand(page, 25);
    await waitForPosition(page, 25);
    await page.locator("details.inspect > summary", { hasText: "Kiểm tra chi tiết" }).click({ timeout: 60000 });
    const select = page.getByLabel("Chất lượng");
    for (const value of ["low", "medium", "high", "auto"]) {
      const before = out.commandRequests;
      await select.selectOption(value);
      const settle = await waitForRenderedSettle(page, 25);
      out.steps.push({ quality: value, backendPosition: await restPosition(page), renderedSettled: settle.settled, settleMs: settle.settleMs, westDrawn: (settle.drawn ?? {})["curtain-west"] ?? null, commandsIssued: out.commandRequests - before });
    }
  }

  if (SCENARIO === "reduced") {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await openLivingScene(page);
    out.steps.push({ reducedMotionActive: await page.evaluate(() => matchMedia("(prefers-reduced-motion: reduce)").matches) });
    await sendCommand(page, 100);
    await waitForPosition(page, 100);
    await waitForRenderedSettle(page, 100);
    await sendCommand(page, 0);
    await waitForPosition(page, 0);
    // Sample right after the confirmed value: with reduced motion the fabric should already be at the target,
    // with no intermediate frames of the gradual sequence.
    const samples = [];
    for (let i = 0; i < 6; i += 1) {
      samples.push(await westDrawn(page));
      await page.waitForTimeout(150);
    }
    const settle = await waitForRenderedSettle(page, 0, 20000);
    out.steps.push({ samplesAfterConfirm: samples, intermediateSeen: samples.some((v) => v !== null && v > 0.05 && v < 0.95), renderedSettled: settle.settled, settleMs: settle.settleMs, drawn: settle.drawn });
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
