// Phase 5E: representative Auto quality check. One night scene with the living room lit and the television on, captured
// once at Auto and once at Low for comparison. Records the renderer counters from ?stats=1. SwiftShader values are
// software-renderer values; they show the relative resource load only, not GPU performance.
//   RUN_ID=a1 node qa/phase5e-auto-quality.mjs
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { BASE, launch, openLivingSession, waitForSceneReady, writeFailureDiagnostics } from "./lib.mjs";

const RUN_ID = process.env.RUN_ID;
if (!RUN_ID) throw new Error("RUN_ID is required");
const OUT_DIR = process.env.OUT_DIR ?? join(import.meta.dirname, "../../docs/04_ui_ux_and_frontend/assets/v6-1-living");
const PREFIX = `phase5e-${RUN_ID}-auto`;
mkdirSync(OUT_DIR, { recursive: true });
const API = "/api/v1/homes/home-living";
const out = { runId: RUN_ID, measuredAt: new Date().toISOString(), rows: [], pageErrors: [], blocked: null };
const save = () => writeFileSync(join(OUT_DIR, `${PREFIX}.json`), JSON.stringify(out, null, 2));

const browser = await launch();
const session = await openLivingSession(browser, "owner", { width: 1440, height: 900 }, {});
const { context, page } = session;
page.on("pageerror", (e) => out.pageErrors.push(String(e.message).slice(0, 160)));
const send = (id, cap, value) => page.evaluate(async ([path, d, c, v]) => (await fetch(`${path}/commands`, { method: "POST", headers: { "content-type": "application/json", "x-csrf-token": "dev-csrf", "Idempotency-Key": crypto.randomUUID() }, body: JSON.stringify({ device_id: d, capability: c, value: v }) })).status, [API, id, cap, value]);
const counters = () => page.evaluate(() => { const s = window.__livingStats ?? {}; return { frames: s.frames ?? null, drawCalls: s.drawCalls ?? null, triangles: s.triangles ?? null, textures: s.textures ?? null, geometries: s.geometries ?? null, programs: s.programs ?? null, activeLights: s.activeLights ?? null }; });

try {
  await page.goto(`${BASE}?stats=1`, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await page.getByRole("button", { name: "Nhà Living", exact: true }).first().waitFor({ timeout: 60000 }).catch(() => {});
  await waitForSceneReady(page, { timeoutMs: 120000 });
  await page.getByRole("button", { name: "Đêm", exact: true }).click({ timeout: 60000 });
  for (const id of ["lh-light-living-ceiling", "lh-light-living-floor"]) await send(id, "on_off", true);
  await send("lh-tv-living", "on_off", true);
  await page.waitForTimeout(4000);
  await page.locator("details.inspect > summary", { hasText: "Kiểm tra chi tiết" }).click({ timeout: 60000 });
  const select = page.locator("label.inspect__room", { hasText: "Chất lượng" }).locator("select");
  for (const level of ["low", "auto"]) {
    await select.selectOption(level);
    await page.waitForTimeout(7000);
    const selected = await select.inputValue();
    const c = await counters();
    await page.locator("canvas:visible").first().screenshot({ path: join(OUT_DIR, `${PREFIX}-${level}.png`), timeout: 90000 });
    out.rows.push({ selectedOption: selected, ...c, image: `${PREFIX}-${level}.png` });
    save();
  }
} catch (error) {
  out.blocked = String(error.message).slice(0, 300);
  await writeFailureDiagnostics(page, OUT_DIR, PREFIX).catch(() => {});
  save();
  throw error;
} finally {
  save();
  await context.close();
  await browser.close();
}
