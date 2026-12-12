// Phase 5B closeout probe: isolates the 2D marker step that blocked the lifecycle script.
//
// It runs two variants, one after the other, in a single browser:
//   A. "immediate": clicks the 2D toggle as soon as the 3D page has loaded (the lifecycle script's timing);
//   B. "gated": waits for waitForResponsivePage (frames delivered and draw calls stable) before the same click.
// For each variant it records the time to the 2D marker, the marker label, and the view state, so the two timings can
// be compared on the same machine. Nothing is forced: no click is repeated and no timeout is raised.
//
// Prerequisites as in phase5b-lighting-shots.mjs (API on 127.0.0.1:8000, Vite on BASE_URL). Run from web/:
//   OUT_FILE=../docs/04_ui_ux_and_frontend/assets/v6-1-living/phase5b-closeout-probe-2d.json node qa/phase5b-closeout-probe-2d.mjs
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";
import { BASE, launch, openLivingSession, waitForResponsivePage, writeFailureDiagnostics } from "./lib.mjs";

const OUT_FILE = process.env.OUT_FILE ?? "../docs/04_ui_ux_and_frontend/assets/v6-1-living/phase5b-closeout-probe-2d.json";
const EVIDENCE_DIR = dirname(OUT_FILE);
mkdirSync(EVIDENCE_DIR, { recursive: true });
const STATS_URL = `${BASE}${BASE.includes("?") ? "&" : "?"}stats=1`;
const LIVING_CEILING = "Đèn trần phòng khách";
const MARKER = `[aria-label^="${LIVING_CEILING}:"]`;

const report = { measuredAt: new Date().toISOString(), environment: "Chromium with SwiftShader; not a physical GPU", variants: {} };

async function runVariant(browser, name, gated) {
  const session = await openLivingSession(browser, "owner", { width: 1440, height: 900 });
  const { page, context } = session;
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const steps = {};
  const started = Date.now();
  try {
    await page.goto(STATS_URL, { waitUntil: "networkidle" });
    await page.waitForSelector(".device-card", { timeout: 30000 });
    steps.deviceCardMs = Date.now() - started;
    // The dashboard opens first; "Mô hình 3D" enters the model page, as in the lifecycle script.
    await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
    await page.locator(".stage__canvas canvas").first().waitFor({ state: "attached", timeout: 60000 });
    steps.canvasAttachedMs = Date.now() - started;
    const toggle = page.locator("button.button:has-text('Sơ đồ 2D')").first();
    steps.toggleVisible = (await toggle.count()) > 0;
    if (gated) steps.responsive = await waitForResponsivePage(page);
    const clickAt = Date.now();
    await toggle.click({ timeout: 60000 });
    steps.toggleClickMs = Date.now() - clickAt;
    const markerAt = Date.now();
    await page.locator(MARKER).first().waitFor({ state: "attached", timeout: 60000 });
    steps.markerMs = Date.now() - markerAt;
    steps.markerLabel = await page.locator(MARKER).first().getAttribute("aria-label");
    steps.mode2dShown = (await page.locator(".stage__plan").count()) > 0;
  } catch (error) {
    steps.error = error.message.slice(0, 300);
    steps.diagnostics = await writeFailureDiagnostics(page, EVIDENCE_DIR, `phase5b-closeout-probe-${name}`, MARKER).catch((e) => ({ error: e.message.slice(0, 200) }));
  }
  steps.pageErrors = errors.slice(0, 5);
  steps.totalMs = Date.now() - started;
  report.variants[name] = steps;
  await context.close();
}

const browser = await launch();
try {
  await runVariant(browser, "immediate", false);
  await runVariant(browser, "gated", true);
} finally {
  await browser.close();
}
writeFileSync(OUT_FILE, JSON.stringify(report, null, 2), "utf-8");
console.log(JSON.stringify(report, null, 2));
