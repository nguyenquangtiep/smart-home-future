// Legacy Home furniture GLB failure check. One MODE per execution (run sequentially, one browser at a time):
//   missing   – sofa_02.glb answers HTTP 404
//   invalid   – sofa_02.glb answers 200 with HTML instead of a glTF binary
//   normal    – no interception; the file loads
//   recovery  – first load fails (404), then the page is reloaded with the file available
// Output: docs/.../assets/v6-1-living/phase5b-final-<RUN_ID>-legacy-glb-<MODE>.json (+ screenshots). Never overwrites.
import { mkdirSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { BASE, launch, openSession, writeFailureDiagnostics } from "./lib.mjs";

const RUN_ID = process.env.RUN_ID ?? "run6";
const MODE = process.env.MODE ?? "missing";
const OUT_DIR = process.env.OUT_DIR ?? fileURLToPath(new URL("../../docs/04_ui_ux_and_frontend/assets/v6-1-living", import.meta.url));
const PREFIX = `phase5b-final-${RUN_ID}-legacy-glb-${MODE}`;
const VIEWPORT = { width: 1440, height: 900 };
const SOFA = /models\/apartment\/sofa_02\.glb/;
const NOTICE = /mô hình nội thất không tải được/;

mkdirSync(OUT_DIR, { recursive: true });
const out = { runId: RUN_ID, mode: MODE, measuredAt: new Date().toISOString(), checks: {}, blocked: [], pageErrors: [] };
const save = () => writeFileSync(`${OUT_DIR}/${PREFIX}.json`, JSON.stringify(out, null, 2), "utf-8");

const sofaRequests = [];
const sofaResponses = [];
/** Outcome of every model file request in the page, to explain the notice count. */
const modelOutcomes = [];
const viewToggle = (page) => page.locator(".stage button").filter({ hasText: /Sơ đồ 2D|Mô hình 3D/ }).first();

async function interceptSofa(context) {
  await context.route(SOFA, async (route) => {
    sofaRequests.push(route.request().url());
    if (MODE === "missing" || MODE === "recovery") return route.fulfill({ status: 404, contentType: "text/plain", body: "not found" });
    if (MODE === "invalid") {
      return route.fulfill({ status: 200, contentType: "text/html", body: "<!doctype html><html><body>not a model</body></html>" });
    }
    return route.continue();
  });
}

async function openLegacy3D(page) {
  await page.goto(`${BASE}?stats=1`, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 60000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await page.locator(".stage__canvas canvas:visible").first().waitFor({ timeout: 60000 });
  // Let the scene settle: the file request resolves (fail or load) and React re-renders the furniture.
  await page.waitForTimeout(4000);
}

async function check(page, name, fn) {
  try {
    out.checks[name] = await fn();
  } catch (error) {
    out.blocked.push({ name, error: String(error).slice(0, 300) });
    await writeFailureDiagnostics(page, OUT_DIR, `${PREFIX}-${name}`).catch(() => {});
  }
  save();
}

const browser = await launch();
const session = await openSession(browser, "owner", VIEWPORT);
const { context, page } = session;
page.on("pageerror", (e) => out.pageErrors.push(String(e).slice(0, 200)));
const assetWarnings = [];
page.on("console", (m) => {
  if (m.type() === "warning" && m.text().includes("living-assets")) assetWarnings.push(m.text().slice(0, 300));
});
await context.addInitScript(() => window.localStorage.setItem("smarthome.twin.house", "legacy"));
context.on("response", (r) => {
  if (SOFA.test(r.url())) sofaResponses.push(r.status());
  if (r.url().includes("/models/")) modelOutcomes.push({ file: r.url().split("/").pop(), status: r.status() });
});
page.on("requestfailed", (r) => {
  if (r.url().includes("/models/")) modelOutcomes.push({ file: r.url().split("/").pop(), failed: r.failure()?.errorText ?? "unknown" });
});
await interceptSofa(context);

try {
  await check(page, "legacy_3d_renders", async () => {
    await openLegacy3D(page);
    const canvas = await page.locator(".stage__canvas canvas:visible").first().boundingBox();
    await page.screenshot({ path: `${OUT_DIR}/${PREFIX}-3d.png` });
    return { canvasWidth: Math.round(canvas.width), canvasHeight: Math.round(canvas.height) };
  });

  await check(page, "notice", async () => {
    const shown = (await page.locator('[role="status"]').filter({ hasText: NOTICE }).count()) > 0;
    const text = shown ? (await page.locator('[role="status"]').filter({ hasText: NOTICE }).first().textContent())?.trim() : null;
    return { noticeShown: shown, noticeText: text, expectedShown: MODE === "missing" || MODE === "invalid", modelOutcomes: [...modelOutcomes], assetWarnings: [...assetWarnings] };
  });

  await check(page, "sofa_request_count", async () => ({ requests: sofaRequests.length, statuses: sofaResponses }));

  await check(page, "devices_and_navigation", async () => {
    // The device list is part of the 2D plan (buttons with class plan__list-item); the 3D view has markers only.
    await viewToggle(page).click();
    await page.waitForTimeout(1500);
    const items = page.locator(".plan__list-item");
    const count = await items.count();
    const light = items.filter({ hasText: "Đèn trần phòng khách" }).first();
    await light.click();
    await page.waitForTimeout(800);
    const pressed = await light.getAttribute("aria-pressed");
    const selectedClass = (await light.getAttribute("class")) ?? "";
    // The selected device's panel can cover the view toggle, so the check ends in 2D instead of toggling back.
    return { deviceItemsIn2D: count, lightAriaPressed: pressed, lightClass: selectedClass };
  });

  if (MODE === "recovery") {
    await check(page, "recovery_after_reload", async () => {
      await context.unroute(SOFA);
      const before = sofaResponses.length;
      await page.reload({ waitUntil: "networkidle" });
      await page.waitForSelector(".device-card", { timeout: 60000 });
      await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
      await page.locator(".stage__canvas canvas:visible").first().waitFor({ timeout: 60000 });
      await page.waitForTimeout(4000);
      const shown = (await page.locator('[role="status"]').filter({ hasText: NOTICE }).count()) > 0;
      await page.screenshot({ path: `${OUT_DIR}/${PREFIX}-after-reload.png` });
      return { noticeShownAfterReload: shown, requestsAfterReload: sofaResponses.length - before, statusesAfterReload: sofaResponses.slice(before), statusesBeforeReload: sofaResponses.slice(0, before) };
    });
  }
} finally {
  out.finishedAt = new Date().toISOString();
  save();
  await context.close();
  await browser.close();
}
console.log(JSON.stringify({ mode: MODE, checks: Object.keys(out.checks), blocked: out.blocked.length, pageErrors: out.pageErrors.length }));
