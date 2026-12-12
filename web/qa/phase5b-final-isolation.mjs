// Phase 5B final browser-level home-isolation checks (CP2). One scenario per execution (SCENARIO env); each
// execution opens one browser and closes it. Delayed or mis-routed responses are produced with Playwright routes.
// Backend data stays real: a held request is fetched from the real API and fulfilled later (route.fetch), so the
// only controlled difference is timing or the home named in the payload.
//   RUN_ID=run3 SCENARIO=history-delay node qa/phase5b-final-isolation.mjs
// Scenarios: history-delay | command-delay | wrong-home-payload | ws-wrong-home | authorization
import { fileURLToPath } from "node:url";
import { mkdirSync, writeFileSync } from "node:fs";
import { BASE, launch, openSession, writeFailureDiagnostics } from "./lib.mjs";

const RUN_ID = process.env.RUN_ID ?? "run3";
const SCENARIO = process.env.SCENARIO ?? "history-delay";
const OUT_DIR = process.env.OUT_DIR ?? fileURLToPath(new URL("../../docs/04_ui_ux_and_frontend/assets/v6-1-living", import.meta.url));
const PREFIX = `phase5b-iso-${RUN_ID}-${SCENARIO}`;
const API = "http://127.0.0.1:8000";
const VIEWPORT = { width: 1440, height: 900 };
const LIVING_ONLY_NAMES = ["Đèn cây phòng khách", "Đèn đầu giường phòng ngủ khách", "Đèn trần bếp"];
const LIGHT_NAME = "Đèn trần phòng khách";

mkdirSync(OUT_DIR, { recursive: true });
const out = { runId: RUN_ID, scenario: SCENARIO, measuredAt: new Date().toISOString(), checks: {}, blocked: [], pageErrors: [] };
const save = () => writeFileSync(`${OUT_DIR}/${PREFIX}.json`, JSON.stringify(out, null, 2), "utf-8");

async function openBothHomes(browser) {
  const session = await openSession(browser, "owner", VIEWPORT);
  await session.context.route("**/api/v1/auth/session", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        user: { id: "user-owner", email: "user-owner@dev.invalid", display_name: "owner" },
        homes: [
          { id: "home-living", name: "Nhà Living (giả lập)", role: "owner" },
          { id: "home-demo", name: "Nhà mẫu (giả lập)", role: "owner" },
        ],
        csrf_token: "dev-csrf",
      }),
    }),
  );
  session.page.on("pageerror", (e) => out.pageErrors.push(`pageerror: ${e.message.slice(0, 200)} | stack: ${(e.stack ?? "").slice(0, 900)}`));
  return session;
}

async function check(page, name, fn) {
  try {
    out.checks[name] = await fn();
  } catch (error) {
    out.blocked.push({ check: name, error: error.message.slice(0, 500) });
    await writeFailureDiagnostics(page, OUT_DIR, `${PREFIX}-${name}`).catch(() => {});
  }
  save();
}

const bodyText = (page) => page.evaluate(() => document.body.innerText);
const houseButton = (page, name) => page.getByRole("button", { name, exact: true });

