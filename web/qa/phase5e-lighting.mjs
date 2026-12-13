// Phase 5E P5E-7: evening and night lighting, integrated. Each scene sets device states through the existing authorized
// command endpoint and waits until the backend confirms them. Frames are full-size canvas captures (no contact sheets).
// Brightness statistics are computed afterwards from these files with the measurement regions in the V6.1 document.
// Camera changes and time changes send no command; a POST counter covers the command windows only and is reported as such.
//   RUN_ID=l1 node qa/phase5e-lighting.mjs
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { BASE, launch, openLivingSession, waitForSceneReady, writeFailureDiagnostics } from "./lib.mjs";

const RUN_ID = process.env.RUN_ID;
if (!RUN_ID) throw new Error("RUN_ID is required");
const OUT_DIR = process.env.OUT_DIR ?? join(import.meta.dirname, "../../docs/04_ui_ux_and_frontend/assets/v6-1-living");
const PREFIX = `phase5e-${RUN_ID}-light`;
const API = "/api/v1/homes/home-living";
mkdirSync(OUT_DIR, { recursive: true });
const out = { runId: RUN_ID, measuredAt: new Date().toISOString(), scenes: [], frames: [], commandsSent: 0, commandSummary: [], pageErrors: [], blocked: null };
const save = () => writeFileSync(join(OUT_DIR, `${PREFIX}.json`), JSON.stringify(out, null, 2));
let sending = false;

const browser = await launch();
const session = await openLivingSession(browser, "owner", { width: 1440, height: 900 }, {});
const { context, page } = session;
page.on("pageerror", (e) => out.pageErrors.push(String(e.message).slice(0, 160)));
page.on("request", (req) => { if (sending && req.method() === "POST" && req.url().includes("/commands")) out.commandsSent += 1; });

async function frame(name) {
  await page.locator("canvas:visible").first().scrollIntoViewIfNeeded({ timeout: 60000 });
  await page.locator("canvas:visible").first().screenshot({ path: join(OUT_DIR, `${PREFIX}-${name}.png`), timeout: 90000 });
  out.frames.push(name);
  save();
}
const confirmed = (id, kind) => page.evaluate(async ([path, deviceId, k]) => { const b = await (await fetch(`${path}/devices/${deviceId}`)).json(); const c = b.capabilities.find((x) => x.kind === k); return c ? { value: c.value, status: c.status } : null; }, [API, id, kind]);
async function set(id, kind, value) {
  sending = true;
  await page.evaluate(async ([path, deviceId, cap, v]) => fetch(`${path}/commands`, { method: "POST", headers: { "content-type": "application/json", "x-csrf-token": "dev-csrf", "Idempotency-Key": crypto.randomUUID() }, body: JSON.stringify({ device_id: deviceId, capability: cap, value: v }) }), [API, id, kind, value]);
  const deadline = Date.now() + 25000;
  let now = null;
  while (Date.now() < deadline) {
    now = await confirmed(id, kind);
    if (now && now.value === value && (now.status === "confirmed" || now.status === "simulated")) break;
    await page.waitForTimeout(250);
  }
  sending = false;
  const ok = now !== null && now.value === value;
  out.commandSummary.push({ id, kind, value, confirmed: ok });
  return ok;
}
const setLights = async (ids, on) => { const r = []; for (const id of ids) r.push(await set(id, "on_off", on)); return r.every(Boolean); };
const ALL_LIGHTS = ["lh-light-living-ceiling", "lh-light-living-floor", "lh-light-kitchen-ceiling", "lh-light-dining-pendant", "lh-light-master-ceiling", "lh-light-master-bedside-a", "lh-light-master-bedside-b", "lh-light-guest-bedside", "lh-light-bedroom2-bedside"];
const inspect = async (label, name) => {
  const select = page.locator("label.inspect__room", { hasText: "Phòng" }).first().locator("select");
  const labels = await select.locator("option").allTextContents();
  await select.selectOption({ index: labels.findIndex((l) => l.trim() === label) });
  await page.waitForTimeout(2500);
  await frame(name);
};
const floor = async (label, name) => { await page.getByRole("button", { name: label, exact: true }).first().click({ timeout: 60000 }); await page.waitForTimeout(2500); await frame(name); };
const time = async (label) => { await page.getByRole("button", { name: label, exact: true }).click({ timeout: 60000 }); await page.waitForTimeout(3000); };

