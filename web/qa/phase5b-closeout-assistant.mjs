// Phase 5B closeout: the AI assistant path for the Living lights, through the real assistant page.
//
// For each Vietnamese request the script types into the assistant, waits for the plan the server created, runs it with
// the plan card's "Thực hiện" button, and then reads back from the server: plan status, the confirmed device state, and
// the audit trail. Finally it opens the 2D plan and reads each light marker. Requests that the deterministic router does
// not support are recorded as they happen, with the truthful outcome; they are not rephrased to pass.
//
// Deterministic-router validation only: no external LLM provider is used, so no provider key is needed.
//
// Prerequisites as in phase5b-lighting-shots.mjs (API on 127.0.0.1:8000, Vite on BASE_URL). Run from web/:
//   OUT_FILE=../docs/04_ui_ux_and_frontend/assets/v6-1-living/phase5b-closeout-assistant.json PHASE_PREFIX=phase5b-closeout-assistant node qa/phase5b-closeout-assistant.mjs
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";
import { BASE, launch, openLivingSession, writeFailureDiagnostics } from "./lib.mjs";

const OUT_FILE = process.env.OUT_FILE ?? "../docs/04_ui_ux_and_frontend/assets/v6-1-living/phase5b-closeout-assistant.json";
const PREFIX = process.env.PHASE_PREFIX ?? "phase5b-closeout-assistant";
const EVIDENCE_DIR = dirname(OUT_FILE);
mkdirSync(EVIDENCE_DIR, { recursive: true });
const HOME = "home-living";
const API = `${BASE}api/v1/homes/${HOME}`;
const WAIT = 30000;

// "Đặt độ sáng ... 50%" stores the brightness of a light that is off and does not turn it on: the expectation below
// records that observed behaviour, it is not a guess that the light should be on.
const COMMANDS = [
  { text: "Bật đèn phòng khách", device: "lh-light-living-ceiling", expect: { on_off: true } },
  { text: "Đặt độ sáng đèn phòng khách ở 80%", device: "lh-light-living-ceiling", expect: { on_off: true, brightness: 80 } },
  { text: "Tắt đèn phòng khách", device: "lh-light-living-ceiling", expect: { on_off: false } },
  { text: "Đặt độ sáng đèn phòng khách ở 50%", device: "lh-light-living-ceiling", expect: { on_off: false, brightness: 50 } },
  { text: "Bật đèn phòng khách", device: "lh-light-living-ceiling", expect: { on_off: true, brightness: 50 } },
  { text: "Tắt đèn đầu giường phòng ngủ khách", device: "lh-light-guest-bedside", expect: { on_off: false } },
  { text: "Bật đèn đầu giường phòng ngủ khách", device: "lh-light-guest-bedside", expect: { on_off: true } },
];

const report = { measuredAt: new Date().toISOString(), environment: "Chromium with SwiftShader; deterministic router, no external LLM", commands: [] };

async function deviceState(context, id) {
  const resp = await context.request.get(`${API}/devices/${id}`);
  const device = await resp.json();
  const values = {};
  for (const capability of device.capabilities ?? []) values[capability.kind] = { value: capability.value, status: capability.status };
  return { httpStatus: resp.status(), connectivity: device.connectivity, values };
}

async function pendingIds(context) {
  const resp = await context.request.get(`${API}/plans`);
  return (await resp.json()).filter((p) => p.plan.status === "pending_approval").map((p) => p.plan.id);
}

async function planStatus(context, planId) {
  const resp = await context.request.get(`${API}/plans/${planId}`);
  return (await resp.json()).status;
}

/** Audit events of this plan: the plan's own events, with the origin and actor the server recorded. */
async function auditOfPlan(context, planId) {
  const resp = await context.request.get(`${API}/audit`);
  const events = await resp.json();
  return events
    .filter((e) => e.detail?.plan_id === planId)
    .map((e) => ({ seq: e.seq, at: e.at, action: e.action, origin: e.origin, actor: e.actor_id, deviceId: e.device_id, detail: e.detail }));
}

