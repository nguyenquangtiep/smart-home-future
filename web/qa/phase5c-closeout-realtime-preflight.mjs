// Phase 5C closeout: realtime preflight. Confirms the realtime stream is connected before any browser evidence is taken,
// and proves delivery of one confirmed curtain change over the WebSocket (not by REST polling).
//
// The script sends one REST command to the Master curtain and waits for a stream message that carries the new position.
// A message delivered over the stream is the only thing counted as realtime; a REST read is recorded separately.
//
// Run from web/ with the API (SMARTHOME_ALLOWED_ORIGINS=http://localhost:5173) and Vite running:
//   RUN_ID=pre1 node qa/phase5c-closeout-realtime-preflight.mjs
import { mkdirSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { BASE, launch, openLivingSession, writeFailureDiagnostics } from "./lib.mjs";

const OUT = process.env.OUT_DIR ?? fileURLToPath(new URL("../../docs/04_ui_ux_and_frontend/assets/v6-1-living", import.meta.url));
const RUN_ID = process.env.RUN_ID ?? "pre1";
const PREFIX = process.env.PREFIX ?? `phase5c-closeout-realtime-${RUN_ID}`;
const DEVICE = "lh-curtain-master";
const API = "http://127.0.0.1:8000";
mkdirSync(OUT, { recursive: true });
const log = { runId: RUN_ID, checks: {}, pageErrors: [] };
const save = () => writeFileSync(`${OUT}/${PREFIX}-preflight.json`, JSON.stringify(log, null, 2), "utf-8");

const health = async (url) => {
  try {
    return (await fetch(url)).status;
  } catch (error) {
    return String(error.message);
  }
};
log.checks.apiHealth = await health(`${API}/openapi.json`);
log.checks.frontendHealth = await health(`${BASE}/`);

const browser = await launch();
const session = await openLivingSession(browser, "owner", { width: 1440, height: 900 }, {});
const { context, page } = session;
page.on("pageerror", (e) => log.pageErrors.push(String(e.message).slice(0, 200)));
await context.addInitScript(() => {
  const Native = window.WebSocket;
  window.__wsMessages = [];
  window.WebSocket = class extends Native {
    constructor(...args) {
      super(...args);
      this.addEventListener("open", () => {
        window.__wsOpened = (window.__wsOpened ?? 0) + 1;
      });
      this.addEventListener("message", (event) => {
        window.__wsMessages.push({ t: performance.now(), data: typeof event.data === "string" ? event.data : null });
      });
    }
  };
});

const carriesPosition = (value, t0) =>
  page.evaluate(
    ({ id, value, t0 }) => {
      const carries = (node) => {
        if (node === null || typeof node !== "object") return false;
        if (node.id === id && Array.isArray(node.capabilities) && node.capabilities.some((c) => c.kind === "position" && c.value === value)) return true;
        return Object.values(node).some(carries);
      };
      return window.__wsMessages.some((m) => {
        if (m.t < t0 || m.data === null || !m.data.includes(id)) return false;
        try {
          return carries(JSON.parse(m.data));
        } catch {
          return false;
        }
      });
    },
    { id: DEVICE, value, t0 },
  );

try {
  await page.goto(BASE, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  // Bounded wait for the socket to open and deliver its first message.
  const deadline = Date.now() + 15000;
  let opened = 0;
  let messages = 0;
  while (Date.now() < deadline) {
    opened = (await page.evaluate(() => window.__wsOpened ?? 0)) ?? 0;
    messages = await page.evaluate(() => window.__wsMessages.length);
    if (opened > 0 && messages > 0) break;
    await page.waitForTimeout(300);
  }
  log.checks.websocketOpened = opened;
  log.checks.streamMessagesBeforeCommand = messages;
  log.checks.disconnectedBannerVisible = (await page.getByText("Mất kết nối trực tiếp").count()) > 0;

  // One confirmed change through the REST command path; the stream must carry it.
  const target = 50;
  const t0 = await page.evaluate(() => performance.now());
  const status = await page.evaluate(
    async ({ id, value }) => {
      const res = await fetch("/api/v1/homes/home-living/commands", {
        method: "POST",
        headers: { "content-type": "application/json", "x-csrf-token": "dev-csrf", "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({ device_id: id, capability: "position", value }),
      });
      return res.status;
    },
    { id: DEVICE, value: target },
  );
  log.checks.commandHttpStatus = status;
  const deliveredDeadline = Date.now() + 15000;
  let delivered = false;
  while (Date.now() < deliveredDeadline && !delivered) {
    delivered = await carriesPosition(target, t0);
    if (!delivered) await page.waitForTimeout(200);
  }
  log.checks.deliveredOverWebSocket = delivered;
  // Restore the Master curtain to open (100) so later scripts start from the approved state.
  await page.evaluate(
    async ({ id }) => {
      await fetch("/api/v1/homes/home-living/commands", {
        method: "POST",
        headers: { "content-type": "application/json", "x-csrf-token": "dev-csrf", "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({ device_id: id, capability: "position", value: 100 }),
      });
    },
    { id: DEVICE },
  );
  log.passed = opened > 0 && !log.checks.disconnectedBannerVisible && delivered && status === 202;
} catch (error) {
  log.blocker = String(error.message).slice(0, 300);
  await writeFailureDiagnostics(page, OUT, `${PREFIX}-blocked`).catch(() => {});
} finally {
  save();
  await context.close();
  await browser.close();
}
console.log(JSON.stringify({ passed: log.passed ?? false, checks: log.checks, blocker: log.blocker ?? null }));
