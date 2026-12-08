import { launch, openSession, BASE } from "./lib.mjs";
import { readFileSync, statSync, readdirSync } from "node:fs";
const browser = await launch(["--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]);
const s = await openSession(browser, "owner", { width: 1440, height: 960 });
const seen = new Map();
s.page.on("response", async (r) => {
  try { const b = await r.body(); seen.set(r.url(), b.length); } catch {}
});
await s.page.goto(BASE, { waitUntil: "networkidle" });
await s.page.waitForSelector(".device-card", { timeout: 20000 });
const dashboardBytes = [...seen.values()].reduce((a, b) => a + b, 0);
seen.clear();
await s.page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
await s.page.waitForTimeout(6000);
const modelBytes = [...seen.values()].reduce((a, b) => a + b, 0);
const modelFiles = [...seen.keys()].map((u) => u.split("/").pop());
const fps = await s.page.evaluate(() => new Promise((resolve) => {
  let frames = 0; const t0 = performance.now();
  const tick = () => { frames++; if (performance.now() - t0 < 4000) requestAnimationFrame(tick); else resolve(frames / ((performance.now() - t0) / 1000)); };
  requestAnimationFrame(tick);
}));
const heap = await s.page.evaluate(() => performance.memory ? Math.round(performance.memory.usedJSHeapSize / 1048576) : null);
const gl = await s.page.evaluate(() => { const c = document.createElement("canvas"); const g = c.getContext("webgl2"); const ext = g?.getExtension("WEBGL_debug_renderer_info"); return ext ? g.getParameter(ext.UNMASKED_RENDERER_WEBGL) : "unknown"; });
console.log(JSON.stringify({ dashboardTransferKB: Math.round(dashboardBytes / 1024), modelTransferKB: Math.round(modelBytes / 1024), modelFiles, fps4s: Math.round(fps), jsHeapMB: heap, renderer: gl }));
await browser.close();
