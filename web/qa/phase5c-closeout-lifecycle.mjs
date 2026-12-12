// Phase 5C closeout lifecycle checks: quality presets, reduced motion and reload consistency for the living-room
// curtain. One scenario per execution (SCENARIO env), each opening one browser that is closed afterwards.
// Backend state is read over REST before and after every step; a quality change must not issue any command.
//   RUN_ID=lc1 SCENARIO=quality node qa/phase5c-closeout-lifecycle.mjs
// Scenarios: quality | reduced-motion | reload
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { BASE, launch, openLivingSession, writeFailureDiagnostics } from "./lib.mjs";

const RUN_ID = process.env.RUN_ID;
const SCENARIO = process.env.SCENARIO;
if (!RUN_ID || !SCENARIO) throw new Error("RUN_ID and SCENARIO are required");
const OUT_DIR = process.env.OUT_DIR ?? join(import.meta.dirname, "../../docs/04_ui_ux_and_frontend/assets/v6-1-living");
const PREFIX = `phase5c-closeout-lc-${RUN_ID}-${SCENARIO}`;
const CURTAIN = "lh-curtain-living";
const API = "/api/v1/homes/home-living";
mkdirSync(OUT_DIR, { recursive: true });

const out = { runId: RUN_ID, scenario: SCENARIO, measuredAt: new Date().toISOString(), steps: [], pageErrors: [], commandRequests: 0, blocked: null };
const save = () => writeFileSync(join(OUT_DIR, `${PREFIX}.json`), JSON.stringify(out, null, 2), { flag: "wx" });

const restPosition = (page) =>
  page.evaluate(
    async ([path, id]) => {
      const body = await (await fetch(`${path}/devices/${id}`)).json();
      return body.capabilities.find((c) => c.kind === "position")?.value ?? null;
    },
    [API, CURTAIN],
  );

const sendCommand = (page, value) =>
  page.evaluate(
    async ([path, id, v]) =>
      (
        await fetch(`${path}/commands`, {
          method: "POST",
          headers: { "content-type": "application/json", "x-csrf-token": "dev-csrf", "Idempotency-Key": crypto.randomUUID() },
          body: JSON.stringify({ device_id: id, capability: "position", value: v }),
        })
      ).status,
    [API, CURTAIN, value],
  );

async function waitForPosition(page, value, timeoutMs = 20000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if ((await restPosition(page)) === value) return true;
    await page.waitForTimeout(300);
  }
  return false;
}

const browser = await launch();
const session = await openLivingSession(browser, "owner", { width: 1440, height: 900 }, {});
const { context, page } = session;
page.on("pageerror", (e) => out.pageErrors.push(String(e.message).slice(0, 160)));
page.on("request", (req) => {
  if (req.method() === "POST" && req.url().includes("/commands")) out.commandRequests += 1;
});

try {
  if (SCENARIO === "quality") {
    await page.goto(BASE, { waitUntil: "networkidle" });
    await page.waitForSelector(".device-card", { timeout: 30000 });
    if ((await sendCommand(page, 50)) !== 202 || !(await waitForPosition(page, 50))) throw new Error("setup: curtain did not reach 50");
    await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
    await page.locator("details.inspect > summary", { hasText: "Kiểm tra chi tiết" }).click({ timeout: 60000 });
    const select = page.getByLabel("Chất lượng");
    await select.waitFor({ state: "visible", timeout: 60000 });
    for (const value of ["low", "medium", "high", "auto"]) {
      const commandsBefore = out.commandRequests;
      await select.selectOption(value);
      await page.waitForTimeout(3000);
      const position = await restPosition(page);
      out.steps.push({ quality: value, backendPosition: position, positionUnchanged: position === 50, commandsIssued: out.commandRequests - commandsBefore });
    }
  }

  if (SCENARIO === "reduced-motion") {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto(BASE, { waitUntil: "networkidle" });
    await page.waitForSelector(".device-card", { timeout: 30000 });
    const reachedZero = (await sendCommand(page, 0)) === 202 && (await waitForPosition(page, 0));
    const start = Date.now();
    const status = await sendCommand(page, 100);
    const reachedFull = status === 202 && (await waitForPosition(page, 100));
    out.steps.push({ reducedMotionMatches: await page.evaluate(() => matchMedia("(prefers-reduced-motion: reduce)").matches), closedFirst: reachedZero, requestStatus: status, backendReachedFull: reachedFull, backendSeconds: Math.round((Date.now() - start) / 100) / 10 });
    await page.waitForTimeout(1500);
    out.steps.push({ finalBackendPosition: await restPosition(page) });
  }

  if (SCENARIO === "reload") {
    await page.goto(BASE, { waitUntil: "networkidle" });
    await page.waitForSelector(".device-card", { timeout: 30000 });
    const set = (await sendCommand(page, 25)) === 202 && (await waitForPosition(page, 25));
    out.steps.push({ setTo25: set });
    await page.reload({ waitUntil: "networkidle" });
    await page.waitForSelector(".device-card", { timeout: 30000 });
    await page.waitForTimeout(2000);
    out.steps.push({ afterReloadBackendPosition: await restPosition(page) });
    await sendCommand(page, 100);
    await waitForPosition(page, 100);
    out.steps.push({ restoredTo100: (await restPosition(page)) === 100 });
  }
} catch (error) {
  out.blocked = String(error.message ?? error).slice(0, 300);
  await writeFailureDiagnostics(page, OUT_DIR, `${PREFIX}-blocked`).catch(() => {});
} finally {
  save();
  console.log(`DONE ${SCENARIO} blocked=${out.blocked ? "yes" : "no"} pageErrors=${out.pageErrors.length} steps=${out.steps.length}`);
  await context.close();
  await browser.close();
}
