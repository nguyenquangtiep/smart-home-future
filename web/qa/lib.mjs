import { chromium } from "playwright-core";

export const CHROME = process.env.CHROME_PATH ?? "C:/Program Files/Google/Chrome/Application/chrome.exe";
export const BASE = process.env.BASE_URL ?? "http://localhost:5173/";
export const ROLE_USER = { owner: "user-owner", member: "user-member", guest: "user-guest" };
export const ROLE_NAME = { owner: "owner", member: "member", guest: "guest" };

/** Browser-side stub for /api/v1/auth/session only (no DB credentials here). Data and commands go to the real API. */
export async function openSession(browser, role, viewport, { mobile = false, scale = 1 } = {}) {
  const context = await browser.newContext({
    viewport,
    isMobile: mobile,
    hasTouch: mobile,
    deviceScaleFactor: scale,
    extraHTTPHeaders: { "X-Dev-User": ROLE_USER[role] },
  });
  await context.route("**/api/v1/auth/session", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        user: { id: ROLE_USER[role], email: `${ROLE_USER[role]}@dev.invalid`, display_name: ROLE_NAME[role] },
        homes: [{ id: "home-demo", name: "Nhà mẫu (giả lập)", role: ROLE_NAME[role] }],
        csrf_token: "dev-csrf",
      }),
    }),
  );
  const page = await context.newPage();
  return { context, page };
}

export function launch(args = []) {
  return chromium.launch({
    executablePath: CHROME,
    headless: true,
    args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", ...args],
  });
}

/**
 * Session whose only home is the Living home (home-living). The backend data stays real; only the
 * /api/v1/auth/session stub is replaced, as in openSession.
 */
export async function openLivingSession(browser, role, viewport, options = {}) {
  const session = await openSession(browser, role, viewport, options);
  const userId = ROLE_USER[role];
  await session.context.route("**/api/v1/auth/session", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        user: { id: userId, email: `${userId}@dev.invalid`, display_name: ROLE_NAME[role] },
        homes: [{ id: "home-living", name: "Nhà Living (giả lập)", role: ROLE_NAME[role] }],
        csrf_token: "dev-csrf",
      }),
    }),
  );
  return session;
}

/** Animation frames delivered in one 500 ms window; a starved main thread delivers about 1. */
function framesInWindow(page, windowMs = 500) {
  return page.evaluate(
    (ms) =>
      new Promise((resolve) => {
        let frames = 0;
        const end = performance.now() + ms;
        const tick = () => {
          frames += 1;
          if (performance.now() < end) requestAnimationFrame(tick);
          else resolve(frames);
        };
        requestAnimationFrame(tick);
      }),
    windowMs,
  );
}

/**
 * Waits until the page can respond to input again after the 3D scene is built: three consecutive 500 ms windows
 * deliver at least `minFrames` animation frames, and, when the renderer counters exist (?stats=1), the draw calls
 * no longer change. Bounded by `timeoutMs`; on timeout it throws with the measured frame counts, so a stalled page
 * is reported rather than hidden behind a fixed delay.
 */
export async function waitForResponsivePage(page, { timeoutMs = 90000, minFrames = 20 } = {}) {
  const started = Date.now();
  let streak = 0;
  let lastDraws = null;
  const history = [];
  while (Date.now() - started < timeoutMs) {
    const frames = await framesInWindow(page);
    const draws = await page.evaluate(() => window.__livingStats?.drawCalls ?? null);
    const settled = draws === null || draws === lastDraws;
    history.push({ frames, draws });
    streak = frames >= minFrames && settled ? streak + 1 : 0;
    lastDraws = draws;
    if (streak >= 3) return { readyAfterMs: Date.now() - started, samples: history.length };
  }
  throw new Error(`page not responsive after ${timeoutMs} ms; recent samples ${JSON.stringify(history.slice(-6))}`);
}

/**
 * Writes a screenshot and a JSON report of the page at the moment of a failure: URL, frame rate, memory, scroll
 * position, and what element lies under the given point or selector. Used by every browser script before rethrowing.
 */
