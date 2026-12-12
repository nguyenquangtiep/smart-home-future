// Phase 5C bounded performance run for the living-room curtain on the software renderer (SwiftShader). Measures:
// command -> stream (the page's WebSocket delivers the confirmed value), command -> rendered settle (the drawn fabric
// reaches the confirmed closure), renderer counters at idle, and resource counts after each move cycle.
// Uses ?stats=1 (measurement-only flag). All values are software-rendered; they are not GPU or device numbers.
//   RUN_ID=pf1 CYCLES=3 node qa/phase5c-closeout-perf.mjs
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { BASE, launch, openLivingSession, waitForSceneReady, writeFailureDiagnostics } from "./lib.mjs";

const RUN_ID = process.env.RUN_ID;
if (!RUN_ID) throw new Error("RUN_ID is required");
const CYCLES = Number(process.env.CYCLES ?? 3);
const OUT_DIR = process.env.OUT_DIR ?? join(import.meta.dirname, "../../docs/04_ui_ux_and_frontend/assets/v6-1-living");
const PREFIX = `phase5c-closeout-perf-${RUN_ID}`;
const CURTAIN = "lh-curtain-living";
const API = "/api/v1/homes/home-living";
mkdirSync(OUT_DIR, { recursive: true });

const out = { runId: RUN_ID, cycles: CYCLES, measuredAt: new Date().toISOString(), renderer: "SwiftShader (software)", cycleResults: [], idle: [], blocked: null, pageErrors: [] };
const save = () => writeFileSync(join(OUT_DIR, `${PREFIX}.json`), JSON.stringify(out, null, 2), { flag: "wx" });

const browser = await launch();
const session = await openLivingSession(browser, "owner", { width: 1440, height: 900 }, {});
const { context, page } = session;
page.on("pageerror", (e) => out.pageErrors.push(String(e.message).slice(0, 160)));
// Clock: performance.now() in the page for every event, so all intervals share one browser clock.
await context.addInitScript(() => {
  const Native = window.WebSocket;
  window.__wsDeliveries = [];
  window.WebSocket = class extends Native {
    constructor(...args) {
      super(...args);
      this.addEventListener("message", (event) => {
        if (typeof event.data === "string" && event.data.includes('"device.view"')) window.__wsDeliveries.push({ t: performance.now(), data: event.data });
      });
    }
  };
});

const restPosition = () =>
  page.evaluate(async ([path, id]) => (await (await fetch(`${path}/devices/${id}`)).json()).capabilities.find((c) => c.kind === "position")?.value ?? null, [API, CURTAIN]);

// Sends one command and returns the page-clock time of the request, so stream delivery can be matched to it.
const sendCommand = (value) =>
  page.evaluate(
    async ([path, id, v]) => {
      const t = performance.now();
      const status = (await fetch(`${path}/commands`, { method: "POST", headers: { "content-type": "application/json", "x-csrf-token": "dev-csrf", "Idempotency-Key": crypto.randomUUID() }, body: JSON.stringify({ device_id: id, capability: "position", value: v }) })).status;
      return { status, t };
    },
    [API, CURTAIN, value],
  );

// Time (ms, page clock) at which a stream message first carried the value for the living curtain after t0.
const streamDeliveryAt = (t0, value) =>
  page.evaluate(
    ([id, v, since]) => {
      const hit = window.__wsDeliveries.find((m) => {
        if (m.t < since || !m.data.includes(id)) return false;
        const carries = (node) => node !== null && typeof node === "object" && ((node.id === id && Array.isArray(node.capabilities) && node.capabilities.some((c) => c.kind === "position" && c.value === v)) || Object.values(node).some(carries));
        try { return carries(JSON.parse(m.data)); } catch { return false; }
      });
      return hit ? hit.t : null;
    },
    [CURTAIN, value, t0],
  );

const drawnLiving = () => page.evaluate(() => {
  const d = window.__livingCurtainDrawn ? window.__livingCurtainDrawn() : {};
  return d["curtain-west"] ?? null;
});
const counters = () => page.evaluate(() => {
  const s = window.__livingStats;
  if (!s) return null;
  return { frames: s.frames, drawCalls: s.drawCalls, triangles: s.triangles, geometries: s.geometries, textures: s.textures, programs: s.programs, activeLights: s.activeLights, shadowPasses: s.shadowPasses };
});

try {
  await page.goto(`${BASE}?stats=1`, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await waitForSceneReady(page, { timeoutMs: 120000 });
  // Confirmed start at fully open, then idle baseline.
  await sendCommand(100);
  for (let i = 0; i < 40 && (await restPosition()) !== 100; i += 1) await page.waitForTimeout(250);
  await page.waitForTimeout(3000);
  out.idle.push({ label: "baseline", ...(await counters()) });

  for (let cycle = 1; cycle <= CYCLES; cycle += 1) {
    const target = cycle % 2 === 1 ? 0 : 100;
    const cmd = await sendCommand(target);
    const deadline = Date.now() + 90000;
    let confirmedAt = null;
    let deliveredAt = null;
    while (Date.now() < deadline && (confirmedAt === null || deliveredAt === null)) {
      if (confirmedAt === null && (await restPosition()) === target) confirmedAt = await page.evaluate(() => performance.now());
      if (deliveredAt === null) deliveredAt = await streamDeliveryAt(cmd.t, target);
      await page.waitForTimeout(100);
    }
    // Rendered settle: the drawn fabric within 0.01 of the confirmed closure.
    const goal = 1 - target / 100;
    let settledAt = null;
    while (Date.now() < deadline && settledAt === null) {
      const v = await drawnLiving();
      if (v !== null && Math.abs(v - goal) < 0.01) settledAt = await page.evaluate(() => performance.now());
      else await page.waitForTimeout(150);
    }
    const afterMove = await counters();
    // Idle: no further moves; frames should stop advancing once the animation has completed.
    await page.waitForTimeout(4000);
    const idleA = await counters();
    await page.waitForTimeout(4000);
    const idleB = await counters();
    out.cycleResults.push({
      cycle,
      target,
      commandStatus: cmd.status,
      commandToConfirmedMs: confirmedAt === null ? null : Math.round(confirmedAt - cmd.t),
      commandToStreamMs: deliveredAt === null ? null : Math.round(deliveredAt - cmd.t),
      commandToRenderedSettleMs: settledAt === null ? null : Math.round(settledAt - cmd.t),
      afterMove,
      framesAdvancedInIdleWindow: idleB && idleA ? idleB.frames - idleA.frames : null,
      idleCounters: idleB,
    });
    out.idle.push({ label: `after-cycle-${cycle}`, ...idleB });
  }
} catch (error) {
  out.blocked = String(error.message ?? error).slice(0, 300);
  await writeFailureDiagnostics(page, OUT_DIR, `${PREFIX}-blocked`).catch(() => {});
} finally {
  save();
  console.log(`DONE perf blocked=${out.blocked ? "yes" : "no"} cycles=${out.cycleResults.length} pageErrors=${out.pageErrors.length}`);
  await context.close();
  await browser.close();
}
