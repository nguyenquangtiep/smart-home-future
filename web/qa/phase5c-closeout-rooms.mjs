// Phase 5C closeout: room-by-room curtain daylight captures for the four registered curtain rooms.
//
// For each room the script frames the room in the Living 3D view at one simulated time with all ceiling and floor
// lights off, sets that room's curtain to a confirmed closed (0) and open (100) position through the REST command
// path, and saves one capture per state. The room's curtain is restored to open at the end. Position is the only
// device state it changes; no light command is sent. Every capture name starts with the given PREFIX, so earlier
// evidence is never overwritten.
//
// Run from web/ with API and Vite running:
//   RUN_ID=base1 PREFIX=phase5c-closeout-base TIME=Trưa node qa/phase5c-closeout-rooms.mjs
import { mkdirSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { BASE, launch, openLivingSession, waitForSceneReady, writeFailureDiagnostics } from "./lib.mjs";

const OUT = process.env.OUT_DIR ?? fileURLToPath(new URL("../../docs/04_ui_ux_and_frontend/assets/v6-1-living", import.meta.url));
const RUN_ID = process.env.RUN_ID ?? "run1";
const PREFIX = process.env.PREFIX ?? `phase5c-closeout-${RUN_ID}`;
const TIME = process.env.TIME ?? "Trưa";
const ROOMS = [
  { key: "living", curtain: "lh-curtain-living", select: null, label: "Phòng khách · ngang mắt" },
  { key: "master", curtain: "lh-curtain-master", select: "lh-master" },
  { key: "guest", curtain: "lh-curtain-guest", select: "lh-guest" },
  { key: "bedroom2", curtain: "lh-curtain-bedroom2", select: "lh-bedroom-2" },
];
// All nine registered lights (src/smarthome/living_home.py).
const LIGHTS = [
  "lh-light-living-ceiling",
  "lh-light-living-floor",
  "lh-light-kitchen-ceiling",
  "lh-light-dining-pendant",
  "lh-light-master-ceiling",
  "lh-light-master-bedside-a",
  "lh-light-master-bedside-b",
  "lh-light-guest-bedside",
  "lh-light-bedroom2-bedside",
];
mkdirSync(OUT, { recursive: true });
const log = { runId: RUN_ID, prefix: PREFIX, time: TIME, quality: "medium", steps: [], blocked: [], pageErrors: [] };
const save = () => writeFileSync(`${OUT}/${PREFIX}-run.json`, JSON.stringify(log, null, 2), "utf-8");

const browser = await launch();
const session = await openLivingSession(browser, "owner", { width: 1440, height: 900 }, {});
const { context, page } = session;
page.on("pageerror", (e) => log.pageErrors.push(String(e.message).slice(0, 200)));

const readDevice = (id) => page.evaluate(async (path) => (await fetch(path)).json(), `/api/v1/homes/home-living/devices/${id}`);
const confirmed = async (id, kind) => (await readDevice(id)).capabilities.find((c) => c.kind === kind)?.value ?? null;

async function command(id, capability, value) {
  return page.evaluate(
    async ({ id, capability, value }) => {
      const res = await fetch("/api/v1/homes/home-living/commands", {
        method: "POST",
        headers: { "content-type": "application/json", "x-csrf-token": "dev-csrf", "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({ device_id: id, capability, value }),
      });
      return res.status;
    },
    { id, capability, value },
  );
}

async function waitConfirmed(id, kind, value, timeoutMs = 30000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if ((await confirmed(id, kind)) === value) return true;
    await page.waitForTimeout(200);
  }
  return false;
}

async function show(room) {
  if ((await page.locator(".stage__canvas canvas").count()) === 0) {
    await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
    await page.waitForTimeout(1200);
  }
  await page.locator(".stage__canvas canvas").first().waitFor({ state: "attached", timeout: 60000 });
  const quality = page.locator("label", { hasText: "Chất lượng" }).locator("select");
  if (!(await quality.isVisible().catch(() => false))) {
    await page.locator("summary", { hasText: "Kiểm tra chi tiết" }).click();
  }
  await quality.waitFor({ state: "visible", timeout: 10000 });
  await quality.selectOption("medium");
  if (room.select === null) {
    await page.getByRole("button", { name: room.label }).click();
  } else {
    await page.locator("label.inspect__room").first().locator("select").selectOption(room.select);
  }
  await page.getByRole("group", { name: "Giờ mô phỏng ánh sáng" }).getByRole("button", { name: TIME, exact: true }).click();
  // EXTERIOR=hidden turns off the procedural exterior scene (same toggle as the Phase 5B ablation).
  if (process.env.EXTERIOR === "hidden") {
    const exteriorBox = page.locator("label.inspect__check", { hasText: "Hiện cảnh ngoài cửa sổ" }).locator("input");
    if (await exteriorBox.isChecked()) await exteriorBox.click();
  }
  await page.waitForTimeout(3000);
}

async function capture(name) {
  const file = `${PREFIX}-${name}.png`;
  await page.locator(".stage__canvas canvas:visible").first().screenshot({ path: `${OUT}/${file}` });
  return file;
}

try {
  await page.goto(`${BASE}?stats=1`, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  // Lights off so only daylight and the fixed environment differ between states.
  for (const id of LIGHTS) {
    if ((await confirmed(id, "on_off")) === true) await command(id, "on_off", false);
  }
  for (const room of ROOMS) {
    const entry = { room: room.key, states: {} };
    try {
      await show(room);
      entry.sceneReady = await waitForSceneReady(page, { timeoutMs: 150000 });
      for (const [state, value] of [["open", 100], ["half", 50], ["closed", 0]]) {
        const status = await command(room.curtain, "position", value);
        entry.states[state] = { httpStatus: status, confirmed: await waitConfirmed(room.curtain, "position", value) };
        await page.waitForTimeout(2500);
        entry.states[state].capture = await capture(`${room.key}-${state}`);
      }
      entry.stats = await page.evaluate(() => (window.__livingStats ? { ...window.__livingStats, frameTimes: undefined } : null));
    } catch (error) {
      log.blocked.push({ room: room.key, reason: String(error.message).slice(0, 300) });
      await writeFailureDiagnostics(page, OUT, `${PREFIX}-${room.key}-blocked`).catch(() => {});
    }
    log.steps.push(entry);
    save();
  }
  // Restore every room curtain to open.
  for (const room of ROOMS) {
    if ((await confirmed(room.curtain, "position")) !== 100) await command(room.curtain, "position", 100);
    await waitConfirmed(room.curtain, "position", 100).catch(() => {});
  }
  log.finalPositions = Object.fromEntries(await Promise.all(ROOMS.map(async (r) => [r.curtain, await confirmed(r.curtain, "position")])));
} finally {
  log.finishedAt = new Date().toISOString();
  save();
  await context.close();
  await browser.close();
}
console.log(JSON.stringify({ prefix: PREFIX, rooms: log.steps.map((s) => s.room), blocked: log.blocked.length, pageErrors: log.pageErrors.length, finalPositions: log.finalPositions }));
