// Phase 5B closeout: read-only probe of the mobile house switch. It opens the model page at 390 px, selects Living Home,
// and reports after each step whether a 3D canvas, the 2D plan, or the scene-failure notice is shown. Changes no state.
import { BASE, launch, openSession } from "./lib.mjs";

const browser = await launch();
const { context, page } = await openSession(browser, "owner", { width: 390, height: 844 }, { mobile: true, scale: 2 });
await context.route("**/api/v1/auth/session", (route) =>
  route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({
      user: { id: "user-owner", email: "user-owner@dev.invalid", display_name: "owner" },
      homes: [
        { id: "home-living", name: "Nhà Living (giả lập)", role: "owner" },
        { id: "home-demo", name: "Nhà mẫu (giả lập)", role: "owner" },
      ],
      csrf_token: "dev-csrf",
    }),
  }),
);
const errors = [];
page.on("pageerror", (e) => errors.push(`pageerror: ${e.message.slice(0, 300)}`));
page.on("console", (m) => { if (m.type() === "error") errors.push(`console: ${m.text().slice(0, 300)}`); });
const snap = (label) =>
  page.evaluate((l) => ({
    label: l,
    canvas: document.querySelectorAll(".stage__canvas canvas").length,
    plan2d: document.querySelectorAll(".stage__plan").length,
    notice: (document.body.innerText.match(/Trình duyệt này không hiển thị[^\n]*|không tải được[^\n]*|không hiển thị được[^\n]*/g) ?? []).slice(0, 2),
    houseChosen: [...document.querySelectorAll('[role="group"][aria-label="Chọn nhà hiển thị"] button')].map((b) => `${(b.textContent ?? "").trim()}:${b.getAttribute("aria-pressed")}`),
    url: location.href,
    bodyStart: (document.body.innerText || "").slice(0, 160),
  }), label);
try {
  await page.goto(`${BASE}${BASE.includes("?") ? "&" : "?"}stats=1`, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click({ timeout: 30000 });
  await page.waitForTimeout(3000);
  console.log(JSON.stringify(await snap("after entering model page")));
  await page.getByRole("button", { name: "Nhà Living", exact: true }).click({ timeout: 30000 });
  for (const t of [3000, 8000, 15000]) {
    await page.waitForTimeout(t);
    console.log(JSON.stringify(await snap(`after Nhà Living +${t} ms`)));
  }
  console.log(JSON.stringify({ errors: errors.slice(0, 8) }, null, 2));
} finally {
  await context.close();
  await browser.close();
}
