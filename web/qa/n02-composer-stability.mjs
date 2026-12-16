// N-02 check: the assistant composer must not move when the safety banner above the page appears or goes away.
// The banner is a real element of the shell (SafetyBanner, rendered above the page). Here a banner-shaped element is
// inserted and removed in the browser to reproduce the layout change without any approval, device or provider call.
// Needs a local API (SMARTHOME_DEV_IDENTITY_ENABLED=true) and the Vite dev server. Shows the same composer position
// with and without the banner, on a desktop and a narrow viewport, and that no horizontal overflow appears.
// Example: BASE_URL=http://localhost:5187/ OUT=./n02-out node n02-composer-stability.mjs
import { mkdirSync } from "node:fs";
import { BASE, launch, openSession } from "./lib.mjs";

const OUT = process.env.OUT ?? "n02-out";
mkdirSync(OUT, { recursive: true });

const VIEWPORTS = [
  { label: "desktop", width: 1440, height: 900, mobile: false },
  { label: "narrow", width: 360, height: 740, mobile: true },
];

const results = [];
function expect(label, name, ok, detail = "") {
  results.push({ viewport: label, name, ok: Boolean(ok), detail });
}

function measure(page) {
  return page.evaluate(() => {
    const composer = document.querySelector(".assistant__composer");
    const b = composer?.getBoundingClientRect();
    return {
      composerBottom: b ? b.bottom : null,
      composerTop: b ? b.top : null,
      docScrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
      bannerPresent: document.querySelector("#qa-banner") !== null,
    };
  });
}

function insertBanner(page) {
  return page.evaluate(() => {
    const section = document.createElement("section");
    section.id = "qa-banner";
    section.className = "safety";
    section.setAttribute("aria-label", "qa banner");
    const item = document.createElement("p");
    item.className = "safety__item safety__item--warning";
    item.textContent = "Cảnh báo kiểm thử";
    section.appendChild(item);
    document.querySelector("main.content").prepend(section);
  });
}

function removeBanner(page) {
  return page.evaluate(() => document.querySelector("#qa-banner")?.remove());
}

const browser = await launch();
try {
  for (const vp of VIEWPORTS) {
    const { context, page } = await openSession(browser, "owner", { width: vp.width, height: vp.height }, { mobile: vp.mobile });
    await page.goto(BASE);
    await page.getByRole("button", { name: "Trợ lý" }).first().click();
    await page.locator(".assistant__composer").waitFor();
    await page.waitForTimeout(400);

    const before = await measure(page);
    await insertBanner(page);
    await page.waitForTimeout(100);
    const withBanner = await measure(page);
    await removeBanner(page);
    await page.waitForTimeout(100);
    const after = await measure(page);

    expect(vp.label, "banner inserted: composer does not move", Math.abs(withBanner.composerBottom - before.composerBottom) < 0.5, `${before.composerBottom} -> ${withBanner.composerBottom}`);
    expect(vp.label, "banner removed: composer returns to the same place", Math.abs(after.composerBottom - before.composerBottom) < 0.5, `${before.composerBottom} -> ${after.composerBottom}`);
    expect(vp.label, "no horizontal overflow with banner", withBanner.docScrollWidth <= withBanner.innerWidth, `${withBanner.docScrollWidth} > ${withBanner.innerWidth}`);
    await page.screenshot({ path: `${OUT}/${vp.label}-banner.png` });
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
