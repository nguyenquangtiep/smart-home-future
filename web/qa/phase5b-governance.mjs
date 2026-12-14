// Phase 5B governance checks on the lighting path: policy denial (S2), unauthorized and cross-home access (S7),
// confirmed-state preservation, pending operation, and no device-command side effects from simulation-time changes.
//
// Browser checks drive the real page and the real API (only the session stub is replaced, as in lib.mjs). API checks
// call the backend with the X-Dev-User identity the browser uses. Each check is recorded on its own: a failed check is
// written to the result and its diagnostics are captured, and the remaining checks still run.
// Failed execution and silent (lost confirmation) outcomes need a simulator fault, which the live stack does not offer
// without a debug endpoint; they are covered by backend tests and are reported as such, not as browser passes.
//
// Run from web/, with the API (127.0.0.1:8000) and Vite (BASE_URL) running:
//   PHASE_PREFIX=phase5b-03 node qa/phase5b-governance.mjs
import { mkdirSync, writeFileSync } from "node:fs";
import { BASE, launch, openLivingSession, waitForResponsivePage, writeFailureDiagnostics } from "./lib.mjs";

const API = process.env.API_URL ?? "http://127.0.0.1:8000";
const OUT_DIR = process.env.OUT_DIR ?? "../docs/04_ui_ux_and_frontend/assets/v6-1-living";
const PREFIX = process.env.PHASE_PREFIX ?? "phase5b-governance";
const DIAG_DIR = `${OUT_DIR}/${PREFIX}-diagnostics`;
const LIVING_CEILING = "Đèn trần phòng khách";
const LIVING_DEVICE = "lh-light-living-ceiling";
const LEGACY_DEVICE = "dev-bedroom-light";
const NON_MEMBER = "user-nobody";
// Opt-in subset for the M-2 browser evidence. Empty (default) runs every check exactly as before.
const SUBSET = process.env.GOVERNANCE_SUBSET ?? "";
if (SUBSET !== "" && SUBSET !== "m2") throw new Error(`GOVERNANCE_SUBSET must be empty or "m2", got "${SUBSET}"`);
const subsetChecks = SUBSET === "m2" ? new Set(["ownerTurnsLightOn", "guestDeniedLightCommand", "timeChangeSendsNoCommand"]) : null;
mkdirSync(OUT_DIR, { recursive: true });

const result = { measuredAt: new Date().toISOString(), environment: "Chromium with SwiftShader; API is the local dev backend", subset: SUBSET || "full", checks: {}, failures: [], notRunInBrowser: [] };
const browser = await launch();

async function step(name, fn) {
  if (subsetChecks && !subsetChecks.has(name)) {
    result.checks[name] = { notRunInSubset: SUBSET };
    return;
  }
  try {
    result.checks[name] = await fn();
  } catch (error) {
    result.failures.push({ check: name, error: String(error.message).slice(0, 400) });
    result.checks[name] = { failed: true };
    for (const [role, session] of Object.entries({ owner, guest, outsider })) {
      await writeFailureDiagnostics(session.page, DIAG_DIR, `${name}-${role}`).catch(() => {});
    }
  }
}

