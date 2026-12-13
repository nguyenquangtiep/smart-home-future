// Phase 6F performance measurement (P0). Runs one fixed scenario and writes JSON plus a screenshot to a new folder.
//
// What is measured, and what is not:
// - Draw calls and triangles are counted by wrapping WebGL draw functions. They describe the work submitted to the GPU.
// - A "rendered frame" is one animation frame in which at least one draw call happened. It is counted from inside
//   this script's own requestAnimationFrame loop, so it is an approximation of the scene render cadence.
// - CPU draw-submission time is the time spent inside the wrapped WebGL draw calls. It is not GPU execution time.
// - Under SwiftShader (software rendering) every number describes the CPU-emulated GPU. None of them is a physical GPU
//   measurement, and none of them confirms the 30 fps target.
//
// Usage (web/ folder, after `npm run build` and `npx vite preview --port 4173 --strictPort`):
//   OUT_DIR=<new folder, must not exist> HOUSE=living QUALITY=medium LABEL=before node qa/phase6f-measure.mjs
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { launch, openSession, BASE } from "./lib.mjs";

const outDir = process.env.OUT_DIR;
if (!outDir) throw new Error("OUT_DIR is required and must name a new folder");
mkdirSync(outDir); // Fails when the folder already exists, so earlier evidence is never overwritten.

const house = process.env.HOUSE ?? "living";
const quality = process.env.QUALITY ?? "medium";
const label = process.env.LABEL ?? "run";
const idleSeconds = Number(process.env.IDLE_SECONDS ?? 5);

