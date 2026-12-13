// Phase 5E: AI assistant commands for the television, ceiling fan and both air conditioners, through the real assistant page.
//
// Each request is typed into the assistant. When the reply is a plan, it is run with the plan card's own "Thực hiện"
// control (the same approve-and-execute path a user takes). The script then reads the device's confirmed value over
// REST and checks whether the realtime stream carried it. Expected outcomes are written next to actual outcomes; a case
// passes only when the observed state matches the expectation.
//
// Deterministic router only: the planner is the local router, not an external LLM provider. Validation of an external
// model is a separate activity and is not claimed here.
//   RUN_ID=ap1 node qa/phase5e-assistant-appliances.mjs      (ONLY=key1,key2 runs a subset)
// Requires the API with SMARTHOME_ALLOWED_ORIGINS=http://localhost:5173 and Vite on 5173.
import { mkdirSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { BASE, launch, openLivingSession, writeFailureDiagnostics } from "./lib.mjs";

const OUT = process.env.OUT_DIR ?? fileURLToPath(new URL("../../docs/04_ui_ux_and_frontend/assets/v6-1-living", import.meta.url));
const RUN_ID = process.env.RUN_ID ?? "ap1";
const PREFIX = `phase5e-assistant-appliances-${RUN_ID}`;
mkdirSync(OUT, { recursive: true });
const log = { runId: RUN_ID, planner: "deterministic router (no external LLM provider)", cases: [], pageErrors: [] };
// Rewritten after each case so a crash keeps the finished cases. Each RUN_ID is new, so earlier runs are never replaced.
const save = () => writeFileSync(`${OUT}/${PREFIX}-run.json`, JSON.stringify(log, null, 2));

const TV = { id: "lh-tv-living", capability: "on_off" };
const FAN = { id: "lh-fan-study", capability: "on_off" };
const AC_LIVING = { id: "lh-ac-living", capability: "on_off" };
const AC_MASTER = { id: "lh-ac-master", capability: "on_off" };
const AC_MASTER_TEMP = { id: "lh-ac-master", capability: "target_temperature" };

// expect.outcome: "plan" (a plan card is offered and, when run, the value is confirmed), "clarify" (the router asks,
// no state change), "reject" (refused, no plan card, no state change).
const CASES = [
  { key: "tv-on", message: "Bật tivi phòng khách", target: TV, setup: false, expect: { outcome: "plan", value: true } },
  { key: "tv-off-paraphrase", message: "Làm ơn tắt cái tivi giúp mình", target: TV, setup: true, expect: { outcome: "plan", value: false } },
  { key: "tv-volume-unsupported", message: "Tăng âm lượng tivi lên 20", target: TV, setup: null, expect: { outcome: "reject" } },
  { key: "tv-channel-unsupported", message: "Chuyển tivi sang kênh VTV3", target: TV, setup: null, expect: { outcome: "reject" } },
  { key: "fan-on", message: "Bật quạt phòng làm việc", target: FAN, setup: false, expect: { outcome: "plan", value: true } },
  { key: "fan-off", message: "Tắt quạt phòng làm việc", target: FAN, setup: true, expect: { outcome: "plan", value: false } },
  { key: "fan-speed-unsupported", message: "Đặt quạt phòng làm việc mức 3", target: FAN, setup: null, expect: { outcome: "reject" } },
  { key: "ac-living-on", message: "Bật điều hòa phòng khách", target: AC_LIVING, setup: false, expect: { outcome: "plan", value: true } },
  { key: "ac-master-on", message: "Mở máy lạnh phòng ngủ chính", target: AC_MASTER, setup: false, expect: { outcome: "plan", value: true } },
  { key: "ac-master-off", message: "Tắt điều hòa phòng ngủ chính", target: AC_MASTER, setup: true, expect: { outcome: "plan", value: false } },
  { key: "ac-master-temp", message: "Đặt điều hòa phòng ngủ chính 24 độ", target: AC_MASTER_TEMP, setup: true, expect: { outcome: "plan", value: 24 } },
  { key: "ac-ambiguous-room", message: "Bật điều hòa", target: null, setup: null, expect: { outcome: "clarify" } },
  { key: "ac-heat-mode-unsupported", message: "Chuyển điều hòa phòng khách sang chế độ sưởi", target: AC_LIVING, setup: null, expect: { outcome: "reject" } },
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
    }
  };
});

const readCapability = (device, capability) =>
  page.evaluate(
    async ([path, id, kind]) => {
      const body = await (await fetch(`${path}/devices/${id}`)).json();
      const cap = body.capabilities.find((c) => c.kind === kind);
      return cap ? { value: cap.value, status: cap.status } : null;
    },
    ["/api/v1/homes/home-living", device.id, device.capability],
  );

const sendCommand = (deviceId, capability, value) =>
  page.evaluate(
    async ([path, id, cap, v]) =>
      (await fetch(`${path}/commands`, { method: "POST", headers: { "content-type": "application/json", "x-csrf-token": "dev-csrf", "Idempotency-Key": crypto.randomUUID() }, body: JSON.stringify({ device_id: id, capability: cap, value: v }) })).status,
    ["/api/v1/homes/home-living", deviceId, capability, value],
  );