async function main() {
  const browser = await launch();
  const { context, page } = await openLivingSession(browser, "owner", { width: 1440, height: 900 });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  try {
    await page.goto(BASE, { waitUntil: "networkidle" });
    await page.getByRole("button", { name: /Trợ lý/ }).first().click();
    await page.getByPlaceholder("Nhập yêu cầu…").waitFor({ timeout: WAIT });

    for (const command of COMMANDS) {
      const entry = { text: command.text, device: command.device, expectedConfirmed: command.expect };
      try {
        const before = new Set(await pendingIds(context));
        entry.beforeState = await deviceState(context, command.device);
        await page.getByPlaceholder("Nhập yêu cầu…").fill(command.text);
        await page.getByRole("button", { name: "Gửi", exact: true }).click();
        await page.getByText("Đang lập kế hoạch…").waitFor({ state: "detached", timeout: WAIT }).catch(() => undefined);
        await page.waitForTimeout(600);
        const after = await pendingIds(context);
        const planId = after.find((id) => !before.has(id)) ?? null;
        entry.planId = planId;
        entry.assistantText = (await page.locator("main, .assistant, body").first().innerText({ timeout: 5000 }).catch(() => "")).split("\n").filter((line) => /Bật|Tắt|Đặt|kế hoạch|Thực hiện|không|Không/.test(line)).slice(-6);
        await page.screenshot({ path: `${EVIDENCE_DIR}/${PREFIX}-${String(COMMANDS.indexOf(command) + 1).padStart(2, "0")}-plan.png` });
        if (planId === null) {
          entry.outcome = "no plan created; the router did not accept the request";
          report.commands.push(entry);
          continue;
        }
        entry.statusBeforeRun = await planStatus(context, planId);
        const run = page.getByRole("button", { name: "Thực hiện", exact: true }).last();
        if ((await run.count()) > 0) await run.click({ timeout: 30000 });
        await page.waitForTimeout(1500);
        entry.statusAfterRun = await planStatus(context, planId);
        entry.afterState = await deviceState(context, command.device);
        entry.audit = await auditOfPlan(context, planId);
        const onOff = entry.afterState.values.on_off?.value;
        const brightness = entry.afterState.values.brightness?.value;
        entry.matchesExpected = onOff === command.expect.on_off && (command.expect.brightness === undefined || brightness === command.expect.brightness);
        await page.screenshot({ path: `${EVIDENCE_DIR}/${PREFIX}-${String(COMMANDS.indexOf(command) + 1).padStart(2, "0")}-after.png` });
      } catch (error) {
        entry.error = error.message.split("\n")[0].slice(0, 240);
        entry.diagnostics = await writeFailureDiagnostics(page, EVIDENCE_DIR, `${PREFIX}-${COMMANDS.indexOf(command) + 1}`).catch((e) => ({ error: e.message.slice(0, 200) }));
      }
      report.commands.push(entry);
    }

    // The 2D plan shows each light's confirmed label, the same source the assistant result is read from.
    await page.goto(BASE, { waitUntil: "networkidle" });
    await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
    await page.getByRole("button", { name: /Sơ đồ 2D/ }).first().click({ timeout: 60000 }).catch(() => undefined);
    report.markers2d = await page.evaluate(() => [...document.querySelectorAll('[aria-label^="Đèn "]')].map((el) => el.getAttribute("aria-label")).filter((label) => /Đèn trần phòng khách|Đèn đầu giường phòng ngủ khách/.test(label)));
    await page.screenshot({ path: `${EVIDENCE_DIR}/${PREFIX}-markers-2d.png` });
  } finally {
    report.pageErrors = errors.slice(0, 10);
    await context.close();
    await browser.close();
  }
  writeFileSync(OUT_FILE, JSON.stringify(report, null, 2), "utf-8");
  console.log(JSON.stringify(report, null, 2));
}

main().catch((error) => {
  report.fatal = error.message.split("\n")[0].slice(0, 300);
  writeFileSync(OUT_FILE, JSON.stringify(report, null, 2), "utf-8");
  console.error(error);
  process.exitCode = 1;
});
