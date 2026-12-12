// Phase 5B checkpoint 3: confirmed-state-to-frame latency, measured in one browser on one clock (performance.now).
// The 3D view stays open, so the renderer probe exists for every change. Each cycle sends one confirmed on/off command
// for the living ceiling light (REST, the same path as the app) and records three points on the browser clock:
//   t0  command submitted (before fetch)
//   t1  the realtime stream delivers the confirmed device state (first message for the light with the target value);
//       this is when the frontend receives the confirmed state
//   t2  the first completed renderer frame whose probe light count differs from before (scene reflects the state)
// Reported: command_to_stream_ms (t1-t0, includes backend verification and transport), stream_to_frame_ms (t2-t1),
// command_to_frame_ms (t2-t0). The backend clock is not used, so no server time is mixed in.
// Run from web/ with API and Vite running:  RUN_ID=run24 node qa/phase5b-final-latency.mjs
import { mkdirSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { BASE, launch, openLivingSession, waitForSceneReady, writeFailureDiagnostics } from "./lib.mjs";

const OUT = process.env.OUT_DIR ?? fileURLToPath(new URL("../../docs/04_ui_ux_and_frontend/assets/v6-1-living", import.meta.url));
const RUN_ID = process.env.RUN_ID ?? "run24";
const CYCLES = Number(process.env.CYCLES ?? 5);
const LIGHT_ID = "lh-light-living-ceiling";
const PREFIX = `phase5b-final-${RUN_ID}-latency`;
mkdirSync(OUT, { recursive: true });
const out = { runId: RUN_ID, measuredAt: new Date().toISOString(), clock: "performance.now (browser)", quality: "medium", cycles: [], blocked: [] };
const save = () => writeFileSync(`${OUT}/${PREFIX}.json`, JSON.stringify(out, null, 2), "utf-8");

const browser = await launch();
const session = await openLivingSession(browser, "owner", { width: 1440, height: 900 }, {});
const { context, page } = session;
const pageErrors = [];
page.on("pageerror", (e) => pageErrors.push(String(e.message).slice(0, 200)));
// Record every stream message with its arrival time. Added before the app opens its socket.
await context.addInitScript(() => {
  const Native = window.WebSocket;
  window.__wsMessages = [];
  window.WebSocket = class extends Native {
    constructor(...args) {
      super(...args);
      this.addEventListener("message", (event) => {
        window.__wsMessages.push({ t: performance.now(), data: typeof event.data === "string" ? event.data : null });
      });
    }
  };
});
try {
  await page.goto(`${BASE}?stats=1`, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await page.locator(".stage__canvas canvas").first().waitFor({ state: "attached", timeout: 60000 });
  out.sceneReady = await waitForSceneReady(page, { timeoutMs: 150000 });

  // Frame sampler: records the first completed frame after arming whose probe light count differs from before.
  await page.evaluate(() => {
    const state = { armed: false, lightsBefore: null, frameAt: null, lightsAfter: null };
    window.__latency = state;
    let lastFrames = -1;
    const sample = () => {
      const s = window.__livingStats;
      if (s !== undefined && s.frames !== lastFrames) {
        lastFrames = s.frames;
        if (state.armed && state.frameAt === null && state.lightsBefore !== null && s.activeLights !== state.lightsBefore) {
          state.frameAt = performance.now();
          state.lightsAfter = s.activeLights;
        }
      }
      requestAnimationFrame(sample);
    };
    requestAnimationFrame(sample);
  });

  const readOn = () =>
    page.evaluate(async (id) => (await (await fetch(`/api/v1/homes/home-living/devices/${id}`)).json()).capabilities.find((c) => c.kind === "on_off").value, LIGHT_ID);

  for (let cycle = 0; cycle < CYCLES; cycle += 1) {
    const before = await readOn();
    const target = !before;
    const entry = { cycle: cycle + 1, from: before, to: target };
    try {
      await page.evaluate(() => {
        window.__latency.armed = true;
        window.__latency.frameAt = null;
        window.__latency.lightsAfter = null;
        window.__latency.lightsBefore = window.__livingStats?.activeLights ?? null;
      });
      entry.lightsBefore = await page.evaluate(() => window.__latency.lightsBefore);
      const submitted = await page.evaluate(
        async ({ id, value }) => {
          const t0 = performance.now();
          window.__cycleT0 = t0;
          const res = await fetch("/api/v1/homes/home-living/commands", {
            method: "POST",
            headers: { "content-type": "application/json", "x-csrf-token": "dev-csrf", "Idempotency-Key": crypto.randomUUID() },
            body: JSON.stringify({ device_id: id, capability: "on_off", value }),
          });
          return { t0, status: res.status, post: (await res.json()).status };
        },
        { id: LIGHT_ID, value: target },
      );
      entry.httpStatus = submitted.status;
      entry.commandStatus = submitted.post;
      // Wait for the first stream message that carries the light's confirmed target value after t0.
      const deadline = Date.now() + 90000;
      let streamAt = null;
      while (Date.now() < deadline && streamAt === null) {
        streamAt = await page.evaluate(({ id, value, t0 }) => {
          // A device state can arrive as a device.view or inside a snapshot, so the match searches the whole message.
          const carries = (node) => {
            if (node === null || typeof node !== "object") return false;
            if (node.id === id && Array.isArray(node.capabilities) && node.capabilities.some((c) => c.kind === "on_off" && c.value === value)) return true;
            return Object.values(node).some(carries);
          };
          const hit = window.__wsMessages.find((m) => {
            if (m.t < t0 || m.data === null || !m.data.includes(id)) return false;
            let msg = null;
            try { msg = JSON.parse(m.data); } catch { return false; }
            return carries(msg);
          });
          return hit === undefined ? null : hit.t;
        }, { id: LIGHT_ID, value: target, t0: submitted.t0 });
        if (streamAt === null) await page.waitForTimeout(100);
      }
      let frameAt = null;
      let lightsAfter = null;
      while (Date.now() < deadline && frameAt === null) {
        const state = await page.evaluate(() => window.__latency);
        frameAt = state.frameAt;
        lightsAfter = state.lightsAfter;
        if (frameAt === null) await page.waitForTimeout(100);
      }
      entry.lightsAfter = lightsAfter;
      if (streamAt !== null && frameAt !== null) {
        entry.commandToStreamMs = Math.round(streamAt - submitted.t0);
        entry.streamToFrameMs = Math.round(frameAt - streamAt);
        entry.commandToFrameMs = Math.round(frameAt - submitted.t0);
      } else {
        out.blocked.push({ cycle: cycle + 1, reason: "stream message or completed frame not observed within 90 s", streamObserved: streamAt !== null, frameObserved: frameAt !== null });
      }
      entry.backendConfirmed = (await readOn()) === target;
    } catch (error) {
      out.blocked.push({ cycle: cycle + 1, reason: String(error.message).slice(0, 300) });
      await writeFailureDiagnostics(page, OUT, `${PREFIX}-cycle${cycle + 1}`).catch(() => {});
    }
    out.cycles.push(entry);
    save();
  }
} finally {
  out.pageErrors = pageErrors;
  out.finishedAt = new Date().toISOString();
  save();
  await context.close();
  await browser.close();
}
const done = out.cycles.filter((c) => c.commandToFrameMs !== undefined);
const median = (xs) => (xs.length === 0 ? null : [...xs].sort((a, b) => a - b)[Math.floor(xs.length / 2)]);
console.log(JSON.stringify({ cycles: out.cycles.length, observed: done.length, medianCommandToStreamMs: median(done.map((c) => c.commandToStreamMs)), medianStreamToFrameMs: median(done.map((c) => c.streamToFrameMs)), medianCommandToFrameMs: median(done.map((c) => c.commandToFrameMs)), blocked: out.blocked.length, pageErrors: out.pageErrors.length }));