const streamCarries = (id, capability, value, t0) =>
  page.evaluate(
    ({ id, capability, value, t0 }) => {
      const carries = (node) => {
        if (node === null || typeof node !== "object") return false;
        if (node.id === id && Array.isArray(node.capabilities) && node.capabilities.some((c) => c.kind === capability && c.value === value)) return true;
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
    { id, capability, value, t0 },
  );

const replyCount = () => page.locator("article").count();
const lastReplyText = async () => (await page.locator("article").last().innerText().catch(() => "")).slice(0, 500);

async function waitForNewReply(before) {
  const deadline = Date.now() + 30000;
  while (Date.now() < deadline) {
    if ((await replyCount()) > before) {
      await page.waitForTimeout(600);
      return true;
    }
    await page.waitForTimeout(250);
  }
  return false;
}

const openAssistant = async () => {
  await page.goto(BASE, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /^Trợ lý$/ }).first().click();
  await page.locator("#assistant-input").waitFor({ state: "visible", timeout: 20000 });
};

const only = process.env.ONLY ? process.env.ONLY.split(",") : null;
try {
  // The first page must be the app origin before any REST call from the page (a blank page has no crypto.randomUUID).
  await openAssistant();
  for (const c of CASES.filter((x) => !only || only.includes(x.key))) {
    const entry = { key: c.key, message: c.message, expected: c.expect, actual: {} };
    log.cases.push(entry);
    try {
      // Fixture setup (not an assistant action): put the target in the opposite state, so the request must change it.
      if (c.target !== null && c.setup !== null) {
        // Temperature: start one degree away from the requested value, so a second run of the same case still changes it.
        const start = c.target.capability === "on_off" ? !c.expect.value : c.target.capability === "target_temperature" ? c.expect.value - 2 : null;
        if (start !== null) {
          await sendCommand(c.target.id, c.target.capability, start);
          const deadline = Date.now() + 20000;
          while (Date.now() < deadline && (await readCapability(c.target))?.value !== start) await new Promise((r) => setTimeout(r, 300));
          entry.actual.setupValue = (await readCapability(c.target))?.value ?? null;
        }
      }
      await openAssistant();
      entry.actual.valueBefore = c.target ? (await readCapability(c.target))?.value ?? null : null;
      const beforeCount = await replyCount();
      const t0 = await page.evaluate(() => performance.now());
      await page.locator("#assistant-input").fill(c.message);
      await page.locator("#assistant-input").press("Enter");
      entry.actual.answered = await waitForNewReply(beforeCount);
      entry.actual.replyText = await lastReplyText();
      const newest = page.locator("article").last();
      const runButton = newest.getByRole("button", { name: "Thực hiện", exact: true });
      const hasPlan = (await runButton.count()) > 0;
      entry.actual.hasPlanCard = hasPlan;
      if (hasPlan && c.expect.outcome === "plan") {
        entry.actual.runnable = await runButton.isEnabled();
        if (entry.actual.runnable) {
          await runButton.click();
          const keepBoth = page.getByRole("group", { name: "Thay kế hoạch đang chờ?" }).getByRole("button", { name: "Giữ cả hai", exact: true });
          if ((await keepBoth.count()) > 0) {
            entry.actual.askedReplaceOrKeep = true;
            await keepBoth.click();
          }
          const deadline = Date.now() + 30000;
          while (Date.now() < deadline) {
            const now = await readCapability(c.target);
            if (now !== null && now.value === c.expect.value && now.status !== "pending") break;
            await new Promise((r) => setTimeout(r, 300));
          }
        }
      }
      entry.actual.valueAfter = c.target ? (await readCapability(c.target))?.value ?? null : null;
      entry.actual.statusAfter = c.target ? (await readCapability(c.target))?.status ?? null : null;
      if (c.target && entry.actual.valueAfter === c.expect.value && c.expect.outcome === "plan") {
        const streamDeadline = Date.now() + 5000;
        let delivered = false;
        while (Date.now() < streamDeadline && !delivered) {
          delivered = await streamCarries(c.target.id, c.target.capability, c.expect.value, t0);
          if (!delivered) await new Promise((r) => setTimeout(r, 250));
        }
        entry.actual.realtimeDelivered = delivered;
      }
      entry.actual.passed =
        c.expect.outcome === "plan"
          ? hasPlan && entry.actual.valueAfter === c.expect.value
          : !hasPlan && (c.target === null || entry.actual.valueAfter === entry.actual.valueBefore);
    } catch (error) {
      entry.actual.error = String(error.message).slice(0, 240);
      entry.actual.passed = false;
    }
    save();
  }
} finally {
  if (log.cases.some((item) => item.actual.error)) await writeFailureDiagnostics(page, OUT, PREFIX).catch(() => {});
  save();
  await context.close();
  await browser.close();
}
