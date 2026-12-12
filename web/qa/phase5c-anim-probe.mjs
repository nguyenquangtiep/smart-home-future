// Phase 5C diagnostic: does a confirmed living-curtain move request render frames while it eases?
// Samples the renderer frame counter every 100 ms for two seconds after one REST command, on the Living model page.
// Run from web/ with API and Vite running:  RUN_ID=probe1 node qa/phase5c-anim-probe.mjs
import { mkdirSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { BASE, launch, openLivingSession, waitForSceneReady } from "./lib.mjs";

const OUT = process.env.OUT_DIR ?? fileURLToPath(new URL("../../docs/04_ui_ux_and_frontend/assets/v6-1-living", import.meta.url));
const RUN_ID = process.env.RUN_ID ?? "probe1";
const CURTAIN = "lh-curtain-living";
mkdirSync(OUT, { recursive: true });

const browser = await launch();
const { context, page } = await openLivingSession(browser, "owner", { width: 1440, height: 900 }, {});
const out = { runId: RUN_ID, samples: [], error: null, trace: [] };
page.on("console", (m) => { if (m.text().includes("[curtain-trace]")) out.trace.push(m.text()); if (m.type() === "error" || m.type() === "warning") out.consoleErrors = [...(out.consoleErrors ?? []), m.text().slice(0, 300)]; });
page.on("pageerror", (e) => { out.pageErrors = [...(out.pageErrors ?? []), String(e.stack ?? e.message).slice(0, 600)]; });
try {
  await page.goto(`${BASE}?stats=1`, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  if ((await page.locator(".stage__canvas canvas").count()) === 0) {
    await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
    await page.waitForTimeout(1200);
  }
  await page.locator(".stage__canvas canvas").first().waitFor({ state: "attached", timeout: 60000 });
  out.sceneReady = await waitForSceneReady(page, { timeoutMs: 150000 });
  const position = () => page.evaluate(async (id) => (await (await fetch(`/api/v1/homes/home-living/devices/${id}`)).json()).capabilities.find((c) => c.kind === "position").value, CURTAIN);
  const start = await position();
  const target = start === 0 ? 100 : 0;
  await page.waitForTimeout(3000);
  out.idleBefore = { frames: await page.evaluate(() => window.__livingStats.frames) };
  const t0 = await page.evaluate(async ({ id, value }) => {
    const t = performance.now();
    await fetch("/api/v1/homes/home-living/commands", {
      method: "POST",
      headers: { "content-type": "application/json", "x-csrf-token": "dev-csrf", "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({ device_id: id, capability: "position", value }),
    });
    return t;
  }, { id: CURTAIN, value: target });
  out.startPosition = start;
  out.target = target;
  for (let i = 0; i < 80; i += 1) {
    const sample = await page.evaluate(() => ({ at: performance.now(), frames: window.__livingStats.frames }));
    out.samples.push({ ms: Math.round(sample.at - t0), frames: sample.frames });
    await page.waitForTimeout(100);
  }
  out.confirmedAfter = await position();
} catch (error) {
  out.error = String(error.message).slice(0, 300);
} finally {
  writeFileSync(`${OUT}/phase5c-${RUN_ID}-anim-probe.json`, JSON.stringify(out, null, 2), "utf-8");
  await context.close();
  await browser.close();
}
console.log(JSON.stringify({ target: out.target, confirmedAfter: out.confirmedAfter, error: out.error, frames: out.samples.map((s) => `${s.ms}:${s.frames}`).join(" ") }));
