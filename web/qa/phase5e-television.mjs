// Phase 5E browser check: the television picture at midday and at night, and the dark screen when confirmed off.
// State changes go through the real command endpoint (the same path as the device drawer), so the screen follows the
// confirmed backend state. Screenshots are taken of the 3D canvas itself.
//   RUN_ID=t1 node qa/phase5e-television.mjs
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { BASE, launch, openLivingSession, waitForSceneReady, writeFailureDiagnostics } from "./lib.mjs";

const RUN_ID = process.env.RUN_ID;
if (!RUN_ID) throw new Error("RUN_ID is required");
const OUT_DIR = process.env.OUT_DIR ?? join(import.meta.dirname, "../../docs/04_ui_ux_and_frontend/assets/v6-1-living");
const PREFIX = `phase5e-${RUN_ID}-tv`;
const API = "/api/v1/homes/home-living";
const TV = "lh-tv-living";
mkdirSync(OUT_DIR, { recursive: true });

const out = { runId: RUN_ID, scenario: "tv", measuredAt: new Date().toISOString(), steps: [], pageErrors: [], blocked: null };
const save = () => writeFileSync(join(OUT_DIR, `${PREFIX}.json`), JSON.stringify(out, null, 2), { flag: "wx" });

const readDevice = (page, id) => page.evaluate(async ([path, deviceId]) => (await (await fetch(`${path}/devices/${deviceId}`)).json()), [API, id]);
const sendCommand = (page, deviceId, capability, value) =>
  page.evaluate(
    async ([path, id, cap, v]) => (await fetch(`${path}/commands`, { method: "POST", headers: { "content-type": "application/json", "x-csrf-token": "dev-csrf", "Idempotency-Key": crypto.randomUUID() }, body: JSON.stringify({ device_id: id, capability: cap, value: v }) })).status,
    [API, deviceId, capability, value],
  );
async function waitForConfirmed(page, deviceId, value, timeoutMs = 20000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const device = await readDevice(page, deviceId);
    const cap = device.capabilities.find((c) => c.kind === "on_off");
    // The simulator reports "simulated" for a trusted reading; the UI treats it as confirmed (simulated).
    if (cap && cap.value === value && (cap.status === "confirmed" || cap.status === "simulated")) return true;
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
  await select.selectOption({ index: labels.findIndex((label) => label.includes("Phòng khách")) });
  await page.getByRole("button", { name: "Tường tivi và điều hòa", exact: true }).click({ timeout: 60000 });
  await page.waitForTimeout(1500);

  await sendCommand(page, TV, "on_off", true);
  await waitForConfirmed(page, TV, true);
  await page.waitForTimeout(2000);
  out.steps.push({ state: "tv-on-midday", image: await shot(page, "1-on-midday") });

  await page.getByRole("button", { name: "Đêm", exact: true }).click({ timeout: 60000 });
  await page.waitForTimeout(4000);
  out.steps.push({ state: "tv-on-night", image: await shot(page, "2-on-night") });

  await sendCommand(page, TV, "on_off", false);
  await waitForConfirmed(page, TV, false);
  await page.waitForTimeout(2000);
  out.steps.push({ state: "tv-off-night", image: await shot(page, "3-off-night") });
  save();
} catch (error) {
  out.blocked = String(error.message).slice(0, 300);
  await writeFailureDiagnostics(page, OUT_DIR, PREFIX).catch(() => {});
  save();
  throw error;
} finally {
  await context.close();
  await browser.close();
}
