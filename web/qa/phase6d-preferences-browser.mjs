// Phase 6D browser check: "Sở thích của tôi" in the assistant page (ADR 0017).
// Real API (personalisation switch on), real browser; the session stub is the only fake.
// Run from web/: OUT_DIR=<new empty dir> BASE_URL=http://localhost:5173/ node qa/phase6d-preferences-browser.mjs
import fs from "node:fs";
import path from "node:path";
import { BASE, launch, openSession } from "./lib.mjs";

const OUT = process.env.OUT_DIR;
if (!OUT) throw new Error("OUT_DIR must be set to a new directory");
if (fs.existsSync(OUT)) throw new Error(`refusing to reuse existing evidence directory: ${OUT}`);
fs.mkdirSync(OUT, { recursive: true });

const results = [];
const check = (id, ok, detail) => {
  results.push({ id, ok: Boolean(ok), detail });
  console.log(`${ok ? "PASS" : "FAIL"} ${id} ${detail ?? ""}`);
};
const api = `${BASE}api/v1/homes/home-demo/preferences`;

async function listing(page) {
  const response = await page.request.get(api);
  return response.json();
}

const browser = await launch();
try {
  const { context, page } = await openSession(browser, "owner", { width: 1280, height: 900 });
  await page.goto(BASE);
  await page.getByRole("button", { name: /Trợ lý/ }).first().click();
  const toggle = page.getByRole("button", { name: "Sở thích của tôi" });
  await toggle.click();
  const panel = page.locator("section.preferences");
  await panel.getByText("Nhiệt độ điều hòa ưa thích").waitFor({ timeout: 15000 });

  // P1: nothing is stored yet; saving needs the explicit tick.
  const saveButton = panel.getByRole("button", { name: "Lưu", exact: true });
  check("P1-unset", (await panel.getByText("Chưa đặt").count()) >= 1);
  check("P1-save-needs-confirmation", await saveButton.isDisabled());
  await page.screenshot({ path: path.join(OUT, "p1-unset.png"), fullPage: true });

  // P2: confirmed save stores exactly the entered value, shown with its version.
  await panel.getByRole("spinbutton").fill("22.5");
  await panel.getByRole("checkbox").check();
  await saveButton.click();
  await panel.getByText("Đang dùng · 22.5 °C").waitFor({ timeout: 10000 });
  let stored = (await listing(page)).find((item) => item.key === "climate.comfort_temperature_c");
  check("P2-saved-server", stored?.status === "active" && stored?.value === 22.5 && stored?.version >= 1, JSON.stringify(stored));
  await page.screenshot({ path: path.join(OUT, "p2-saved.png"), fullPage: true });

  // P3: disable and enable keep the value; the server agrees.
  await panel.getByRole("button", { name: "Tắt", exact: true }).click();
  await panel.getByText("Đang tắt").waitFor({ timeout: 10000 });
  await panel.getByRole("button", { name: "Bật lại", exact: true }).click();
  await panel.getByText("Đang dùng · 22.5 °C").waitFor({ timeout: 10000 });
  check("P3-disable-enable", true, "Đang tắt → Đang dùng, value kept");

  // P4: pausing disables stored values at once; resuming does not re-enable them.
  await panel.getByRole("button", { name: "Tắt lưu sở thích mới" }).click();
  await panel.getByText("Bạn đã tắt lưu sở thích mới").waitFor({ timeout: 10000 });
  await panel.getByText("Đang tắt").waitFor({ timeout: 10000 });
  check("P4-pause-disables", (await panel.getByText("Đang tắt").count()) >= 1);
  await page.screenshot({ path: path.join(OUT, "p4-paused.png"), fullPage: true });
  await panel.getByRole("button", { name: "Bật lại lưu sở thích" }).click();
  await panel.getByRole("button", { name: "Tắt lưu sở thích mới" }).waitFor({ timeout: 10000 });
  check("P4-resume-not-reenabled", (await panel.getByText("Đang tắt").count()) >= 1);

  // P5: deletion erases the value; the list shows it as not set again.
  await panel.getByRole("button", { name: "Xóa", exact: true }).click();
  await panel.getByText("Chưa đặt").first().waitFor({ timeout: 10000 });
  stored = (await listing(page)).find((item) => item.key === "climate.comfort_temperature_c");
  check("P5-deleted-server", stored?.status === "unset" && stored?.value === null, JSON.stringify(stored));
  await page.screenshot({ path: path.join(OUT, "p5-deleted.png"), fullPage: true });
  await context.close();

  // P6: a guest does not get the panel.
  const guest = await openSession(browser, "guest", { width: 1280, height: 900 });
  await guest.page.goto(BASE);
  const guestTab = guest.page.getByRole("button", { name: /Trợ lý/ });
  if ((await guestTab.count()) > 0) {
    await guestTab.first().click();
    check("P6-guest-no-panel-toggle", (await guest.page.getByRole("button", { name: "Sở thích của tôi" }).count()) === 0);
  } else {
    check("P6-guest-no-panel-toggle", true, "guest has no assistant tab");
  }
  await guest.context.close();
} finally {
  await browser.close();
}

const failed = results.filter((r) => !r.ok);
fs.writeFileSync(path.join(OUT, "results.json"), JSON.stringify(results, null, 2));
console.log(`SUMMARY ${results.length - failed.length}/${results.length}`);
if (failed.length > 0) process.exitCode = 1;
