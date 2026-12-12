// Phase 5B visual evidence: spatial artificial lighting driven by confirmed device state.
//
// Every light is set to the wanted state through its marker on the 2D plan and the device drawer (the same command
// path as a user click). The state is read back from the marker label, which is the confirmed backend state, before
// each 3D capture. Captures use the same camera, viewport, quality and time for each comparison.
//
// Prerequisites: API on 127.0.0.1:8000 with SMARTHOME_LIVING_HOME_ENABLED=true and SMARTHOME_DEV_IDENTITY_ENABLED=true;
// Vite on BASE_URL. Run from web/:
//   PHASE_PREFIX=phase5b-02 node qa/phase5b-lighting-shots.mjs
// Output names carry PHASE_PREFIX, so an earlier run is never overwritten. Default output: docs/.../v6-1-living.
import { mkdirSync, writeFileSync } from "node:fs";
import { BASE, launch, openLivingSession, waitForResponsivePage, writeFailureDiagnostics } from "./lib.mjs";

const OUT = process.env.OUT_DIR ?? "../docs/04_ui_ux_and_frontend/assets/v6-1-living";
const PREFIX = process.env.PHASE_PREFIX ?? "phase5b-capture";
const SETTLE_MS = 3000;
mkdirSync(OUT, { recursive: true });

const LIGHTS = {
  livingCeiling: "Đèn trần phòng khách",
  livingFloor: "Đèn cây phòng khách",
  kitchenCeiling: "Đèn trần bếp",
  diningPendant: "Đèn thả phòng ăn",
  masterCeiling: "Đèn trần phòng ngủ chính",
  masterBedsideA: "Đèn đầu giường A phòng ngủ chính",
  masterBedsideB: "Đèn đầu giường B phòng ngủ chính",
  guestBedside: "Đèn đầu giường phòng ngủ khách",
  bedroom2Bedside: "Đèn đầu giường phòng ngủ thứ hai",
};
const ALL_OFF = Object.values(LIGHTS);
const ON = {
  livingCeiling: [LIGHTS.livingCeiling],
  multi: [LIGHTS.livingCeiling, LIGHTS.livingFloor, LIGHTS.kitchenCeiling, LIGHTS.diningPendant, LIGHTS.masterCeiling, LIGHTS.masterBedsideA, LIGHTS.masterBedsideB, LIGHTS.guestBedside, LIGHTS.bedroom2Bedside],
  guestOnly: [LIGHTS.guestBedside],
};

const ROOM = { living: "Phòng khách · ngang mắt", guest: "lh-guest", master: "lh-master", kitchen: "lh-kitchen" };

const log = { steps: [], errors: [] };
const browser = await launch();
const mobile = process.env.VIEWPORT === "mobile";
const session = await openLivingSession(browser, "owner", mobile ? { width: 390, height: 844 } : { width: 1440, height: 900 }, { mobile });
const page = session.page;
page.on("pageerror", (e) => log.errors.push(e.message));
page.on("console", (m) => {
  if (m.type() === "error") log.errors.push(`console: ${m.text()}`);
});

const markerOf = (name) => page.locator(`[aria-label^="${name}:"]`).first();
const confirmedOn = async (name) => ((await markerOf(name).getAttribute("aria-label")) ?? "").endsWith("Bật");

/** Brings one light to the wanted state through its marker and the device drawer. */
async function setLight(name, wantOn) {
  if ((await confirmedOn(name)) !== wantOn) {
    await markerOf(name).click();
    await page.waitForSelector(".drawer", { timeout: 10000 });
    await page.locator(".drawer").getByRole("button", { name: wantOn ? "Bật" : "Tắt", exact: true }).click();
    await page.waitForFunction(
      ({ label, wanted }) => {
        const marker = document.querySelector(`[aria-label^="${label}:"]`);
        return marker !== null && marker.getAttribute("aria-label").endsWith(wanted ? "Bật" : "Tắt");
      },
      { label: name, wanted: wantOn },
      { timeout: 30000 },
    );
    await page.locator(".drawer button[aria-label='Đóng chi tiết thiết bị']").click();
    await page.waitForTimeout(400);
  }
  log.steps.push({ light: name, wanted: wantOn ? "on" : "off", confirmed: await markerOf(name).getAttribute("aria-label") });
}

/** Sets exactly the lights in `onNames` to on and every other registered light to off. */
async function setLights(onNames) {
  // The 2D plan shows the floors selected in the 3D view, so the whole house is selected first and every marker exists.
  await switchView("3d");
  await page.getByRole("button", { name: "Toàn nhà", exact: true }).click();
  await switchView("2d");
  for (const name of ALL_OFF) await setLight(name, onNames.includes(name));
}

/** Switches between the 2D plan and 3D. The header toggle names the view it switches to. */
async function switchView(target) {
  const wanted = target === "2d" ? "Sơ đồ 2D" : "Mô hình 3D";
  const toggle = page.locator(`button.button:has-text('${wanted}')`).first();
  if (await toggle.count()) {
    await toggle.click();
    await page.waitForTimeout(1200);
  }
  if (target === "2d") await markerOf(LIGHTS.livingCeiling).waitFor({ timeout: 15000 });
  else {
    await page.locator(".stage__canvas canvas").first().waitFor({ state: "attached", timeout: 30000 });
    // The 3D scene takes seconds to build on software rendering; input waits until the page responds again.
    log.steps.push({ sceneReady: await waitForResponsivePage(page) });
  }
}

