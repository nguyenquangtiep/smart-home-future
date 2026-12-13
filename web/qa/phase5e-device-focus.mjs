// Phase 5E: device-focus camera for one living device, with the state changed through the real command endpoint.
// Records every POST that the page sends while the camera moves. A camera move must send none.
//   RUN_ID=f1 DEVICE_NAME="Điều hòa phòng ngủ chính" node qa/phase5e-device-focus.mjs
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { BASE, launch, openLivingSession, waitForSceneReady, writeFailureDiagnostics } from "./lib.mjs";

const RUN_ID = process.env.RUN_ID;
const DEVICE_NAME = process.env.DEVICE_NAME ?? "Điều hòa phòng ngủ chính";
const DEVICE_ID = process.env.DEVICE_ID ?? "lh-ac-master";
if (!RUN_ID) throw new Error("RUN_ID is required");
const OUT_DIR = process.env.OUT_DIR ?? join(import.meta.dirname, "../../docs/04_ui_ux_and_frontend/assets/v6-1-living");
const PREFIX = `phase5e-${RUN_ID}-focus-${DEVICE_ID}`;
const API = "/api/v1/homes/home-living";
mkdirSync(OUT_DIR, { recursive: true });

const out = { runId: RUN_ID, device: DEVICE_ID, measuredAt: new Date().toISOString(), steps: [], postsDuringCameraMoves: [], pageErrors: [], blocked: null };
const save = () => writeFileSync(join(OUT_DIR, `${PREFIX}.json`), JSON.stringify(out, null, 2));

async function shot(page, name) {
  await page.locator("canvas:visible").first().scrollIntoViewIfNeeded({ timeout: 60000 });
  await page.locator("canvas:visible").first().screenshot({ path: join(OUT_DIR, `${PREFIX}-${name}.png`), timeout: 90000 });
  return `${PREFIX}-${name}.png`;
}
const sendCommand = (page, capability, value) =>
  page.evaluate(
    async ([path, id, cap, v]) => (await fetch(`${path}/commands`, { method: "POST", headers: { "content-type": "application/json", "x-csrf-token": "dev-csrf", "Idempotency-Key": crypto.randomUUID() }, body: JSON.stringify({ device_id: id, capability: cap, value: v }) })).status,
    [API, DEVICE_ID, capability, value],
  );
const readOnOff = (page) =>
  page.evaluate(async ([path, id]) => {
    const body = await (await fetch(`${path}/devices/${id}`)).json();
    return body.capabilities.find((c) => c.kind === "on_off")?.value ?? null;
  }, [API, DEVICE_ID]);
async function waitOnOff(page, value) {
  const deadline = Date.now() + 20000;
  while (Date.now() < deadline) {
    if ((await readOnOff(page)) === value) return true;
    await page.waitForTimeout(250);
  }
  return false;
}

const browser = await launch();
const session = await openLivingSession(browser, "owner", { width: 1440, height: 900 }, {});
const { context, page } = session;
let cameraMove = false;
page.on("pageerror", (e) => out.pageErrors.push(String(e.message).slice(0, 160)));
page.on("request", (req) => {
  if (req.method() === "POST" && req.url().includes("/commands") && cameraMove) out.postsDuringCameraMoves.push(req.url());
});

try {
  await page.goto(`${BASE}?stats=1`, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await page.getByRole("button", { name: "Nhà Living", exact: true }).first().waitFor({ timeout: 60000 }).catch(() => {});
  await waitForSceneReady(page, { timeoutMs: 120000 });
  await page.locator("details.inspect > summary", { hasText: "Kiểm tra chi tiết" }).click({ timeout: 60000 });

  cameraMove = true;
  const deviceSelect = page.locator("label.inspect__room", { hasText: "Thiết bị" }).locator("select");
  const labels = await deviceSelect.locator("option").allTextContents();
  await deviceSelect.selectOption({ index: labels.findIndex((label) => label.includes(DEVICE_NAME)) });
  await page.waitForTimeout(2500);
  cameraMove = false;
  out.steps.push({ state: "focus-off", image: await shot(page, "1-focus-off") });

  await sendCommand(page, "hvac_mode", process.env.MODE ?? "cool");
  await sendCommand(page, "on_off", true);
  out.steps.push({ state: `focus-on-${process.env.MODE ?? "cool"}-confirmed`, confirmed: await waitOnOff(page, true), image: null });
  await page.waitForTimeout(2500);
  out.steps[out.steps.length - 1].image = await shot(page, `2-focus-on-${process.env.MODE ?? "cool"}`);

  await sendCommand(page, "on_off", false);
  out.steps.push({ state: "focus-after-off-confirmed", confirmed: await waitOnOff(page, false), image: null });
  await page.waitForTimeout(2500);
  out.steps[out.steps.length - 1].image = await shot(page, "3-focus-off-after");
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
