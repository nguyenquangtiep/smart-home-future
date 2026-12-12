// Phase 5A visual evidence: the same camera, room, viewport, quality preset and device states captured at the
// four simulated times, plus window-focused and whole-house shots. Output names carry a caller prefix so earlier
// evidence is never overwritten (for example PHASE_PREFIX=phase5a-00-before, then phase5a-01-after).
// Prerequisites: API on 127.0.0.1:8000 with SMARTHOME_DEV_IDENTITY_ENABLED=true, Vite on BASE_URL.
// Run from web/:
//   PHASE_PREFIX=phase5a-01-after node qa/phase5a-day-night-shots.mjs
import { mkdirSync } from "node:fs";
import { BASE, launch, openSession } from "./lib.mjs";

const OUT = process.env.OUT_DIR ?? "../docs/04_ui_ux_and_frontend/assets/v6-1-living";
const PREFIX = process.env.PHASE_PREFIX ?? "phase5a-capture";
const QUALITY_VALUE = process.env.QUALITY ?? "medium"; // option value: low | medium | high
mkdirSync(OUT, { recursive: true });

// Same settle time before every capture so frames are comparable.
const SETTLE_MS = 2500;
const TIMES = [
  { id: "morning", label: "Sáng" },
  { id: "noon", label: "Trưa" },
  { id: "sunset", label: "Hoàng hôn" },
  { id: "night", label: "Đêm" },
];

const browser = await launch();
const errors = [];
const log = [];
try {
  const session = await openSession(browser, "owner", { width: 1440, height: 900 });
  const page = session.page;
  // The browser-side session stub lists only the Living home, so the page opens it directly (data still comes from the API).
  await session.context.route("**/api/v1/auth/session", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        user: { id: "user-owner", email: "user-owner@dev.invalid", display_name: "owner" },
        homes: [
          { id: "home-living", name: "Nhà Living (giả lập)", role: "owner" },
        ],
        csrf_token: "dev-csrf",
      }),
    }),
  );
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (m.type() === "error") errors.push(`console: ${m.text()}`);
  });
  await page.goto(BASE, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await page.waitForTimeout(2000);
  await page.locator("summary", { hasText: "Kiểm tra chi tiết" }).click();
  await page.locator("label", { hasText: "Chất lượng" }).locator("select").selectOption(QUALITY_VALUE);
  await page.getByRole("button", { name: "Phòng khách · ngang mắt" }).click();
  await page.waitForTimeout(800);

  const canvas = page.locator(".stage__canvas canvas:visible").first();
  await canvas.waitFor({ timeout: 30000 });
  const timeButton = (label) => page.getByRole("group", { name: "Giờ mô phỏng ánh sáng" }).getByRole("button", { name: label, exact: true });
  const capture = async (name) => {
    await page.waitForTimeout(SETTLE_MS);
    const file = `${OUT}/${PREFIX}-${name}.png`;
    await canvas.screenshot({ path: file });
    log.push(file);
  };

  // 1. Equivalent-camera room view at all four times.
  for (const time of TIMES) {
    await timeButton(time.label).click();
    await capture(`room-${time.id}`);
  }

  // 2. Window-focused view (existing window-and-curtain preset) at noon and night.
  await page.getByRole("button", { name: "Cửa sổ và rèm", exact: true }).click();
  for (const time of [TIMES[1], TIMES[3]]) {
    await timeButton(time.label).click();
    await capture(`window-${time.id}`);
  }

  // 3. Whole-house overview (existing overview preset) at noon and night.
  await page.getByRole("button", { name: "Tổng quan rộng", exact: true }).click();
  for (const time of [TIMES[1], TIMES[3]]) {
    await timeButton(time.label).click();
    await capture(`overview-${time.id}`);
  }
  await session.context.close();
} finally {
  await browser.close();
}
console.log(log.join("\n"));
console.log("quality:", QUALITY_VALUE, "errors:", JSON.stringify(errors));
