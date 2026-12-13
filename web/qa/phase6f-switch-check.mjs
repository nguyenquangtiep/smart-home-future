// Phase 6F scene-switch check. Switches between the legacy house and the Living house, and between 2D and 3D,
// in both directions, and records page errors, canvases and label counts after each step.
// Output goes to a new folder (OUT_DIR must not exist). Requires the API and a served build.
//   OUT_DIR=<new folder> BASE_URL=http://localhost:4173/ node qa/phase6f-switch-check.mjs
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { launch, openSession, BASE } from "./lib.mjs";

const outDir = process.env.OUT_DIR;
if (!outDir) throw new Error("OUT_DIR is required and must name a new folder");
mkdirSync(outDir);

const browser = await launch(["--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]);
const session = await openSession(browser, "owner", { width: 1440, height: 960 });
const page = session.page;
const errors = [];
page.on("pageerror", (error) => errors.push(`pageerror: ${error.message}`.slice(0, 240)));
page.on("console", (message) => {
  if (message.type() === "error") errors.push(`console: ${message.text()}`.slice(0, 240));
});

await page.goto(BASE, { waitUntil: "networkidle" });
await page.evaluate(() => {
  window.localStorage.setItem("smarthome.twin.house", "legacy");
  window.localStorage.setItem("smarthome.living.quality", "medium");
});
await page.reload({ waitUntil: "networkidle" });
await page.waitForSelector(".device-card", { timeout: 20000 });

let stepNumber = 0;
const state = async (step) => {
  stepNumber += 1;
  await page.screenshot({ path: join(outDir, `step-${stepNumber}.png`) });
  const snapshot = await page.evaluate(() => ({
    canvases: [...document.querySelectorAll("canvas")].filter((c) => c.getBoundingClientRect().width > 0).length,
    labels: document.querySelectorAll(".stage__labels *").length,
    activeHouse: document.querySelector('[role="group"][aria-label="Chọn nhà hiển thị"] [aria-pressed="true"]')?.textContent ?? null,
    stageRegions: [...document.querySelectorAll('.stage__canvas[role="region"]')].map((r) => r.getAttribute("aria-label")?.slice(0, 40)),
  }));
  return { step, ...snapshot, errorsSoFar: errors.length };
};

// The 2D/3D toggle is the only button with aria-pressed whose label names a mode. The top navigation tab also reads
// "Mô hình 3D", so a plain role locator clicks the wrong element.
const modeToggle = () => page.locator("button[aria-pressed]").filter({ hasText: /Sơ đồ 2D|Mô hình 3D/ });

const steps = [];
await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
await page.waitForTimeout(5000);
steps.push(await state("legacy, 3D"));

await page.getByRole("button", { name: "Nhà Living" }).click();
await page.waitForTimeout(6000);
steps.push(await state("switch to living, 3D"));

await modeToggle().click();
await page.waitForTimeout(1500);
steps.push(await state("living, 2D"));

await modeToggle().click();
await page.waitForTimeout(4000);
steps.push(await state("living, back to 3D"));

await page.getByRole("button", { name: "Nhà mẫu hiện tại" }).click();
await page.waitForTimeout(5000);
steps.push(await state("switch back to legacy, 3D"));

await modeToggle().click();
await page.waitForTimeout(1500);
steps.push(await state("legacy, 2D"));

await modeToggle().click();
await page.waitForTimeout(4000);
steps.push(await state("legacy, back to 3D"));

await page.getByRole("button", { name: "Nhà Living" }).click();
await page.waitForTimeout(6000);
steps.push(await state("second switch to living, 3D"));

const result = { steps, errors, pass: errors.length === 0 };
writeFileSync(join(outDir, "switch-check.json"), JSON.stringify(result, null, 2) + "\n", "utf8");
console.log(JSON.stringify({ pass: result.pass, errors: errors.length, steps: steps.map((s) => [s.step, s.activeHouse, s.canvases, s.labels]) }));
await browser.close();
