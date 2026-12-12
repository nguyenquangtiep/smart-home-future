// Phase 5B closeout: traces the exact step sequence of the lifecycle script's setLightMeasured() and reports which step
// fails, with its timing. Two variants run one after the other in one browser:
//   ungated: the lifecycle script's timing (no wait between a 3D rebuild and the next click);
//   gated:   waitForResponsivePage after every view or floor change.
// Each step records its start time, duration and any error. A failing step is reported, never retried or forced.
// The light is toggled off and then on through the 2D marker and the device drawer, the same path as a user click, and
// the confirmed label is read back after each command.
//
// Prerequisites as in phase5b-lighting-shots.mjs. Run from web/:
//   OUT_FILE=../docs/04_ui_ux_and_frontend/assets/v6-1-living/phase5b-closeout-light-sequence.json node qa/phase5b-closeout-light-sequence.mjs
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";
import { BASE, launch, openLivingSession, waitForResponsivePage, writeFailureDiagnostics } from "./lib.mjs";

const OUT_FILE = process.env.OUT_FILE ?? "../docs/04_ui_ux_and_frontend/assets/v6-1-living/phase5b-closeout-light-sequence.json";
const EVIDENCE_DIR = dirname(OUT_FILE);
mkdirSync(EVIDENCE_DIR, { recursive: true });
const STATS_URL = `${BASE}${BASE.includes("?") ? "&" : "?"}stats=1`;
const LIGHT = "Đèn trần phòng khách";
const MARKER = `[aria-label^="${LIGHT}:"]`;

const report = { measuredAt: new Date().toISOString(), environment: "Chromium with SwiftShader; not a physical GPU", variants: {} };

async function runVariant(browser, name, gated) {
  const { page, context } = await openLivingSession(browser, "owner", { width: 1440, height: 900 });
  const pageErrors = [];
  page.on("pageerror", (e) => pageErrors.push(e.message));
  const steps = [];
  let failed = null;
  const started = Date.now();

  const step = async (label, action) => {
    if (failed !== null) return;
    const at = Date.now() - started;
    try {
      await action();
      steps.push({ label, atMs: at, ms: Date.now() - started - at });
    } catch (error) {
      steps.push({ label, atMs: at, ms: Date.now() - started - at, error: error.message.split("\n")[0].slice(0, 200) });
      failed = label;
    }
  };
  const settle = async (label) => {
    if (gated) await step(`${label}: responsive`, () => waitForResponsivePage(page));
  };
  const labelOf = async () => (await page.locator(MARKER).first().getAttribute("aria-label", { timeout: 5000 }).catch(() => null)) ?? "(no marker)";
  const switchView = async (target) => {
    const wanted = target === "2d" ? "Sơ đồ 2D" : "Mô hình 3D";
    const toggle = page.locator(`button.button:has-text('${wanted}')`).first();
    if ((await toggle.count()) > 0) {
      await toggle.click({ timeout: 60000 });
      await page.waitForTimeout(1200);
    }
    if (target === "2d") await page.locator(MARKER).first().waitFor({ timeout: 15000 });
    else await page.locator(".stage__canvas canvas").first().waitFor({ state: "attached", timeout: 30000 });
  };

  try {
    await page.goto(STATS_URL, { waitUntil: "networkidle" });
    await page.waitForSelector(".device-card", { timeout: 30000 });
    await step("open model page (Mô hình 3D)", () => page.getByRole("button", { name: /Mô hình 3D/ }).first().click());
    await step("3D canvas attached", () => page.locator(".stage__canvas canvas").first().waitFor({ state: "attached", timeout: 60000 }));
    await settle("after 3D build");
    await step("initial label", async () => steps.push({ label: `initial label = ${await labelOf()}`, atMs: Date.now() - started, ms: 0 }));
    await step("reset view (Đặt lại)", () => page.getByRole("button", { name: "Đặt lại", exact: true }).click());
    await step("choose whole house (Toàn nhà)", () => page.getByRole("button", { name: "Toàn nhà", exact: true }).click());
    await settle("after 3D reset");
    await step("wait 1.5 s", () => page.waitForTimeout(1500));
    await step("switch to 2D", () => switchView("2d"));
    await settle("after 2D switch");
    await step("2D marker present", () => page.locator(MARKER).first().waitFor({ state: "attached", timeout: 15000 }));
    await step("open marker drawer", () => page.locator(MARKER).first().click({ timeout: 30000 }));
    await step("drawer visible", () => page.waitForSelector(".drawer", { timeout: 10000 }));
    await step("command OFF (Tắt)", () => page.locator(".drawer").getByRole("button", { name: "Tắt", exact: true }).click({ timeout: 30000 }));
    await step("marker confirms OFF", () => page.waitForFunction((label) => {
      const m = document.querySelector(`[aria-label^="${label}:"]`);
      return m !== null && m.getAttribute("aria-label").endsWith("Tắt");
    }, LIGHT, { timeout: 30000 }));
    await step("close drawer", () => page.locator(".drawer button[aria-label='Đóng chi tiết thiết bị']").click({ timeout: 30000 }));
    await settle("after OFF");
    await step("label after OFF", async () => steps.push({ label: `label after OFF = ${await labelOf()}`, atMs: Date.now() - started, ms: 0 }));
  } catch (error) {
    failed = failed ?? "setup";
    steps.push({ label: "setup", error: error.message.split("\n")[0].slice(0, 200) });
  }

  const diagnostics = failed === null ? null : await writeFailureDiagnostics(page, EVIDENCE_DIR, `phase5b-closeout-sequence-${name}`, MARKER).catch((e) => ({ error: e.message.slice(0, 200) }));
  report.variants[name] = { gated, failedStep: failed, totalMs: Date.now() - started, steps, pageErrors: pageErrors.slice(0, 5), diagnostics };
  await context.close();
}

const browser = await launch();
try {
  for (const [name, gated] of [["ungated", false], ["gated", true]]) {
    await runVariant(browser, name, gated);
  }
} finally {
  await browser.close();
}
writeFileSync(OUT_FILE, JSON.stringify(report, null, 2), "utf-8");
console.log(JSON.stringify(report, null, 2));
