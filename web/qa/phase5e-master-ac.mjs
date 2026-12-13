// Phase 5E browser check: the master-bedroom air conditioner (upper floor), with the room's eye-level camera.
// The unit is drawn on the east wall of the master bedroom. The status strip faces into the room, so the view must be
// from inside the room. Screenshots are taken of the 3D canvas itself. The unit is switched through the real command
// endpoint; the screen shows the confirmed value.
//   RUN_ID=m1 node qa/phase5e-master-ac.mjs
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { BASE, launch, openLivingSession, waitForSceneReady, writeFailureDiagnostics } from "./lib.mjs";

const RUN_ID = process.env.RUN_ID;
if (!RUN_ID) throw new Error("RUN_ID is required");
const OUT_DIR = process.env.OUT_DIR ?? join(import.meta.dirname, "../../docs/04_ui_ux_and_frontend/assets/v6-1-living");
const PREFIX = `phase5e-${RUN_ID}-master-ac`;
const API = "/api/v1/homes/home-living";
const AC = "lh-ac-master";
mkdirSync(OUT_DIR, { recursive: true });

const out = { runId: RUN_ID, scenario: "master-ac", measuredAt: new Date().toISOString(), steps: [], pageErrors: [], blocked: null };
const save = () => writeFileSync(join(OUT_DIR, `${PREFIX}.json`), JSON.stringify(out, null, 2));

const readDevice = (page, id) => page.evaluate(async ([path, deviceId]) => (await (await fetch(`${path}/devices/${deviceId}`)).json()), [API, id]);
const sendCommand = (page, deviceId, capability, value) =>
  page.evaluate(
    async ([path, id, cap, v]) => (await fetch(`${path}/commands`, { method: "POST", headers: { "content-type": "application/json", "x-csrf-token": "dev-csrf", "Idempotency-Key": crypto.randomUUID() }, body: JSON.stringify({ device_id: id, capability: cap, value: v }) })).status,
    [API, deviceId, capability, value],
  );
async function waitForOnOff(page, deviceId, value, timeoutMs = 20000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const cap = (await readDevice(page, deviceId)).capabilities.find((c) => c.kind === "on_off");
    if (cap && cap.value === value) return true;
    await page.waitForTimeout(250);
  }
  return false;
}
async function shot(page, name) {
  await page.locator("canvas:visible").first().scrollIntoViewIfNeeded({ timeout: 60000 });
  await page.locator("canvas:visible").first().screenshot({ path: join(OUT_DIR, `${PREFIX}-${name}.png`), timeout: 90000 });
  return `${PREFIX}-${name}.png`;
}

const browser = await launch();
const session = await openLivingSession(browser, "owner", { width: 1440, height: 900 }, {});
const { context, page } = session;
page.on("pageerror", (e) => out.pageErrors.push(String(e.message).slice(0, 160)));

try {
  await page.goto(`${BASE}?stats=1`, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await page.getByRole("button", { name: "Nhà Living", exact: true }).first().waitFor({ timeout: 60000 }).catch(() => {});
  await waitForSceneReady(page, { timeoutMs: 120000 });
  await page.locator("details.inspect > summary", { hasText: "Kiểm tra chi tiết" }).click({ timeout: 60000 });
  const select = page.locator("details.inspect select").first();
  const labels = await select.locator("option").allTextContents();
  await select.selectOption({ index: labels.findIndex((label) => label.includes("Phòng ngủ chính")) });
  await page.waitForTimeout(2000);

  await sendCommand(page, AC, "on_off", false);
  await waitForOnOff(page, AC, false);
  await page.waitForTimeout(2000);
  out.steps.push({ state: "master-ac-off", image: await shot(page, "1-off") });

  await sendCommand(page, AC, "hvac_mode", "cool");
  await sendCommand(page, AC, "on_off", true);
  await waitForOnOff(page, AC, true);
  await page.waitForTimeout(2500);
  out.steps.push({ state: "master-ac-on-cool", image: await shot(page, "2-on-cool") });

  await sendCommand(page, AC, "on_off", false);
  await waitForOnOff(page, AC, false);
} catch (error) {
  out.blocked = String(error.message).slice(0, 300);
  await writeFailureDiagnostics(page, OUT_DIR, PREFIX).catch(() => {});
  throw error;
} finally {
  save();
  await context.close();
  await browser.close();
}