// Injected before any page script runs. It only observes WebGL calls and does not change what is drawn.
const instrumentation = () => {
  const f6 = (window.__f6 = {
    contexts: [],
    draws: 0,
    triangles: 0,
    drawCpuMs: 0,
    programs: new Set(),
    drawsSinceTick: 0,
    renderedFrames: 0,
    firstRenderAt: null,
    clickAt: null,
  });
  const getContext = HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext = function (type, ...rest) {
    const context = getContext.call(this, type, ...rest);
    if (context && /webgl/.test(type) && !this.__f6seen) {
      this.__f6seen = true;
      f6.contexts.push({ canvas: this, gl: context });
    }
    return context;
  };
  const record = (mode, vertices, instances) => {
    f6.draws += 1;
    f6.drawsSinceTick += 1;
    const count = mode === 4 ? (vertices / 3) : (mode === 5 || mode === 6) ? Math.max(0, vertices - 2) : 0;
    f6.triangles += count * instances;
    if (f6.firstRenderAt === null && f6.clickAt !== null) f6.firstRenderAt = performance.now();
  };
  for (const proto of [WebGL2RenderingContext.prototype, WebGLRenderingContext.prototype]) {
    const drawArrays = proto.drawArrays;
    const drawElements = proto.drawElements;
    const useProgram = proto.useProgram;
    proto.drawArrays = function (mode, first, count) {
      const t = performance.now();
      drawArrays.call(this, mode, first, count);
      f6.drawCpuMs += performance.now() - t;
      record(mode, count, 1);
    };
    proto.drawElements = function (mode, count, type, offset) {
      const t = performance.now();
      drawElements.call(this, mode, count, type, offset);
      f6.drawCpuMs += performance.now() - t;
      record(mode, count, 1);
    };
    proto.useProgram = function (program) {
      if (program) f6.programs.add(program);
      return useProgram.call(this, program);
    };
  }
  const tick = () => {
    if (f6.drawsSinceTick > 0) f6.renderedFrames += 1;
    f6.drawsSinceTick = 0;
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
};

const browser = await launch(["--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]);
const session = await openSession(browser, "owner", { width: 1440, height: 960 });
const page = session.page;
const errors = [];
page.on("pageerror", (error) => errors.push(`pageerror: ${error.message}`.slice(0, 300)));
page.on("console", (message) => {
  if (message.type() === "error") errors.push(`console: ${message.text()}`.slice(0, 300));
});

await page.addInitScript(instrumentation);
await page.goto(BASE, { waitUntil: "networkidle" });
await page.evaluate(
  ([h, q]) => {
    window.localStorage.setItem("smarthome.twin.house", h);
    window.localStorage.setItem("smarthome.living.quality", q);
  },
  [house, quality],
);
await page.reload({ waitUntil: "networkidle" });
await page.waitForSelector(".device-card", { timeout: 20000 });

const transfers = new Map();
page.on("response", async (response) => {
  try {
    transfers.set(response.url(), (await response.body()).length);
  } catch {
    // Some responses have no body; they do not count toward the transfer total.
  }
});

await page.evaluate(() => {
  window.__f6.clickAt = performance.now();
});
await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
const firstFrameMs = await page.evaluate(
  () =>
    new Promise((resolve) => {
      const start = performance.now();
      const check = () => {
        if (window.__f6.firstRenderAt !== null) resolve(Math.round(window.__f6.firstRenderAt - window.__f6.clickAt));
        else if (performance.now() - start > 60000) resolve(null);
        else setTimeout(check, 50);
      };
      check();
    }),
);
await page.waitForTimeout(3000); // Let the page settle before the idle window begins.

const snapshot = () =>
  page.evaluate(() => ({
    draws: window.__f6.draws,
    triangles: window.__f6.triangles,
    drawCpuMs: window.__f6.drawCpuMs,
    renderedFrames: window.__f6.renderedFrames,
    programs: window.__f6.programs.size,
  }));
const measureWindow = async (action) => {
  const before = await snapshot();
  const started = Date.now();
  await action();
  const elapsed = (Date.now() - started) / 1000;
  const after = await snapshot();
  const rendered = after.renderedFrames - before.renderedFrames;
  const draws = after.draws - before.draws;
  const triangles = after.triangles - before.triangles;
  const cpuMs = after.drawCpuMs - before.drawCpuMs;
  return {
    seconds: Number(elapsed.toFixed(2)),
    draws,
    triangles,
    renderedFrames: rendered,
    renderedFramesPerSecond: Number((rendered / elapsed).toFixed(2)),
    trianglesPerRenderedFrame: rendered > 0 ? Math.round(triangles / rendered) : 0,
    drawCpuMsPerRenderedFrame: rendered > 0 ? Number((cpuMs / rendered).toFixed(2)) : 0,
    newProgramsSeen: after.programs - before.programs,
    programsInUse: after.programs,
  };
};

const idle = await measureWindow(() => page.waitForTimeout(idleSeconds * 1000));

// Fixed drag on the visible canvas: the same path in every run, so the interaction window is comparable.
const box = await page.locator(".stage__canvas:not([hidden]) canvas").first().boundingBox();
const cx = box.x + box.width / 2;
const cy = box.y + box.height / 2;
const drag = await measureWindow(async () => {
  await page.mouse.move(cx, cy);
  await page.mouse.down();
  for (let step = 1; step <= 40; step += 1) await page.mouse.move(cx + step * 6, cy + step * 2);
  await page.mouse.up();
  await page.waitForTimeout(1000);
});

const contexts = await page.evaluate(() => {
  const detail = window.__f6.contexts.map((c) => {
    const rect = c.canvas.getBoundingClientRect();
    return {
      width: c.canvas.width,
      height: c.canvas.height,
      attached: c.canvas.isConnected,
      visible: rect.width > 0 && rect.height > 0,
      lost: c.gl.isContextLost(),
    };
  });
  const live = detail.filter((c) => c.attached && !c.lost);
  return { created: detail.length, live: live.length, detail };
});
const canvases = await page.evaluate(() =>
  [...document.querySelectorAll("canvas")].map((c) => ({
    width: c.width,
    height: c.height,
    visible: c.getBoundingClientRect().width > 0,
  })),
);
const labelNodes = await page.evaluate(() => document.querySelectorAll(".stage__labels *").length);
const renderer = await page.evaluate(() => {
  const c = document.createElement("canvas");
  const g = c.getContext("webgl2");
  const ext = g?.getExtension("WEBGL_debug_renderer_info");
  return ext ? g.getParameter(ext.UNMASKED_RENDERER_WEBGL) : "unknown";
});
const screenshot = join(outDir, `${label}-${house}-${quality}.png`);
await page.screenshot({ path: screenshot, fullPage: false });

const bytes = [...transfers.values()].reduce((a, b) => a + b, 0);
const result = {
  label,
  house,
  quality,
  viewport: { width: 1440, height: 960 },
  rendererNote: "SwiftShader (CPU). Not a physical GPU.",
  transferKB: Math.round(bytes / 1024),
  transferFiles: [...transfers.keys()].map((url) => url.split("/").pop()),
  timeToFirstRenderedFrameMs: firstFrameMs,
  idle,
  drag,
  webglContexts: contexts,
  canvases,
  labelNodes,
  renderer,
  consoleErrors: errors,
  method:
    "Wrapped WebGL draw calls; rendered frame = animation frame containing a draw call; CPU time inside draw calls.",
};
writeFileSync(join(outDir, `${label}-${house}-${quality}.json`), JSON.stringify(result, null, 2) + "\n", "utf8");
console.log(JSON.stringify({ label, house, quality, idle: idle, drag, contexts, timeToFirstRenderedFrameMs: firstFrameMs, consoleErrors: errors.length, transferKB: result.transferKB }));
await browser.close();
