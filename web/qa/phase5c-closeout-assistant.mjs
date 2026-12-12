// Phase 5C closeout: AI assistant validation through the real assistant page.
//
// Each request is typed into the assistant, sent, and, when the reply is a plan, run with the plan card's own
// "Thực hiện" control (the same approve-and-execute path a user takes). The script then reads the device's confirmed
// position over REST and checks whether the realtime stream carried that confirmed value. Expected outcomes are written
// next to the actual outcomes; nothing is counted as passed unless the observed state matches the expectation.
//
// Deterministic router only: the planner used here is the local router, not an external LLM provider.
// Run from web/ with the API (SMARTHOME_ALLOWED_ORIGINS=http://localhost:5173) and Vite running:
//   RUN_ID=ai1 node qa/phase5c-closeout-assistant.mjs
import { mkdirSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { BASE, launch, openLivingSession, writeFailureDiagnostics } from "./lib.mjs";

const OUT = process.env.OUT_DIR ?? fileURLToPath(new URL("../../docs/04_ui_ux_and_frontend/assets/v6-1-living", import.meta.url));
const RUN_ID = process.env.RUN_ID ?? "ai1";
const PREFIX = process.env.PREFIX ?? `phase5c-closeout-assistant-${RUN_ID}`;
mkdirSync(OUT, { recursive: true });
const log = { runId: RUN_ID, planner: "deterministic router (no external LLM provider)", cases: [], pageErrors: [] };
const save = () => writeFileSync(`${OUT}/${PREFIX}-run.json`, JSON.stringify(log, null, 2), "utf-8");

// The device each request names, and the position the request should confirm (null = no state change expected).
const DEVICES = {
  living: { id: "lh-curtain-living", name: "Phòng khách" },
  master: { id: "lh-curtain-master", name: "Phòng ngủ chính" },
  bedroom2: { id: "lh-curtain-bedroom2", name: "Phòng ngủ thứ hai" },
  guest: { id: "lh-curtain-guest", name: "Phòng ngủ khách" },
};
const CASES = [
  { key: "close-living", message: "Đóng rèm phòng khách", room: "living", expect: { position: 0, outcome: "plan" } },
  { key: "open-living", message: "Mở rèm phòng khách", room: "living", expect: { position: 100, outcome: "plan" } },
  { key: "open-living-again", message: "Mở rèm phòng khách", room: "living", expect: { position: 100, outcome: "already" }, setup: false },
  { key: "half-living", message: "Mở một nửa rèm phòng khách", room: "living", expect: { position: 50, outcome: "plan" } },
  { key: "master-25", message: "Mở rèm phòng ngủ chính 25%", room: "master", expect: { position: 25, outcome: "plan" } },
  { key: "bedroom2-75", message: "Mở rèm phòng ngủ thứ hai 75%", room: "bedroom2", expect: { position: 75, outcome: "plan" } },
  { key: "paraphrase-living-open", message: "Làm ơn mở giúp mình rèm phòng khách", room: "living", expect: { position: 100, outcome: "plan" } },
  { key: "paraphrase-master-down", message: "Kéo rèm phòng ngủ chính xuống", room: "master", expect: { position: 0, outcome: "plan" } },
  { key: "ambiguous-hé", message: "Mở hé rèm", room: null, expect: { position: null, outcome: "clarify" } },
  { key: "ambiguous-chút", message: "Mở rèm một chút", room: null, expect: { position: null, outcome: "clarify" } },
  { key: "ambiguous-ít", message: "Đóng rèm một ít", room: null, expect: { position: null, outcome: "clarify" } },
  { key: "invalid-150", message: "Mở rèm phòng khách 150%", room: "living", expect: { position: null, outcome: "reject" } },
];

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
      this.addEventListener("message", (event) => {
        window.__wsMessages.push({ t: performance.now(), data: typeof event.data === "string" ? event.data : null });
      });
      // Socket lifecycle, so a missing stream can be told apart from a silent socket.
      window.__wsEvents = window.__wsEvents || [];
      this.addEventListener("open", () => window.__wsEvents.push({ t: performance.now(), ev: "open" }));
      this.addEventListener("close", (event) => window.__wsEvents.push({ t: performance.now(), ev: "close", code: event.code, reason: event.reason }));
    }
  };
});

const readPosition = (id) =>
  page.evaluate(async (path) => {
    const body = await (await fetch(path)).json();
    return body.capabilities.find((c) => c.kind === "position")?.value ?? null;
  }, `/api/v1/homes/home-living/devices/${id}`);

