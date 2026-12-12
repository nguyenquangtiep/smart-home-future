// Diagnostic: opens the realtime stream repeatedly, one socket at a time, from one browser page, and records
// each attempt's result. Used to test whether the server's per-IP handshake window (20 attempts per 60 s) or the
// per-session connection cap explains realtime deliveries that go missing during the assistant validation.
// Environment: RUN_ID (required), ATTEMPTS (default 30), OUT_DIR (default the v6-1-living asset folder).
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { BASE, launch, openLivingSession } from "./lib.mjs";

const RUN_ID = process.env.RUN_ID;
if (!RUN_ID) throw new Error("RUN_ID is required");
const ATTEMPTS = Number(process.env.ATTEMPTS ?? 30);
const OUT_DIR = process.env.OUT_DIR ?? join(import.meta.dirname, "../../docs/04_ui_ux_and_frontend/assets/v6-1-living");
mkdirSync(OUT_DIR, { recursive: true });

const browser = await launch();
const session = await openLivingSession(browser, "owner", { width: 1280, height: 800 }, {});
const { context, page } = session;
const attempts = [];
try {
  await page.goto(BASE, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  // Sequential probes: each socket is closed (or times out) before the next starts, so only the server's limits decide.
  for (let i = 0; i < ATTEMPTS; i += 1) {
    const result = await page.evaluate(async () => {
      const url = `${location.protocol === "https:" ? "wss:" : "ws:"}//${location.host}/api/v1/homes/home-living/stream`;
      const started = performance.now();
      return await new Promise((resolve) => {
        const socket = new WebSocket(url, ["smarthome.realtime.v1"]);
        let snapshot = false;
        const finish = (outcome, code) => {
          resolve({ outcome, code, ms: Math.round(performance.now() - started) });
          if (socket.readyState < 2) socket.close(1000, "probe");
        };
        socket.onmessage = (event) => {
          if (String(event.data).includes('"snapshot"')) { snapshot = true; finish("snapshot", null); }
        };
        socket.onclose = (event) => { if (!snapshot) finish("closed_before_snapshot", event.code); };
        setTimeout(() => finish("timeout", null), 5000);
      });
    });
    attempts.push({ index: i + 1, ...result });
    await page.waitForTimeout(400);
  }
} finally {
  const summary = {
    byOutcome: attempts.reduce((acc, a) => ({ ...acc, [a.outcome]: (acc[a.outcome] ?? 0) + 1 }), {}),
    firstRefusalIndex: attempts.find((a) => a.outcome !== "snapshot")?.index ?? null,
  };
  const out = { runId: RUN_ID, attempts: ATTEMPTS, summary, attemptsDetail: attempts, takenAt: new Date().toISOString() };
  writeFileSync(join(OUT_DIR, `phase5c-closeout-${RUN_ID}-ws-probe.json`), JSON.stringify(out, null, 2), { flag: "wx" });
  console.log(JSON.stringify(summary));
  await context.close();
  await browser.close();
}
