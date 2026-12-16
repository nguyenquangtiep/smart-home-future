// N-05 check: the assistant's "Chi tiết hạn mức" is a popover anchored to its button. It must not
// move the thread or the composer, must stay inside the viewport on a narrow screen, must not
// overflow sideways, must keep keyboard focus, and must close on Escape, Tab, or a press outside.
// Needs a local API (SMARTHOME_DEV_IDENTITY_ENABLED=true) and the Vite dev server. Only the
// allowance answer is replaced in the browser (route.fulfill); no live AI is called.
// Example: BASE_URL=http://localhost:5187/ OUT=./n05-out node n05-quota-popover-geometry.mjs
import { mkdirSync } from "node:fs";
import { BASE, launch, openSession } from "./lib.mjs";

const OUT = process.env.OUT ?? "n05-out";
mkdirSync(OUT, { recursive: true });

const ALLOWANCE = {
  enabled: true,
  pool: "demo",
  day: "2026-12-09",
  resets_at: "2026-12-10T08:00:00Z",
  timezone: "America/Los_Angeles",
  in_flight: false,
  today: { limit: 10, used: 4, remaining: 6 },
  minute: { limit: 3, used: 0, remaining: 3 },
};

const VIEWPORTS = [
  { label: "desktop", width: 1440, height: 900, mobile: false },
  { label: "narrow", width: 360, height: 740, mobile: true },
];

const results = [];
function expect(label, name, ok, detail = "") {
  results.push({ viewport: label, name, ok: Boolean(ok), detail });
}

async function snapshot(page) {
  return page.evaluate(() => {
    const box = (selector) => {
      const el = document.querySelector(selector);
      if (el === null) return null;
      const b = el.getBoundingClientRect();
      return { x: b.x, y: b.y, w: b.width, h: b.height, top: b.top, bottom: b.bottom, right: b.right };
    };
    return {
      composer: box(".assistant__composer"),
      thread: box(".assistant__thread"),
      toggle: box(".quota-detail__toggle"),
      panel: box(".quota-detail__panel"),
      panelCount: document.querySelectorAll(".quota-detail__panel").length,
      toggleExpanded: document.querySelector(".quota-detail__toggle")?.getAttribute("aria-expanded") ?? null,
      docScrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
      innerHeight: window.innerHeight,
      activeClass: document.activeElement?.className ?? "",
      activeIsToggle: document.activeElement?.classList.contains("quota-detail__toggle") ?? false,
    };
  });
}

const browser = await launch();
try {
  for (const vp of VIEWPORTS) {
    const { context, page } = await openSession(browser, "owner", { width: vp.width, height: vp.height }, { mobile: vp.mobile });
    await context.route("**/ai-quota", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(ALLOWANCE) }),
    );
    await page.goto(BASE);
    await page.getByRole("button", { name: "Trợ lý" }).first().click();
    const toggle = page.locator(".quota-detail__toggle");
    await toggle.waitFor();
    const closed = await snapshot(page);
    expect(vp.label, "closed: toggle reports collapsed and no panel is in the flow", closed.toggleExpanded === "false" && closed.panelCount === 0);
    expect(vp.label, "closed: no horizontal overflow", closed.docScrollWidth <= closed.innerWidth, `${closed.docScrollWidth} > ${closed.innerWidth}`);

    // Open with a click.
    await toggle.click();
    await page.locator(".quota-detail__panel").waitFor();
    const open = await snapshot(page);
    expect(vp.label, "open: toggle reports expanded", open.toggleExpanded === "true");
    expect(vp.label, "open: composer does not move", Math.abs(open.composer.y - closed.composer.y) < 0.5, `${closed.composer.y} -> ${open.composer.y}`);
    expect(vp.label, "open: thread height unchanged", Math.abs(open.thread.h - closed.thread.h) < 0.5, `${closed.thread.h} -> ${open.thread.h}`);
    expect(vp.label, "open: panel is inside the viewport", open.panel.x >= 0 && open.panel.right <= open.innerWidth && open.panel.top >= 0 && open.panel.bottom <= open.innerHeight, JSON.stringify(open.panel));
    expect(vp.label, "open: panel sits above its button", open.panel.bottom <= open.toggle.top + 1, `panel bottom ${open.panel.bottom} vs toggle top ${open.toggle.top}`);
    expect(vp.label, "open: no horizontal overflow", open.docScrollWidth <= open.innerWidth, `${open.docScrollWidth} > ${open.innerWidth}`);
    expect(vp.label, "open: focus moves to the close control", open.activeClass.includes("quota-detail__close"), open.activeClass);
    await page.screenshot({ path: `${OUT}/${vp.label}-open.png` });

    // Escape closes and returns focus to the button.
    await page.keyboard.press("Escape");
    const afterEscape = await snapshot(page);
    expect(vp.label, "Escape: panel closes and focus returns to the toggle", afterEscape.panelCount === 0 && afterEscape.activeIsToggle);

    // Keyboard only: Enter opens, Tab leaves the popover and closes it.
    await page.keyboard.press("Enter");
    await page.locator(".quota-detail__panel").waitFor();
    await page.keyboard.press("Tab");
    const afterTab = await snapshot(page);
    expect(vp.label, "Tab from the close control: panel closes", afterTab.panelCount === 0);

    // A press outside closes it.
    await toggle.click();
    await page.locator(".quota-detail__panel").waitFor();
    await page.locator(".assistant-page__title h1").click();
    const afterOutside = await snapshot(page);
    expect(vp.label, "press outside: panel closes", afterOutside.panelCount === 0);

    // The button toggles it both ways.
    await toggle.click();
    const reopened = await snapshot(page);
    await toggle.click();
    const reclosed = await snapshot(page);
    expect(vp.label, "toggle button opens then closes", reopened.panelCount === 1 && reclosed.panelCount === 0);

    await context.close();
  }
} finally {
  await browser.close();
}

const failed = results.filter((r) => !r.ok);
for (const r of results) {
  console.log(`${r.ok ? "PASS" : "FAIL"} [${r.viewport}] ${r.name}${r.detail ? ` (${r.detail})` : ""}`);
}
console.log(`${results.length - failed.length}/${results.length} checks passed`);
if (failed.length > 0) process.exitCode = 1;