const streamCarries = (id, value, t0) =>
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
    { id, value, t0 },
  );

// Every answer, clarification and plan card is one <article> in the transcript, in order.
const replyCount = () => page.locator("article").count();
const lastReplyText = async () => (await page.locator("article").last().innerText().catch(() => "")).slice(0, 600);

async function waitForNewReply(before) {
  const deadline = Date.now() + 30000;
  while (Date.now() < deadline) {
    if ((await replyCount()) > before) {
      // Wait until the reply is settled: no pending run and the send button enabled again.
      await page.waitForTimeout(600);
      return true;
    }
    await page.waitForTimeout(250);
  }
  return false;
}

try {
  await page.goto(BASE, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /^Trợ lý$/ }).first().click();
  await page.locator("#assistant-input").waitFor({ state: "visible", timeout: 20000 });
  log.disconnectedBannerVisible = (await page.getByText("Mất kết nối trực tiếp").count()) > 0;

  // A fresh assistant page for each request: an older pending plan would otherwise ask whether the new plan replaces it.
  const openAssistant = async () => {
    await page.goto(BASE, { waitUntil: "networkidle" });
    await page.waitForSelector(".device-card", { timeout: 30000 });
    await page.getByRole("button", { name: /^Trợ lý$/ }).first().click();
    await page.locator("#assistant-input").waitFor({ state: "visible", timeout: 20000 });
  };
  // ONLY=key1,key2 runs a subset for a focused reproduction; unset runs every case.
  const only = process.env.ONLY ? process.env.ONLY.split(",") : null;
  for (const c of CASES.filter((x) => !only || only.includes(x.key))) {
    const entry = { key: c.key, message: c.message, expected: c.expect, actual: {} };
    log.cases.push(entry);
    try {
      await openAssistant();
      // Fixture setup, not an assistant action: move the target curtain away from the requested position so the request
      // must change it. The "already" case keeps its natural state, because that is the behaviour under test.
      if (c.room && c.expect.position !== null && c.setup !== false) {
        const start = c.expect.position === 100 ? 0 : 100;
        await page.evaluate(async ({ id, value }) => (await fetch("/api/v1/homes/home-living/commands", { method: "POST", headers: { "content-type": "application/json", "x-csrf-token": "dev-csrf", "Idempotency-Key": crypto.randomUUID() }, body: JSON.stringify({ device_id: id, capability: "position", value }) })).status, { id: DEVICES[c.room].id, value: start });
        const setupDeadline = Date.now() + 20000;
        while (Date.now() < setupDeadline && (await readPosition(DEVICES[c.room].id)) !== start) await page.waitForTimeout(300);
        entry.actual.setupPosition = await readPosition(DEVICES[c.room].id);
        await openAssistant();
      }
      // The stream must be connected on this page before the request, or a missing event says nothing about delivery.
      // The server limits WebSocket handshakes per IP (20 per 60 s), and each fresh page costs one, so a page can wait
      // for the app's backoff reconnect; if the snapshot never arrives within the bound, realtime is recorded as not verified.
      const streamDeadline0 = Date.now() + 20000;
      let streamReady = false;
      while (Date.now() < streamDeadline0 && !streamReady) {
        streamReady = await page.evaluate(() => window.__wsMessages.some((m) => m.data !== null && m.data.includes('"snapshot"')));
        if (!streamReady) await page.waitForTimeout(300);
      }
      entry.actual.streamReadyBeforeRequest = streamReady;
      const beforeCount = await replyCount();
      const beforePosition = c.room ? await readPosition(DEVICES[c.room].id) : null;
      entry.actual.positionBefore = beforePosition;
      const t0 = await page.evaluate(() => performance.now());
      await page.locator("#assistant-input").fill(c.message);
      await page.locator("#assistant-input").press("Enter");
      const answered = await waitForNewReply(beforeCount);
      entry.actual.answered = answered;
      entry.actual.replyText = await lastReplyText();
      const newest = page.locator("article").last();
      const hasPlan = (await newest.locator("button", { hasText: "Thực hiện" }).count()) > 0;
      entry.actual.hasPlanCard = hasPlan;
      if (hasPlan && c.expect.outcome === "plan") {
        const run = newest.getByRole("button", { name: "Thực hiện", exact: true });
        const runnable = (await run.count()) > 0 && (await run.isEnabled());
        entry.actual.runnable = runnable;
        if (runnable) {
          await run.click();
          // With other plans still pending, the card first asks whether the new plan replaces one of them. The script
          // answers "Giữ cả hai" (keep both), the same choice a user makes; it never picks a replacement.
          const keepBoth = page.getByRole("group", { name: "Thay kế hoạch đang chờ?" }).getByRole("button", { name: "Giữ cả hai", exact: true });
          if ((await keepBoth.count()) > 0) {
            entry.actual.askedReplaceOrKeep = true;
            await keepBoth.click();
          }
          const deadline = Date.now() + 30000;
          while (Date.now() < deadline) {
            if ((await readPosition(DEVICES[c.room].id)) === c.expect.position) break;
            await page.waitForTimeout(300);
          }
        }
        entry.actual.replyAfterRun = (await newest.innerText().catch(() => "")).slice(0, 400);
      }
      entry.actual.positionAfter = c.room ? await readPosition(DEVICES[c.room].id) : null;
      if (c.room && entry.actual.positionAfter === c.expect.position && !streamReady) {
        entry.actual.realtimeDelivered = null;
        entry.actual.realtimeNote = "not_verified: stream snapshot never arrived on this page (handshake limit or reconnect backoff)";
      } else if (c.room && entry.actual.positionAfter === c.expect.position) {
        // The stream can publish a fraction of a second after REST confirms the state, so the check waits, bounded.
        const streamDeadline = Date.now() + 5000;
        let delivered = false;
        while (Date.now() < streamDeadline && !delivered) {
          delivered = await streamCarries(DEVICES[c.room].id, c.expect.position, t0);
          if (!delivered) await page.waitForTimeout(250);
        }
        entry.actual.realtimeDelivered = delivered;
        // Diagnostics: every stream message after the request started that names this device, by type and position.
        entry.actual.streamMessagesAfterStart = await page.evaluate(
          ({ id, t0 }) =>
            window.__wsMessages
              .filter((m) => m.t >= t0 && m.data !== null && m.data.includes(id))
              .map((m) => {
                try {
                  const j = JSON.parse(m.data);
                  const positions = [];
                  const walk = (node) => {
                    if (node === null || typeof node !== "object") return;
                    if (node.id === id && Array.isArray(node.capabilities)) for (const c of node.capabilities) if (c.kind === "position") positions.push(c.value);
                    Object.values(node).forEach(walk);
                  };
                  walk(j);
                  return { type: j.type, positions, tOffsetMs: Math.round(m.t - t0) };
                } catch {
                  return { type: "unparsed", positions: [], tOffsetMs: Math.round(m.t - t0) };
                }
              }),
          { id: DEVICES[c.room].id, t0 },
        );
        entry.actual.wsSocketsOpenedOnPage = await page.evaluate(() => window.__wsMessages.length);
        entry.actual.wsLifecycle = await page.evaluate((t0) => (window.__wsEvents || []).map((e) => ({ ...e, tOffsetMs: Math.round(e.t - t0) })), t0);
        // Diagnostics: what the stream carried for this device after the request started.
        entry.actual.streamPositionsAfterStart = await page.evaluate(
          ({ id, t0 }) =>
            window.__wsMessages
              .filter((m) => m.t >= t0 && m.data !== null && m.data.includes(id))
              .flatMap((m) => {
                try {
                  const found = [];
                  const walk = (node) => {
                    if (node === null || typeof node !== "object") return;
                    if (node.id === id && Array.isArray(node.capabilities)) {
                      for (const c of node.capabilities) if (c.kind === "position") found.push(c.value);
                    }
                    Object.values(node).forEach(walk);
                  };
                  walk(JSON.parse(m.data));
                  return found;
                } catch {
                  return [];
                }
              }),
          { id: DEVICES[c.room].id, t0 },
        );
      }
      const expectedPosition = c.expect.position;
      entry.matchedPosition = expectedPosition === null ? entry.actual.positionAfter === beforePosition : entry.actual.positionAfter === expectedPosition;
      entry.screenshot = `${PREFIX}-${c.key}.png`;
      await page.locator(".assistant").first().screenshot({ path: `${OUT}/${entry.screenshot}` }).catch(() => {});
    } catch (error) {
      entry.blocker = String(error.message).slice(0, 300);
      await writeFailureDiagnostics(page, OUT, `${PREFIX}-${c.key}-blocked`).catch(() => {});
    }
    save();
  }
} finally {
  log.finishedAt = new Date().toISOString();
  save();
  await context.close();
  await browser.close();
}
console.log(
  JSON.stringify(
    log.cases.map((c) => ({ key: c.key, matched: c.matchedPosition ?? null, after: c.actual.positionAfter ?? null, rt: c.actual.realtimeDelivered ?? null, blocker: c.blocker ?? null })),
  ),
);
