import { chromium } from "playwright-core";
import { CHROME, BASE, openSession } from "./lib.mjs";
const OUT = process.env.OUT_DIR;
const browser = await chromium.launch({ executablePath: CHROME, headless: true,
  args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
const errors = [];
const wait = (p, ms) => p.waitForTimeout(ms);

async function openModel(page) {
  await page.goto(BASE, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 20000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await wait(page, 4000);
}

// Desktop 1440x960 at 2x for close-up cropping
const d = await openSession(browser, "owner", { width: 1440, height: 960 }, { scale: 2 });
d.page.on("pageerror", (e) => errors.push("desktop " + e.message));
await openModel(d.page);
await d.page.getByRole("button", { name: /Ẩn điểm điều khiển/ }).click();
await wait(d.page, 1500);
await d.page.screenshot({ path: `${OUT}/desktop-3d-clean.png` });
await d.page.getByRole("button", { name: /Hiện điểm điều khiển/ }).click();
await wait(d.page, 1000);
await d.page.screenshot({ path: `${OUT}/desktop-3d-controls.png` });
const living = d.page.locator(".room-label", { hasText: "Phòng khách" }).first();
if (await living.count()) { await living.click(); await wait(d.page, 2000); }
await d.page.getByRole("button", { name: /Ẩn điểm điều khiển/ }).click();
await wait(d.page, 1200);
await d.page.screenshot({ path: `${OUT}/desktop-living-room-clean.png` });
await d.context.close();

// Mobile 390x844 (clean and interactive)
const m = await openSession(browser, "owner", { width: 390, height: 844 }, { mobile: true });
m.page.on("pageerror", (e) => errors.push("mobile " + e.message));
await openModel(m.page);
await m.page.screenshot({ path: `${OUT}/mobile-3d-controls.png` });
await m.page.getByRole("button", { name: /Ẩn điểm điều khiển/ }).click();
await wait(m.page, 1200);
await m.page.screenshot({ path: `${OUT}/mobile-3d-clean.png` });
await m.context.close();

await browser.close();
console.log("errors:", JSON.stringify(errors));
