// Phase 5C browser run: curtain animation, confirmed-state integrity and living-room daylight.
//
// Scenarios run one after another in one browser, and each one records its own result, so a blocked scenario
// does not stop the others. Position changes go through the same REST command path the app uses. Realtime
// delivery is recorded separately: a position counts as realtime only when a stream message carries the new value.
//
// Run from web/ with API (SMARTHOME_LIVING_HOME_ENABLED=true, SMARTHOME_ALLOWED_ORIGINS=http://localhost:5173)
// and Vite running:  RUN_ID=run1 node qa/phase5c-curtain-run.mjs
import { mkdirSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { BASE, launch, openLivingSession, waitForSceneReady, writeFailureDiagnostics } from "./lib.mjs";

const OUT = process.env.OUT_DIR ?? fileURLToPath(new URL("../../docs/04_ui_ux_and_frontend/assets/v6-1-living", import.meta.url));
const RUN_ID = process.env.RUN_ID ?? "run1";
const PREFIX = `phase5c-${RUN_ID}`;
const SETTLE_MS = 3000;
const LIVING_LIGHT = "lh-light-living-ceiling";
const CURTAINS = [
  { id: "lh-curtain-living", name: "Rèm phòng khách", room: "living" },
  { id: "lh-curtain-guest", name: "Rèm phòng ngủ khách", room: "guest" },
  { id: "lh-curtain-master", name: "Rèm phòng ngủ chính", room: "master" },
  { id: "lh-curtain-bedroom2", name: "Rèm phòng ngủ thứ hai", room: "bedroom2" },
];
const POSITIONS = [0, 25, 50, 75, 100];
const LIVING_ROOM_LABEL = "Phòng khách · ngang mắt";
mkdirSync(OUT, { recursive: true });

const log = { runId: RUN_ID, startedAt: new Date().toISOString(), clock: "performance.now (browser)", scenarios: {}, pageErrors: [] };
const save = () => writeFileSync(`${OUT}/${PREFIX}-curtain-run.json`, JSON.stringify(log, null, 2), "utf-8");

const browser = await launch();
const session = await openLivingSession(browser, "owner", { width: 1440, height: 900 }, {});
const { context, page } = session;
page.on("pageerror", (e) => log.pageErrors.push(String(e.message).slice(0, 200)));

// Records every realtime stream message with its arrival time. Added before the app opens its socket.
await context.addInitScript(() => {
  const Native = window.WebSocket;
  window.__wsMessages = [];
  window.WebSocket = class extends Native {
    constructor(...args) {
      super(...args);
      this.addEventListener("message", (event) => {
        window.__wsMessages.push({ t: performance.now(), data: typeof event.data === "string" ? event.data : null });
      });
    }
  };
});

/** Runs one scenario. A failure records the blocker and diagnostics, then the next scenario still runs. */
async function scenario(name, fn) {
  const entry = { status: "running", steps: [] };
  log.scenarios[name] = entry;
  try {
    await fn(entry);
    entry.status = entry.blocker === undefined ? "passed" : "blocked";
  } catch (error) {
    entry.status = "blocked";
    entry.blocker = String(error.message).slice(0, 300);
    entry.diagnostics = await writeFailureDiagnostics(page, OUT, `${PREFIX}-${name}-blocked`).catch((e) => ({ error: e.message }));
  }
  save();
}

const readDevice = (id) => page.evaluate(async (path) => (await fetch(path)).json(), `/api/v1/homes/home-living/devices/${id}`);
const confirmedPosition = async (id) => (await readDevice(id)).capabilities.find((c) => c.kind === "position")?.value ?? null;
const confirmedOn = async (id) => (await readDevice(id)).capabilities.find((c) => c.kind === "on_off")?.value ?? null;
const frames = () => page.evaluate(() => window.__livingStats?.frames ?? null);
const stats = () => page.evaluate(() => (window.__livingStats ? { ...window.__livingStats } : null));

/** Sends one confirmed command (position or on/off) through the REST path and returns its submit time on the browser clock. */
async function sendCommand(id, capability, value) {
  return page.evaluate(
    async ({ id, capability, value }) => {
      const t0 = performance.now();
      const res = await fetch("/api/v1/homes/home-living/commands", {
        method: "POST",
        headers: { "content-type": "application/json", "x-csrf-token": "dev-csrf", "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({ device_id: id, capability, value }),
      });
      return { t0, httpStatus: res.status, body: await res.json().catch(() => null) };
    },
    { id, capability, value },
  );
}

const sendPosition = (id, value) => sendCommand(id, "position", value);

/** True when a realtime message after t0 carries the device's new position value. */
const streamCarries = (id, value, t0) =>
  page.evaluate(
    ({ id, value, t0 }) => {
      const carries = (node) => {
        if (node === null || typeof node !== "object") return false;
        if (node.id === id && Array.isArray(node.capabilities) && node.capabilities.some((c) => c.kind === "position" && c.value === value)) return true;
        return Object.values(node).some(carries);
      };
      return window.__wsMessages.some((m) => {
        if (m.t < t0 || m.data === null || !m.data.includes(id)) return false;
        try {
          return carries(JSON.parse(m.data));
        } catch {
          return false;
        }
      });
    },
    { id, value, t0 },
  );

/** Waits (bounded) until the device reports the target position in the REST view. */
async function waitConfirmed(id, value, timeoutMs = 30000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if ((await confirmedPosition(id)) === value) return true;
    await page.waitForTimeout(150);
  }
  return false;
}

/**
 * Drives one position change and measures it. Movement frames are the probe frames counted while the panel eases;
 * idle frames are counted over two seconds after the move. A stopped animation shows zero idle frames.
 */
async function moveCurtain(entry, { id, name }, value, { captureName = null } = {}) {
  const before = await frames();
  const sent = await sendPosition(id, value);
  const realtime = { seen: false };
  // A command that repeats the confirmed value may produce no new stream message, so the wait is bounded and short.
  const deadline = Date.now() + 8000;
  while (Date.now() < deadline && !realtime.seen) {
    realtime.seen = await streamCarries(id, value, sent.t0);
    if (!realtime.seen) await page.waitForTimeout(100);
  }
  const movingFrom = await frames();
  await page.waitForTimeout(1500);
  const movingTo = await frames();
  const confirmed = await waitConfirmed(id, value);
  const settledFrom = await frames();
  await page.waitForTimeout(2000);
  const settledTo = await frames();
  const row = {
    curtain: name,
    target: value,
    httpStatus: sent.httpStatus,
    confirmed,
    realtimeDelivered: realtime.seen,
    framesBeforeCommand: before,
    movementFramesIn1_5s: movingTo === null || movingFrom === null ? null : movingTo - movingFrom,
    idleFramesIn2s: settledTo === null || settledFrom === null ? null : settledTo - settledFrom,
    stats: await stats(),
  };
  if (captureName !== null) {
    await page.locator(".stage__canvas canvas:visible").first().screenshot({ path: `${OUT}/${PREFIX}-${captureName}.png` });
    row.capture = `${PREFIX}-${captureName}.png`;
  }
  entry.steps.push(row);
  save();
  return row;
}

/** Opens the Living 3D view with medium quality, the living room framed, and the given simulated time. */
async function show3D(time) {
  // The sidebar entry opens the model page (the dashboard is the default). The model page then shows the 3D canvas.
  if ((await page.locator(".stage__canvas canvas").count()) === 0) {
    await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
    await page.waitForTimeout(1200);
  }
  // The toggle is a .stage button whose label names the view it switches to; it is absent once 3D is shown.
  const toggle = page.locator(".stage button").filter({ hasText: /Mô hình 3D/ }).first();
  if (await toggle.count()) {
    await toggle.click();
    await page.waitForTimeout(1200);
  }
  await page.locator(".stage__canvas canvas").first().waitFor({ state: "attached", timeout: 60000 });
  const details = page.locator("details", { has: page.locator("summary", { hasText: "Kiểm tra chi tiết" }) });
  const quality = page.locator("label", { hasText: "Chất lượng" }).locator("select");
  if (!(await quality.isVisible().catch(() => false)) && (await details.getAttribute("open")) === null) {
    await page.locator("summary", { hasText: "Kiểm tra chi tiết" }).click();
  }
  await quality.waitFor({ state: "visible", timeout: 10000 });
  await quality.selectOption("medium");
  await page.getByRole("button", { name: LIVING_ROOM_LABEL }).click();
  await page.getByRole("group", { name: "Giờ mô phỏng ánh sáng" }).getByRole("button", { name: time, exact: true }).click();
  await page.waitForTimeout(SETTLE_MS);
}

await scenario("preflight", async (entry) => {
  await page.goto(`${BASE}?stats=1`, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  const badge = await page.locator("body").innerText();
  entry.disconnectedBanner = badge.includes("Mất kết nối trực tiếp");
  entry.homeApiStatus = await page.evaluate(async () => (await fetch("/api/v1/homes/home-living")).status);
  entry.streamMessagesAtLoad = await page.evaluate(() => window.__wsMessages.length);
  if (entry.disconnectedBanner) entry.blocker = "Realtime banner visible: stream not connected";
  save();
});

await scenario("setup-noon-lights-off", async (entry) => {
  if ((await confirmedOn(LIVING_LIGHT)) !== false) await sendCommand(LIVING_LIGHT, "on_off", false);
  await show3D("Trưa");
  entry.sceneReady = await waitForSceneReady(page, { timeoutMs: 150000 });
  entry.livingCeilingOn = await confirmedOn(LIVING_LIGHT);
});

await scenario("living-positions-noon", async (entry) => {
  const living = CURTAINS[0];
  // Start from the fully open confirmed state so every later move is a real change.
  if ((await confirmedPosition(living.id)) !== 100) await moveCurtain(entry, living, 100);
  for (const value of [0, 25, 50, 75, 100]) {
    await moveCurtain(entry, living, value, { captureName: `noon-living-${value}` });
  }
});

await scenario("living-animation-frames", async (entry) => {
  const living = CURTAINS[0];
  await moveCurtain(entry, living, 100);
  // Capture the motion itself: three frames taken right after a closing command. The first may be drawn mid-motion.
  const sent = await sendPosition(living.id, 0);
  for (let index = 1; index <= 3; index += 1) {
    await page.waitForTimeout(120);
    await page.locator(".stage__canvas canvas:visible").first().screenshot({ path: `${OUT}/${PREFIX}-anim-living-100-to-0-frame${index}.png` });
  }
  entry.steps.push({ submitted: sent.httpStatus, frames: [1, 2, 3].map((i) => `${PREFIX}-anim-living-100-to-0-frame${i}.png`) });
  await waitConfirmed(living.id, 0);
  entry.steps.push({ confirmedAfter: await confirmedPosition(living.id) });
  save();
});

await scenario("living-interrupted-move", async (entry) => {
  const living = CURTAINS[0];
  await moveCurtain(entry, living, 100);
  // Command closed, then reopen before the first movement settles. The final drawn panel must reach 100.
  await sendPosition(living.id, 0);
  await page.waitForTimeout(250);
  const reversed = await sendPosition(living.id, 100);
  const confirmed = await waitConfirmed(living.id, 100);
  await page.waitForTimeout(2000);
  const idleFrom = await frames();
  await page.waitForTimeout(2000);
  const idleTo = await frames();
  await page.locator(".stage__canvas canvas:visible").first().screenshot({ path: `${OUT}/${PREFIX}-interrupted-living-final-100.png` });
  entry.steps.push({ reversedHttpStatus: reversed.httpStatus, confirmed, idleFramesIn2s: idleTo - idleFrom, capture: `${PREFIX}-interrupted-living-final-100.png` });
});

await scenario("other-curtains-confirmed-positions", async (entry) => {
  for (const curtain of CURTAINS.slice(1)) {
    for (const value of POSITIONS) {
      await moveCurtain(entry, curtain, value);
    }
  }
});

await scenario("living-night", async (entry) => {
  await show3D("Đêm");
  const living = CURTAINS[0];
  await moveCurtain(entry, living, 0, { captureName: "night-living-0" });
  await moveCurtain(entry, living, 100, { captureName: "night-living-100" });
});

await scenario("restore-open", async (entry) => {
  for (const curtain of CURTAINS) {
    if ((await confirmedPosition(curtain.id)) !== 100) await moveCurtain(entry, curtain, 100);
  }
  entry.final = Object.fromEntries(await Promise.all(CURTAINS.map(async (c) => [c.id, await confirmedPosition(c.id)])));
});

log.pageErrors = [...new Set(log.pageErrors)];
log.finishedAt = new Date().toISOString();
save();
await context.close();
await browser.close();
const summary = Object.fromEntries(Object.entries(log.scenarios).map(([k, v]) => [k, v.status]));
console.log(JSON.stringify({ runId: RUN_ID, scenarios: summary, pageErrors: log.pageErrors.length }));