/** Opens the detail panel (quality, room choice). Its open state belongs to its <details> element. */
async function openDetails() {
  const details = page.locator("details", { has: page.locator("summary", { hasText: "Kiểm tra chi tiết" }) });
  const quality = page.locator("label", { hasText: "Chất lượng" }).locator("select");
  if (!(await quality.isVisible().catch(() => false))) {
    if ((await details.getAttribute("open")) === null) await page.locator("summary", { hasText: "Kiểm tra chi tiết" }).click();
  }
  try {
    await quality.waitFor({ state: "visible", timeout: 10000 });
  } catch (error) {
    const state = await page.evaluate(() => ({ detailsOpen: document.querySelector("details.inspect")?.open ?? null, advanced: document.querySelector(".stage__advanced")?.className ?? null, toggles: [...document.querySelectorAll("button.button")].map((b) => b.innerText.trim()).filter((t) => /Mô hình|Sơ đồ/.test(t)) }));
    log.errors.push(`openDetails: ${JSON.stringify(state)}`);
    throw error;
  }
}

/** `room` is a preset or a room id; `overview` resets the camera to the whole house and shows both floors. */
async function show3D({ room = ROOM.living, time = "Đêm", quality = "medium", overview = false, exterior = true }) {
  await switchView("3d");
  await openDetails();
  await page.locator("label", { hasText: "Chất lượng" }).locator("select").selectOption(quality);
  const exteriorBox = page.locator("label.inspect__check", { hasText: "Hiện cảnh ngoài cửa sổ" }).locator("input");
  if ((await exteriorBox.isChecked()) !== exterior) await exteriorBox.click();
  if (overview) {
    await page.getByRole("button", { name: "Đặt lại", exact: true }).click();
    await page.getByRole("button", { name: "Toàn nhà", exact: true }).click();
  } else if (room === ROOM.living) {
    await page.getByRole("button", { name: ROOM.living }).click();
  } else {
    await page.locator("label.inspect__room").first().locator("select").selectOption(room);
  }
  await page.getByRole("group", { name: "Giờ mô phỏng ánh sáng" }).getByRole("button", { name: time, exact: true }).click();
  await page.waitForTimeout(SETTLE_MS);
}

async function capture(name) {
  await page.locator(".stage__canvas canvas:visible").first().screenshot({ path: `${OUT}/${PREFIX}-${name}.png` });
  log.steps.push({ capture: name });
}

try {
  await page.goto(BASE, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await switchView("3d");

  // 1. Noon and night, lights off and one light on (the living-room ceiling light).
  await setLights([]);
  await show3D({ time: "Trưa" });
  await capture("living-noon-lights-off");
  await show3D({ time: "Đêm" });
  await capture("living-night-lights-off");
  await setLights(ON.livingCeiling);
  await show3D({ time: "Trưa" });
  await capture("living-noon-living-ceiling-on");
  await show3D({ time: "Đêm" });
  await capture("living-night-living-ceiling-on");

  // 2. Adjacent rooms. The guest bedside light alone must not light the living room, and the living light alone
  //    must not light the guest room.
  await setLights([]);
  await show3D({ room: ROOM.guest, time: "Đêm" });
  await capture("guest-night-lights-off");
  await setLights(ON.guestOnly);
  await show3D({ room: ROOM.living, time: "Đêm" });
  await capture("living-night-guest-bedside-only");
  await show3D({ room: ROOM.guest, time: "Đêm" });
  await capture("guest-night-guest-bedside-only");
  await setLights(ON.livingCeiling);
  await show3D({ room: ROOM.guest, time: "Đêm" });
  await capture("guest-night-living-ceiling-only");

  // 3. Several lights at once, in the living room and the master bedroom.
  await setLights(ON.multi);
  await show3D({ room: ROOM.living, time: "Đêm" });
  await capture("living-night-multi-on");
  await show3D({ room: ROOM.master, time: "Đêm" });
  await capture("master-night-multi-on");
  await show3D({ room: ROOM.master, time: "Trưa" });
  await capture("master-noon-multi-on");

  // 4. Quality comparison at night with every light on (same camera and state).
  for (const quality of ["low", "medium", "high"]) {
    await show3D({ room: ROOM.living, time: "Đêm", quality });
    await capture(`living-night-multi-on-quality-${quality}`);
  }

  // 5. Whole-house overview, night, with and without the procedural exterior.
  await show3D({ overview: true, time: "Đêm", exterior: true });
  await capture("overview-night-multi-on-exterior");
  await show3D({ overview: true, time: "Đêm", exterior: false });
  await capture("overview-night-multi-on-no-exterior");
} catch (error) {
  log.errors.push(`scenario: ${String(error.message).slice(0, 300)}`);
  log.failure = await writeFailureDiagnostics(page, OUT, `${PREFIX}-scenario`).catch((e) => ({ diagnosticsError: e.message }));
  throw error;
} finally {
  writeFileSync(`${OUT}/${PREFIX}-run-log.json`, JSON.stringify(log, null, 2), "utf-8");
  await browser.close();
}
console.log("steps:", log.steps.length, "errors:", log.errors.length, log.errors.slice(0, 3));