try {
  await page.goto(`${BASE}?stats=1`, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await page.getByRole("button", { name: "Nhà Living", exact: true }).first().waitFor({ timeout: 60000 }).catch(() => {});
  await waitForSceneReady(page, { timeoutMs: 120000 });
  await page.locator("details.inspect > summary", { hasText: "Kiểm tra chi tiết" }).click({ timeout: 60000 });

  // Scene 1, dusk with artificial lighting on. Living room and dining room lit, kitchen lit, curtains open.
  await time("Hoàng hôn");
  const s1 = [await setLights(ALL_LIGHTS, false), await set("lh-light-living-ceiling", "on_off", true), await set("lh-light-living-floor", "on_off", true), await set("lh-light-dining-pendant", "on_off", true), await set("lh-light-kitchen-ceiling", "on_off", true), await set("lh-curtain-living", "position", 100)];
  await page.getByRole("button", { name: "Toàn nhà", exact: true }).first().click({ timeout: 60000 });
  await page.waitForTimeout(2500);
  out.scenes.push({ id: "S1-dusk-lights-on", confirmed: s1 });
  await frame("s1-overview");
  await inspect("Phòng khách", "s1-living");
  await inspect("Phòng ăn", "s1-dining");
  await inspect("Bếp", "s1-kitchen");

  // Scene 2, night, living-room lights on, living curtains closed. Dining and kitchen dark: adjacent unlit rooms.
  await time("Đêm");
  const s2 = [await set("lh-light-dining-pendant", "on_off", false), await set("lh-light-kitchen-ceiling", "on_off", false), await set("lh-curtain-living", "position", 0), await set("lh-tv-living", "on_off", false)];
  out.scenes.push({ id: "S2-night-living-lights", confirmed: s2 });
  await inspect("Phòng khách", "s2-living");
  await inspect("Phòng ăn", "s2-dining-dark-adjacent");
  // Floor choice must leave the room inspection (fixed in this phase): the overview frame must show no room view.
  await floor("Toàn nhà", "s2-overview-after-room-inspection");

  // Scene 3, night, living lights off and the television on, curtains closed: the screen is the only light.
  const s3 = [await set("lh-light-living-ceiling", "on_off", false), await set("lh-light-living-floor", "on_off", false), await set("lh-tv-living", "on_off", true)];
  out.scenes.push({ id: "S3-night-tv-only", confirmed: s3 });
  await inspect("Phòng khách", "s3-living-tv-room");
  await page.locator("label.inspect__room", { hasText: "Thiết bị" }).locator("select").selectOption("lh-tv-living");
  await page.waitForTimeout(2500);
  await frame("s3-living-tv-device-focus");
  await page.locator("label.inspect__room", { hasText: "Thiết bị" }).locator("select").selectOption("");
  await floor("Toàn nhà", "s3-overview");

  // Scene 4, master room, night: curtains open with the lamps on, then closed with the same lamps on (curtain interaction).
  const s4a = [await set("lh-light-master-ceiling", "on_off", true), await set("lh-light-master-bedside-a", "on_off", true), await set("lh-light-master-bedside-b", "on_off", true), await set("lh-curtain-master", "position", 100)];
  out.scenes.push({ id: "S4a-master-lamps-curtain-open", confirmed: s4a });
  await inspect("Phòng ngủ chính", "s4a-master-curtain-open");
  const s4b = [await set("lh-curtain-master", "position", 0)];
  out.scenes.push({ id: "S4b-master-lamps-curtain-closed", confirmed: s4b });
  await inspect("Phòng ngủ chính", "s4b-master-curtain-closed");

  // Scene 5, upper floor view with the master lamps on and the bedroom-2 lamp off: cross-room comparison.
  await floor("Tầng lầu", "s5-upper-floor");
  await floor("Toàn nhà", "s5-overview");
  save();
} catch (error) {
  out.blocked = String(error.message).slice(0, 300);
  await writeFailureDiagnostics(page, OUT_DIR, PREFIX).catch(() => {});
  save();
  throw error;
} finally {
  sending = false;
  save();
  await context.close();
  await browser.close();
}