/** Backend call as one identity. Writes use the CSRF header and an idempotency key, as the browser does. */
function apiCall(session, user, method, path, body) {
  const headers = { "X-Dev-User": user };
  if (method !== "GET") {
    headers["x-csrf-token"] = "dev-csrf";
    headers["Idempotency-Key"] = `phase5b-gov-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
    headers["Content-Type"] = "application/json";
  }
  return session.context.request.fetch(`${API}${path}`, { method, headers, data: body });
}
const devicesOf = async (session, user, home) => (await (await apiCall(session, user, "GET", `/api/v1/homes/${home}/devices`)).json());
const deviceOn = (devices, id) => devices.find((d) => d.id === id)?.capabilities.find((c) => c.kind === "on_off");
const newestCommands = async (session, user, home) => (await (await apiCall(session, user, "GET", `/api/v1/homes/${home}/commands?limit=5`)).json());

const markerOf = (page, name) => page.locator(`[aria-label^="${name}:"]`).first();
const labelOf = async (page, name) => markerOf(page, name).getAttribute("aria-label");

async function openLivingPlan(page) {
  await page.goto(BASE, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await page.locator(".stage__canvas canvas").first().waitFor({ state: "attached", timeout: 30000 });
  await waitForResponsivePage(page);
  const toggle = page.locator("button.button:has-text('Sơ đồ 2D')");
  if ((await toggle.count()) > 0) {
    await toggle.first().click();
    await waitForResponsivePage(page);
    // Since Phase 5E the default marker mode is "smart": a confirmed light shows only when its room is selected.
    // Selecting the living room is the product path, so the check does not depend on a hidden mode switch.
    await page.getByRole("button", { name: "Phòng khách", exact: true }).first().click();
    await markerOf(page, LIVING_CEILING).waitFor({ timeout: 20000 });
  }
}

/** Clicks a light's marker, presses the drawer button, and returns the marker label the page then shows. */
async function commandLight(page, name, wantOn) {
  await markerOf(page, name).click();
  await page.waitForSelector(".drawer", { timeout: 10000 });
  await page.locator(".drawer").getByRole("button", { name: wantOn ? "Bật" : "Tắt", exact: true }).click();
  return page;
}

const owner = await openLivingSession(browser, "owner", { width: 1440, height: 900 });
const guest = await openLivingSession(browser, "guest", { width: 1440, height: 900 });
const outsider = await openLivingSession(browser, "guest", { width: 1440, height: 900 });
// The outsider's stub lists the Living home, but the backend has no membership for this identity: the dev identity
// header is replaced as well, so the request really comes from a non-member.
await outsider.context.setExtraHTTPHeaders({ "X-Dev-User": NON_MEMBER });
await outsider.context.route("**/api/v1/auth/session", (route) =>
  route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ user: { id: NON_MEMBER, email: `${NON_MEMBER}@dev.invalid`, display_name: "không thuộc nhà" }, homes: [{ id: "home-living", name: "Nhà Living (giả lập)", role: "guest" }], csrf_token: "dev-csrf" }) }),
);
for (const session of [owner, guest, outsider]) session.page.on("pageerror", (e) => result.failures.push({ check: "pageerror", error: e.message.slice(0, 300) }));

try {
  // 1. Baseline: the owner sets the living ceiling light on, through the marker and the drawer.
  await step("ownerTurnsLightOn", async () => {
    await openLivingPlan(owner.page);
    if (!((await labelOf(owner.page, LIVING_CEILING)) ?? "").endsWith("Bật")) {
      await commandLight(owner.page, LIVING_CEILING, true);
      await owner.page.waitForFunction((label) => document.querySelector(`[aria-label^="${label}:"]`)?.getAttribute("aria-label")?.endsWith("Bật"), LIVING_CEILING, { timeout: 30000 });
      await owner.page.locator(".drawer button[aria-label='Đóng chi tiết thiết bị']").click();
    }
    const on = deviceOn(await devicesOf(owner, "user-owner", "home-living"), LIVING_DEVICE);
    return { markerLabel: await labelOf(owner.page, LIVING_CEILING), apiOnOff: on?.value, apiStatus: on?.status };
  });

  // 2. S2 policy denial. The guest drawer offers no control (UI check). A guest command sent to the backend anyway
  //    must be rejected by policy (FORBIDDEN_ROLE) and must leave the confirmed state unchanged.
  await step("guestDeniedLightCommand", async () => {
    // Sessions open in parallel; a background tab can throttle rendering, so the guest page is brought forward first.
    await guest.page.bringToFront();
    await openLivingPlan(guest.page);
    await markerOf(guest.page, LIVING_CEILING).click();
    await guest.page.waitForSelector(".drawer", { timeout: 10000 });
    const drawerText = await guest.page.locator(".drawer").innerText();
    const controlsShown = await guest.page.locator(".drawer").getByRole("button", { name: /^(Bật|Tắt)$/ }).count();
    await guest.page.screenshot({ path: `${OUT_DIR}/${PREFIX}-S2-guest-drawer-no-control.png` });
    await guest.page.locator(".drawer button[aria-label='Đóng chi tiết thiết bị']").click().catch(() => {});
    const before = deviceOn(await devicesOf(guest, "user-guest", "home-living"), LIVING_DEVICE);
    const submitted = await apiCall(guest, "user-guest", "POST", "/api/v1/homes/home-living/commands", { device_id: LIVING_DEVICE, capability: "on_off", value: false });
    const record = await submitted.json();
    let final = record;
    for (let i = 0; i < 20 && !["rejected", "succeeded", "failed", "timed_out"].includes(final.status); i++) {
      await guest.page.waitForTimeout(250);
      final = await (await apiCall(guest, "user-guest", "GET", `/api/v1/homes/home-living/commands/${record.id}`)).json();
    }
    const after = deviceOn(await devicesOf(guest, "user-guest", "home-living"), LIVING_DEVICE);
    // Same supported path as the owner steps: openLivingPlan selects the living room, which shows the marker.
    // The marker wait stays inside openLivingPlan (20 s), so a missing marker still fails this step as a UI failure.
    await openLivingPlan(guest.page);
    const markerAfterReload = await labelOf(guest.page, LIVING_CEILING);
    await guest.page.screenshot({ path: `${OUT_DIR}/${PREFIX}-S2-guest-denied-label.png` });
    return {
      uiControlsShownToGuest: controlsShown,
      drawerExplainsGuestRole: drawerText.includes("Vai trò khách chỉ xem trạng thái thiết bị"),
      backendSubmitHttpStatus: submitted.status(),
      backendStatus: final.status,
      backendReasons: (final.reasons ?? []).map((r) => r.code),
      beforeOnOff: before?.value,
      afterOnOff: after?.value,
      markerAfterReload,
    };
  });

  // 3. Confirmed state is preserved: a reload shows the same confirmed value, not the denied one.
  await step("confirmedStatePreserved", async () => {
    await owner.page.reload({ waitUntil: "networkidle" });
    await owner.page.waitForSelector(".device-card", { timeout: 30000 });
    const onApi = deviceOn(await devicesOf(owner, "user-owner", "home-living"), LIVING_DEVICE);
    const onPage = await owner.page.locator(`[aria-label^="Đèn trần phòng khách"]`).first().getAttribute("aria-label").catch(() => null);
    return { apiOnOff: onApi?.value, apiStatus: onApi?.status, cardLabel: onPage };
  });

  // 4. Pending operation: the owner switches the light off and samples the marker label while it is in flight.
  await step("pendingOperationObserved", async () => {
    await openLivingPlan(owner.page);
    const seen = [];
    await markerOf(owner.page, LIVING_CEILING).click();
    await owner.page.locator(".drawer").getByRole("button", { name: "Tắt", exact: true }).click();
    const started = Date.now();
    while (Date.now() - started < 4000) {
      const label = await labelOf(owner.page, LIVING_CEILING);
      if (seen.at(-1) !== label) seen.push(label);
      if ((label ?? "").endsWith("Tắt")) break;
      await owner.page.waitForTimeout(50);
    }
    await owner.page.locator(".drawer button[aria-label='Đóng chi tiết thiết bị']").click().catch(() => {});
    return { observedLabels: seen, note: "The pending label shows only if the sample catches the in-flight window; the simulator answers in about 0.3 s." };
  });

  // 5. Simulation time changes send no device command. Compare the command history and device states around them.
  await step("timeChangeSendsNoCommand", async () => {
    await openLivingPlan(owner.page);
    await owner.page.locator("button.button:has-text('Mô hình 3D')").first().click().catch(() => {});
    await owner.page.locator(".stage__canvas canvas").first().waitFor({ state: "attached", timeout: 30000 });
    await waitForResponsivePage(owner.page);
    const detail = owner.page.locator("details.inspect");
    if ((await detail.getAttribute("open")) === null) await owner.page.locator("details.inspect > summary").click();
    const commandsBefore = await newestCommands(owner, "user-owner", "home-living");
    const statesBefore = JSON.stringify((await devicesOf(owner, "user-owner", "home-living")).map((d) => [d.id, d.capabilities.map((c) => [c.kind, c.value, c.status])]));
    for (const time of ["Sáng", "Trưa", "Hoàng hôn", "Đêm", "Sáng"]) {
      await owner.page.getByRole("group", { name: "Giờ mô phỏng ánh sáng" }).getByRole("button", { name: time, exact: true }).click();
      await owner.page.waitForTimeout(700);
    }
    await owner.page.waitForTimeout(1500);
    const commandsAfter = await newestCommands(owner, "user-owner", "home-living");
    const statesAfter = JSON.stringify((await devicesOf(owner, "user-owner", "home-living")).map((d) => [d.id, d.capabilities.map((c) => [c.kind, c.value, c.status])]));
    const idsBefore = commandsBefore.map((c) => c.id);
    const idsAfter = commandsAfter.map((c) => c.id);
    return {
      newestCommandBefore: commandsBefore[0]?.id ?? null,
      newestCommandAfter: commandsAfter[0]?.id ?? null,
      commandIdsBefore: idsBefore,
      commandIdsAfter: idsAfter,
      commandIdsUnchanged: JSON.stringify(idsBefore) === JSON.stringify(idsAfter),
      deviceStatesUnchanged: statesBefore === statesAfter,
    };
  });

  // 6. S7 unauthorized access: no identity, and a user with no membership in the Living home.
  await step("unauthorizedAccess", async () => {
    // A context with no identity header: the request carries no X-Dev-User at all.
    const bare = await browser.newContext();
    const anonymous = await bare.request.fetch(`${API}/api/v1/homes/home-living/devices`);
    await bare.close();
    const nonMember = await apiCall(owner, NON_MEMBER, "GET", "/api/v1/homes/home-living/devices");
    const nonMemberCommand = await apiCall(owner, NON_MEMBER, "POST", "/api/v1/homes/home-living/commands", { device_id: LIVING_DEVICE, capability: "on_off", value: true });
    return { anonymousDevices: anonymous.status(), nonMemberDevices: nonMember.status(), nonMemberCommand: nonMemberCommand.status() };
  });

  // 7. S7 browser isolation: the non-member sees the not-found state, not the Living devices.
  await step("nonMemberBrowserIsolation", async () => {
    await outsider.page.goto(BASE, { waitUntil: "networkidle" });
    await outsider.page.waitForTimeout(3000);
    const text = await outsider.page.evaluate(() => document.body.innerText);
    const leaked = [...text.matchAll(/Đèn trần phòng khách/g)].length;
    await outsider.page.screenshot({ path: `${OUT_DIR}/${PREFIX}-S7-non-member-isolation.png` });
    return { livingDeviceNamesVisible: leaked, notFoundMessageVisible: text.includes("Không tìm thấy nhà") };
  });

  // 8. Cross-home isolation at the API: a device of one home cannot be commanded through the other home.
  await step("crossHomeIsolation", async () => {
    const livingFromLegacy = await apiCall(owner, "user-owner", "POST", "/api/v1/homes/home-demo/commands", { device_id: LIVING_DEVICE, capability: "on_off", value: true });
    const legacyFromLiving = await apiCall(owner, "user-owner", "POST", "/api/v1/homes/home-living/commands", { device_id: LEGACY_DEVICE, capability: "on_off", value: true });
    const legacyDevices = await devicesOf(owner, "user-owner", "home-demo");
    const livingDevices = await devicesOf(owner, "user-owner", "home-living");
    return {
      livingDeviceThroughLegacyHome: livingFromLegacy.status(),
      legacyDeviceThroughLivingHome: legacyFromLiving.status(),
      legacyHomeContainsLivingIds: legacyDevices.some((d) => String(d.id).startsWith("lh-")),
      livingHomeContainsLegacyIds: livingDevices.some((d) => d.id === LEGACY_DEVICE),
    };
  });

  result.notRunInBrowser = [
    { check: "failedExecution", reason: "needs a simulator ERROR behaviour, which the live stack cannot set without a debug endpoint", coveredBy: "tests/unit/test_execution.py, tests/unit/test_reliability_simulator.py" },
    { check: "silentConfirmation", reason: "needs a simulator SILENT behaviour (lost confirmation), same limit", coveredBy: "tests/unit/test_reliability_simulator.py" },
  ];
} finally {
  for (const session of [owner, guest, outsider]) {
    await session.context.close().catch(() => {});
  }
  await browser.close();
  writeFileSync(`${OUT_DIR}/${PREFIX}-governance.json`, JSON.stringify(result, null, 2), "utf-8");
}
console.log(JSON.stringify(result, null, 1));
console.log("failures:", result.failures.length);