/** Opens the Living model page (2D is quicker than 3D under SwiftShader and shows the markers). */
async function openLivingModel(page) {
  await page.goto(BASE, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await houseButton(page, "Nhà Living").waitFor({ timeout: 60000 });
  await houseButton(page, "Nhà Living").click();
  await page.getByRole("button", { name: "Sơ đồ 2D", exact: true }).first().waitFor({ timeout: 60000 });
  await page.getByRole("button", { name: "Sơ đồ 2D", exact: true }).first().click();
  await page.locator(`[aria-label^="${LIGHT_NAME}:"]`).first().waitFor({ timeout: 60000 });
}

const lightMarker = (page) => page.locator(`[aria-label^="${LIGHT_NAME}:"]`).first();

/** A held request: the real backend answer is fetched immediately, delivered only after release(). */
function hold(context, pattern, method = "GET") {
  let release;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  const seen = [];
  context.route(pattern, async (route) => {
    if (route.request().method() !== method) return route.continue();
    const fetched = await route.fetch();
    seen.push(route.request().url());
    await gate;
    return route.fulfill({ response: fetched });
  });
  return { release: () => release(), seen };
}

const browser = await launch();
try {
  if (SCENARIO === "history-delay") {
    // Living command history is held. The page switches to Legacy Home while it is in flight; the held answer
    // is released afterwards. Legacy must show only Legacy devices, and Living must not leak into Legacy.
    const session = await openBothHomes(browser);
    const held = hold(session.context, "**/api/v1/homes/home-living/commands?limit=50*");
    const page = session.page;
    await check(page, "living_loaded_with_history_held", async () => {
      await openLivingModel(page);
      return { heldRequests: held.seen.length };
    });
    await check(page, "switch_to_legacy_while_history_held", async () => {
      await houseButton(page, "Nhà mẫu hiện tại").click();
      await page.waitForTimeout(4000);
      const text = await bodyText(page);
      return { livingOnlyNamesVisible: LIVING_ONLY_NAMES.filter((n) => text.includes(n)), legacyPageShown: text.includes("Nhà mẫu") };
    });
    await check(page, "release_held_living_history", async () => {
      held.release();
      await page.waitForTimeout(3000);
      const text = await bodyText(page);
      return { livingOnlyNamesVisible: LIVING_ONLY_NAMES.filter((n) => text.includes(n)), alertShown: (await page.locator('[role="alert"]').count()) > 0 };
    });
    await check(page, "switch_back_to_living", async () => {
      await houseButton(page, "Nhà Living").click();
      await page.getByRole("button", { name: "Sơ đồ 2D", exact: true }).first().click();
      await page.locator(`[aria-label^="${LIGHT_NAME}:"]`).first().waitFor({ timeout: 60000 });
      const marker = await lightMarker(page).getAttribute("aria-label");
      return { livingMarker: marker, pageErrors: out.pageErrors.length };
    });
    await session.context.close();
  }

  if (SCENARIO === "command-delay") {
    // A Living command is held in flight. Switch to Legacy before the answer arrives, then release it.
    // The late answer must not reach Legacy, and the Living light must show the backend's confirmed value.
    const session = await openBothHomes(browser);
    const page = session.page;
    await openLivingModel(page);
    const before = await lightMarker(page).getAttribute("aria-label");
    const held = hold(session.context, "**/api/v1/homes/home-living/commands", "POST");
    await check(page, "send_command_and_switch_before_answer", async () => {
      await lightMarker(page).click();
      const want = before.endsWith("Bật") ? "Tắt" : "Bật";
      await page.locator(".drawer").getByRole("button", { name: want, exact: true }).click();
      await page.waitForTimeout(1000);
      await houseButton(page, "Nhà mẫu hiện tại").click();
      await page.waitForTimeout(3000);
      const text = await bodyText(page);
      return { commandHeldAt: held.seen.length, livingOnlyNamesVisible: LIVING_ONLY_NAMES.filter((n) => text.includes(n)) };
    });
    await check(page, "release_late_command_answer", async () => {
      held.release();
      await page.waitForTimeout(3000);
      const text = await bodyText(page);
      return { livingOnlyNamesVisible: LIVING_ONLY_NAMES.filter((n) => text.includes(n)), alertShown: (await page.locator('[role="alert"]').count()) > 0 };
    });
    await check(page, "living_confirmed_value_after_return", async () => {
      await houseButton(page, "Nhà Living").click();
      await page.getByRole("button", { name: "Sơ đồ 2D", exact: true }).first().click();
      await lightMarker(page).waitFor({ timeout: 60000 });
      const after = await lightMarker(page).getAttribute("aria-label");
      const api = await page.request.get(`${API}/api/v1/homes/home-living/devices/lh-light-living-ceiling`, { headers: { "X-Dev-User": "user-owner" } });
      const backendOn = (await api.json()).capabilities.find((c) => c.kind === "on_off").value;
      return { markerBefore: before, markerAfter: after, backendOnOff: backendOn, markerMatchesBackend: after.endsWith(backendOn ? "Bật" : "Tắt") };
    });
    await session.context.close();
  }

  if (SCENARIO === "wrong-home-payload") {
    // The Legacy home response is replaced by the Living home body (a mis-routed payload). The provider must refuse
    // it and show its error instead of rendering Living data under the Legacy home.
    const session = await openBothHomes(browser);
    const page = session.page;
    await openLivingModel(page);
    await session.context.route(/\/api\/v1\/homes\/home-demo$/, async (route) => {
      const living = await route.fetch({ url: `${API}/api/v1/homes/home-living`, headers: { "X-Dev-User": "user-owner", Origin: "http://localhost:5173" } });
      return route.fulfill({ response: living });
    });
    await check(page, "mis_routed_home_response_refused", async () => {
      await houseButton(page, "Nhà mẫu hiện tại").click();
      await page.locator('[role="alert"]').first().waitFor({ timeout: 30000 });
      const alert = (await page.locator('[role="alert"]').first().innerText()).trim();
      const text = await bodyText(page);
      return { alert, livingOnlyNamesVisible: LIVING_ONLY_NAMES.filter((n) => text.includes(n)), livingLightVisible: text.includes(LIGHT_NAME) && text.includes("Living") };
    });
    await session.context.close();
  }

  if (SCENARIO === "ws-wrong-home") {
    // A live Living socket receives an event that names another home. The stream must desynchronize and
    // reconnect from a fresh snapshot; the Living light must keep its backend value and no other home may appear.
    const session = await openBothHomes(browser);
    const page = session.page;
    let socket = null;
    let connections = 0;
    await session.context.routeWebSocket(/\/api\/v1\/homes\/home-living\/stream/, (ws) => {
      connections += 1;
      socket = ws;
      const server = ws.connectToServer();
      // The app closes this socket itself on a desync (the injected event below). Forwarding must stop then:
      // sending to a closed page socket raised "WebSocket is already in CLOSING or CLOSED state" in the harness.
      let pageClosed = false;
      ws.onClose(() => {
        pageClosed = true;
        server.close();
      });
      ws.onMessage((message) => server.send(message));
      server.onMessage((message) => {
        if (!pageClosed) ws.send(message);
      });
    });
    await check(page, "living_socket_connected", async () => {
      await openLivingModel(page);
      await page.waitForTimeout(2000);
      return { connections, markerBefore: await lightMarker(page).getAttribute("aria-label") };
    });
    await check(page, "inject_wrong_home_event", async () => {
      const before = await lightMarker(page).getAttribute("aria-label");
      const injected = JSON.stringify({ schema_version: 1, type: "device.view", home_id: "home-demo", stream_id: "injected", seq: 999999, data: { id: "lh-light-living-ceiling", capabilities: [] } });
      socket.send(injected);
      await page.waitForTimeout(6000);
      const text = await bodyText(page);
      return { markerBefore: before, markerAfter: await lightMarker(page).getAttribute("aria-label"), connectionsAfterInjection: connections, livingOnlyNamesVisible: LIVING_ONLY_NAMES.filter((n) => text.includes(n)) };
    });
    await session.context.close();
  }

  if (SCENARIO === "authorization") {
    // Backend authorization is independent of what the browser shows. Another user gets 404 on the Living home,
    // and a guest gets 403 on the household command history.
    const session = await openBothHomes(browser);
    const req = session.page.request;
    const get = async (path, user) => (await req.get(`${API}${path}`, { headers: { "X-Dev-User": user, Origin: "http://localhost:5173" } })).status();
    await check(session.page, "backend_authorization", async () => ({
      stranger_living_devices: await get("/api/v1/homes/home-living/devices", "user-stranger"),
      stranger_living_history: await get("/api/v1/homes/home-living/commands", "user-stranger"),
      guest_living_history: await get("/api/v1/homes/home-living/commands", "user-guest"),
      owner_living_devices: await get("/api/v1/homes/home-living/devices", "user-owner"),
    }));
    await session.context.close();
  }
} finally {
  await browser.close();
}
out.finishedAt = new Date().toISOString();
save();
console.log("DONE", SCENARIO, "blocked:", out.blocked.length, "page errors:", out.pageErrors.length);
