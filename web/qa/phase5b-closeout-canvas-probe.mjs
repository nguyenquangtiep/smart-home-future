// Phase 5B closeout: read-only probe that identifies every <canvas> on the Living model page (which element owns each one).
import { BASE, launch, openLivingSession, waitForResponsivePage } from "./lib.mjs";

const browser = await launch();
const { context, page } = await openLivingSession(browser, "owner", { width: 1440, height: 900 });
try {
  await page.goto(`${BASE}${BASE.includes("?") ? "&" : "?"}stats=1`, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click({ timeout: 30000 });
  await page.locator(".stage__canvas canvas").first().waitFor({ state: "attached", timeout: 60000 });
  await waitForResponsivePage(page);
  const canvases = await page.evaluate(() =>
    [...document.querySelectorAll("canvas")].map((c) => ({
      width: c.width,
      height: c.height,
      cssWidth: Math.round(c.getBoundingClientRect().width),
      ancestors: (() => { const out = []; let el = c.parentElement; for (let i = 0; i < 4 && el; i++) { out.push(`${el.tagName.toLowerCase()}.${String(el.className).slice(0, 50)}`); el = el.parentElement; } return out; })(),
      hidden: c.closest("[hidden]") !== null,
    })),
  );
  console.log(JSON.stringify(canvases, null, 2));
} finally {
  await context.close();
  await browser.close();
}
