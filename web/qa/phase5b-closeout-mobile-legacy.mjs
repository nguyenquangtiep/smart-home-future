// Phase 5B closeout: mobile Living Home and Legacy Home smoke check in one session (390 x 844, touch emulation).
//
// Steps (owner role, session listing both homes):
//   1. Model page -> Living Home (3D), then the 2D plan; open the living ceiling light marker and switch it off from
//      the drawer. The backend state is read back.
//   2. Switch to Legacy Home. Living-only light names must not appear; the Legacy device "Đèn phòng ngủ" is controlled
//      from its 2D marker and its backend state must change.
//   3. Switch back to Living Home. The living ceiling light must still show its confirmed "Tắt" state.
// Each step records its outcome and the canvas count; a failing step is written with diagnostics and the run stops.
// Names and identifiers are read from the backend, not assumed. Note: the Legacy Home also has a device named
// "Đèn trần phòng khách" (dev-living-light), the same name as the Living light, so the Living-only check uses other names.
//
// Prerequisites as in phase5b-lighting-shots.mjs. Run from web/:
//   PHASE_PREFIX=phase5b-closeout-mobile OUT_FILE=../docs/04_ui_ux_and_frontend/assets/v6-1-living/phase5b-closeout-mobile-legacy.json node qa/phase5b-closeout-mobile-legacy.mjs
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";
import { BASE, launch, openSession, waitForResponsivePage, writeFailureDiagnostics } from "./lib.mjs";

const OUT_FILE = process.env.OUT_FILE ?? "../docs/04_ui_ux_and_frontend/assets/v6-1-living/phase5b-closeout-mobile-legacy.json";
const PREFIX = process.env.PHASE_PREFIX ?? "phase5b-closeout-mobile";
const EVIDENCE_DIR = dirname(OUT_FILE);
mkdirSync(EVIDENCE_DIR, { recursive: true });
const STATS_URL = `${BASE}${BASE.includes("?") ? "&" : "?"}stats=1`;
const LIVING_CEILING = "Đèn trần phòng khách";
const LIVING_ONLY_NAMES = ["Đèn cây phòng khách", "Đèn đầu giường phòng ngủ khách", "Đèn trần bếp"];
const LEGACY_DEVICE_NAME = "Đèn phòng ngủ";
const LIVING_API = `${BASE}api/v1/homes/home-living`;
const LEGACY_API = `${BASE}api/v1/homes/home-demo`;

const report = { measuredAt: new Date().toISOString(), environment: "Chromium with SwiftShader, touch emulation at 390 x 844; not a physical phone", steps: [] };
const browser = await launch();
const session = await openSession(browser, "owner", { width: 390, height: 844 }, { mobile: true, scale: 2 });
const { context, page } = session;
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
const pageErrors = [];
page.on("pageerror", (e) => pageErrors.push(e.message));

const apiJson = async (url) => (await context.request.get(url)).json();
const onOffOf = (device) => device.capabilities.find((c) => c.kind === "on_off")?.value ?? null;
const markerFor = (name) => `[aria-label^="${name}:"]`;
const markerText = (name) => page.locator(markerFor(name)).first().getAttribute("aria-label", { timeout: 15000 });
const canvases = () => page.evaluate(() => document.querySelectorAll("canvas").length);
const shot = (name) => page.screenshot({ path: `${EVIDENCE_DIR}/${PREFIX}-${name}.png` });

async function step(label, action) {
  const at = Date.now();
  try {
    const value = await action();
    report.steps.push({ label, ok: true, ms: Date.now() - at, canvases: await canvases(), value: value ?? null });
    return true;
  } catch (error) {
    report.steps.push({ label, ok: false, ms: Date.now() - at, canvases: await canvases().catch(() => null), error: error.message.split("\n")[0].slice(0, 240) });
    report.diagnostics = await writeFailureDiagnostics(page, EVIDENCE_DIR, `${PREFIX}-failure`).catch((e) => ({ error: e.message.slice(0, 200) }));
    return false;
  }
}

/** Opens the 2D plan of the current house and waits until the marker is present. */
async function show2D(markerName) {
  await page.getByRole("button", { name: "Sơ đồ 2D", exact: true }).first().click({ timeout: 60000 });
  await page.locator(markerFor(markerName)).first().waitFor({ state: "attached", timeout: 30000 });
  await waitForResponsivePage(page);
}

/** Opens a marker's drawer, presses the control, and closes the drawer. Returns the label after the change. */
async function commandMarker(markerName, control, expectedSuffix) {
  await page.locator(markerFor(markerName)).first().click({ timeout: 30000 });
  await page.waitForSelector(".drawer", { timeout: 15000 });
  await page.locator(".drawer").getByRole("button", { name: control, exact: true }).click({ timeout: 30000 });
  await page.waitForFunction(
    ({ selector, suffix }) => {
      const m = document.querySelector(selector);
      return m !== null && (m.getAttribute("aria-label") ?? "").endsWith(suffix);
    },
    { selector: markerFor(markerName), suffix: expectedSuffix },
    { timeout: 30000 },
  );
  await page.locator(".drawer button[aria-label='Đóng chi tiết thiết bị']").click({ timeout: 30000 });
  return markerText(markerName);
}

