// Phase 5B checkpoint 4: kitchen and dining lighting, the living-room adjacency check, and the exterior-window
// ablation. Same method as phase5b-lighting-shots.mjs (confirmed state through the marker and drawer, identical camera,
// viewport, quality and simulated time for each pair). Every capture is a unique file named with RUN_ID.
//   RUN_ID=run18 node qa/phase5b-final-lighting-cp4.mjs     (from web/, with API and Vite running)
import { mkdirSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { BASE, launch, openLivingSession, waitForSceneReady, writeFailureDiagnostics } from "./lib.mjs";

const OUT = process.env.OUT_DIR ?? fileURLToPath(new URL("../../docs/04_ui_ux_and_frontend/assets/v6-1-living", import.meta.url));
const RUN_ID = process.env.RUN_ID ?? "run18";
const PREFIX = `phase5b-final-${RUN_ID}-cp4`;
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
  none: [],
  kitchen: [LIGHTS.kitchenCeiling],
  dining: [LIGHTS.diningPendant],
};
const ROOM = { living: "Phòng khách · ngang mắt", kitchen: "lh-kitchen", dining: "lh-dining" };

const log = { steps: [], errors: [] };
const browser = await launch();
const session = await openLivingSession(browser, "owner", { width: 1440, height: 900 }, {});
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
    log.steps.push({ sceneReady: await waitForSceneReady(page, { timeoutMs: 150000 }) });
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


const cp4 = async (fn) => {
  try {
    await fn();
  } catch (error) {
    log.errors.push(`step: ${String(error.message).slice(0, 300)}`);
    log.failure = await writeFailureDiagnostics(page, OUT, `${PREFIX}-blocked`).catch((e) => ({ diagnosticsError: e.message }));
  }
};

try {
  await page.goto(BASE, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await switchView("3d");

  // A. Kitchen: every light off, then the kitchen ceiling light on. Night, same camera.
  await setLights(ON.none);
  await cp4(async () => {
    await show3D({ room: ROOM.kitchen, time: "Đêm" });
    await capture("kitchen-night-lights-off");
  });
  await setLights(ON.kitchen);
  await cp4(async () => {
    await show3D({ room: ROOM.kitchen, time: "Đêm" });
    await capture("kitchen-night-kitchen-ceiling-on");
  });

  // B. Dining: the pendant light on, same camera as the lights-off capture.
  await setLights(ON.none);
  await cp4(async () => {
    await show3D({ room: ROOM.dining, time: "Đêm" });
    await capture("dining-night-lights-off");
  });
  await setLights(ON.dining);
  await cp4(async () => {
    await show3D({ room: ROOM.dining, time: "Đêm" });
    await capture("dining-night-pendant-on");
  });

  // C. Adjacent room: the living room with only the kitchen light on, and with only the dining pendant on.
  await setLights(ON.kitchen);
  await cp4(async () => {
    await show3D({ room: ROOM.living, time: "Đêm" });
    await capture("living-night-kitchen-only");
  });
  await setLights(ON.dining);
  await cp4(async () => {
    await show3D({ room: ROOM.living, time: "Đêm" });
    await capture("living-night-dining-only");
  });

  // D. Exterior-window ablation: living room, night, all lights off, with and without the exterior scene.
  //    If the exterior scene is the source of the change, the window region changes with the lights only when it is shown.
  await setLights(ON.none);
  await cp4(async () => {
    await show3D({ room: ROOM.living, time: "Đêm", exterior: false });
    await capture("living-night-lights-off-no-exterior");
  });
  await setLights(ON.none);
  await cp4(async () => {
    await show3D({ room: ROOM.living, time: "Đêm", exterior: true });
    await capture("living-night-lights-off-exterior");
  });
} catch (error) {
  log.errors.push(`scenario: ${String(error.message).slice(0, 300)}`);
  log.failure = await writeFailureDiagnostics(page, OUT, `${PREFIX}-scenario`).catch((e) => ({ diagnosticsError: e.message }));
  throw error;
} finally {
  writeFileSync(`${OUT}/${PREFIX}-run-log.json`, JSON.stringify(log, null, 2), "utf-8");
  await session.context.close();
  await browser.close();
}
console.log("steps:", log.steps.length, "errors:", log.errors.length, log.errors.slice(0, 3));