export async function writeFailureDiagnostics(page, dir, label, selector = null) {
  const { mkdirSync, writeFileSync } = await import("node:fs");
  mkdirSync(dir, { recursive: true });
  const report = { label, takenAt: new Date().toISOString(), url: page.url() };
  report.framesIn500ms = await framesInWindow(page).catch((e) => `unavailable: ${e.message.slice(0, 120)}`);
  report.memory = await page.evaluate(() => (performance.memory ? { usedMB: Math.round(performance.memory.usedJSHeapSize / 1048576), limitMB: Math.round(performance.memory.jsHeapSizeLimit / 1048576) } : null)).catch(() => null);
  report.scroll = await page.evaluate(() => ({ y: window.scrollY, height: document.documentElement.scrollHeight, viewport: innerHeight })).catch(() => null);
  report.renderer = await page.evaluate(() => (window.__livingStats ? { frames: window.__livingStats.frames, drawCalls: window.__livingStats.drawCalls, programs: window.__livingStats.programs } : null)).catch(() => null);
  if (selector !== null) {
    report.selector = selector;
    report.matches = await page.locator(selector).count().catch(() => -1);
    report.hitTest = await page
      .locator(selector)
      .first()
      .evaluate((el) => {
        const box = el.getBoundingClientRect();
        const top = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
        return { box: [Math.round(box.x), Math.round(box.y), Math.round(box.width), Math.round(box.height)], disabled: el.disabled ?? false, ariaPressed: el.getAttribute("aria-pressed"), topElement: top ? `${top.tagName}.${String(top.className).slice(0, 80)} "${(top.textContent ?? "").slice(0, 40)}"` : null, coveredByOther: top !== null && top !== el && !el.contains(top) && !top.contains(el) };
      })
      .catch((e) => ({ error: e.message.slice(0, 200) }));
  }
  writeFileSync(`${dir}/${label}-diagnostics.json`, JSON.stringify(report, null, 2), "utf-8");
  await page.screenshot({ path: `${dir}/${label}-failure.png` }).catch(() => {});
  return report;
}

/**
 * Bounded scene readiness for SwiftShader (Phase 5B final). It does not require an interactive frame rate.
 * Ready means: the canvas is visible; at least one relevant rendered frame has completed (counter `frames` >= 1
 * with draw calls > 0) when the renderer probe exists; the renderer counters are equal in two samples taken one
 * second apart; and the required UI selector, when given, matches at least once. Pages without the probe (the
 * Legacy scene) are ready when the canvas is visible and the UI selector matches, after one settle second.
 * Throws with the last sample on timeout, so the caller can record a blocked checkpoint and continue.
 */
export async function waitForSceneReady(page, { timeoutMs = 120000, requiredSelector = null } = {}) {
  const started = Date.now();
  let previous = null;
  let last = null;
  while (Date.now() - started < timeoutMs) {
    last = await page.evaluate((selector) => {
      const stats = window.__livingStats ?? null;
      return {
        canvasVisible: [...document.querySelectorAll(".stage__canvas canvas")].some((c) => c.getBoundingClientRect().width > 0),
        requiredPresent: selector === null || document.querySelector(selector) !== null,
        probe: stats === null ? null : { frames: stats.frames, drawCalls: stats.drawCalls, programs: stats.programs, geometries: stats.geometries, textures: stats.textures },
      };
    }, requiredSelector);
    const base = last.canvasVisible && last.requiredPresent;
    const completed = last.probe === null ? true : last.probe.frames >= 1 && last.probe.drawCalls > 0;
    const stable =
      previous !== null &&
      (last.probe === null ||
        (previous.probe !== null &&
          previous.probe.drawCalls === last.probe.drawCalls &&
          previous.probe.programs === last.probe.programs &&
          previous.probe.geometries === last.probe.geometries &&
          previous.probe.textures === last.probe.textures));
    if (base && completed && stable) return { readyAfterMs: Date.now() - started, final: last };
    previous = last;
    await page.waitForTimeout(1000);
  }
  throw new Error(`scene not ready within ${timeoutMs} ms; last sample ${JSON.stringify(last)}`);
}