const results = {};
try {
  await step("dashboard at 390 px", async () => {
    await page.goto(STATS_URL, { waitUntil: "networkidle" });
    await page.waitForSelector(".device-card", { timeout: 30000 });
    await shot("01-dashboard");
  });

  await step("model page, Living Home selected", async () => {
    await page.getByRole("button", { name: /Mô hình 3D/ }).first().click({ timeout: 30000 });
    await page.getByRole("button", { name: "Nhà Living", exact: true }).click({ timeout: 30000 });
    await page.waitForFunction(() => document.body.innerText.includes("Mô hình nhà Living"), null, { timeout: 30000 });
    await waitForResponsivePage(page);
    await shot("02-living-model-mobile");
    return { canvases: await canvases() };
  });

  await step("Living light switched on, then off, from its 2D marker (mobile drawer)", async () => {
    await show2D(LIVING_CEILING);
    // Turn the light on first, so the switch-off below is a real change and not a repeat of the current state.
    const start = await apiJson(`${LIVING_API}/devices/lh-light-living-ceiling`);
    if (onOffOf(start) !== true) await commandMarker(LIVING_CEILING, "Bật", "Bật");
    const onConfirmed = onOffOf(await apiJson(`${LIVING_API}/devices/lh-light-living-ceiling`));
    if (onConfirmed !== true) throw new Error("backend on_off is not true after the switch-on command");
    const before = await apiJson(`${LIVING_API}/devices/lh-light-living-ceiling`);
    const label = await commandMarker(LIVING_CEILING, "Tắt", "Tắt");
    await shot("03-living-off-mobile");
    const after = await apiJson(`${LIVING_API}/devices/lh-light-living-ceiling`);
    results.livingBefore = onOffOf(before);
    results.livingStart = onOffOf(start);
    results.livingAfter = onOffOf(after);
    if (onOffOf(after) !== false) throw new Error("backend on_off is not false after the command");
    return { switchedOnFirst: onConfirmed, backendBeforeOff: onOffOf(before), markerAfter: label, backendOnOff: onOffOf(after) };
  });

  await step("Legacy Home shows no Living-only light names", async () => {
    await page.getByRole("button", { name: "Nhà mẫu hiện tại", exact: true }).click({ timeout: 30000 });
    // The Legacy 3D view is not gated here: its scene is rendered continuously on a software renderer, so the frame gate
    // would wait for ever. The text check does not need a responsive frame; the 2D plan below is gated.
    await page.waitForFunction(() => document.body.innerText.includes("Nhà mẫu") || document.body.innerText.includes("Mô hình căn hộ"), null, { timeout: 30000 });
    await page.waitForTimeout(2000);
    const text = await page.evaluate(() => document.body.innerText);
    const leaked = LIVING_ONLY_NAMES.filter((name) => text.includes(name));
    await shot("04-legacy-mobile");
    if (leaked.length > 0) throw new Error(`Living-only names visible on Legacy Home: ${leaked.join(", ")}`);
    return { checkedNames: LIVING_ONLY_NAMES, leaked };
  });

  // Legacy Home devices have no 2D markers in the model page (markers belong to the Living home only), so the Legacy
  // control is the dashboard device card and its detail drawer.
  await step("Legacy device changes state from its dashboard card", async () => {
    const legacyBefore = (await apiJson(`${LEGACY_API}/devices`)).find((d) => d.name === LEGACY_DEVICE_NAME);
    if (legacyBefore === undefined) throw new Error(`Legacy device "${LEGACY_DEVICE_NAME}" not found`);
    await page.getByRole("button", { name: "Tổng quan", exact: true }).first().click({ timeout: 30000 });
    await page.waitForSelector(".device-card", { timeout: 30000 });
    const card = page.locator(`button[aria-label^="${LEGACY_DEVICE_NAME},"]`).first();
    await card.click({ timeout: 30000 });
    await page.waitForSelector(".drawer", { timeout: 15000 });
    const before = onOffOf(legacyBefore);
    const control = before ? "Tắt" : "Bật";
    await page.locator(".drawer").getByRole("button", { name: control, exact: true }).click({ timeout: 30000 });
    await page.waitForTimeout(2500);
    const after = onOffOf(await apiJson(`${LEGACY_API}/devices/${legacyBefore.id}`));
    await shot("05-legacy-device-mobile");
    await page.locator(".drawer button[aria-label='Đóng chi tiết thiết bị']").click({ timeout: 30000 }).catch(() => undefined);
    results.legacyDevice = { id: legacyBefore.id, before, after };
    if (after === before) throw new Error("Legacy device state did not change");
    return { device: legacyBefore.id, before, after };
  });

  await step("back to Living Home: confirmed light state preserved", async () => {
    // The house toggle is on the model page, so the model page is opened first.
    await page.getByRole("button", { name: /Mô hình 3D/ }).first().click({ timeout: 30000 });
    await page.getByRole("button", { name: "Nhà Living", exact: true }).click({ timeout: 30000 });
    await page.waitForFunction(() => document.body.innerText.includes("Mô hình nhà Living"), null, { timeout: 30000 });
    await waitForResponsivePage(page);
    await show2D(LIVING_CEILING);
    const label = await markerText(LIVING_CEILING);
    await shot("06-living-back-mobile");
    if (!label.endsWith("Tắt")) throw new Error(`Living light marker is "${label}" after switching back`);
    return { markerAfterReturn: label, backendOnOff: onOffOf(await apiJson(`${LIVING_API}/devices/lh-light-living-ceiling`)) };
  });
} finally {
  report.results = results;
  report.pageErrors = pageErrors.slice(0, 10);
  report.ok = report.steps.every((s) => s.ok);
  writeFileSync(OUT_FILE, JSON.stringify(report, null, 2), "utf-8");
  await context.close();
  await browser.close();
}
console.log(JSON.stringify(report, null, 2));
