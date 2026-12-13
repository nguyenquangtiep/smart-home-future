// Phase 5E integrated audit: every interior room of the Living house, by day (midday) and by night, from the eye-level
// room view. The two outdoor spaces (garden and balcony) have no eye-level view and are audited from the floor views.
// Screenshots are of the 3D canvas. Nothing here sends a device command; a POST counter checks that.
//   RUN_ID=r1 node qa/phase5e-room-audit.mjs
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { BASE, launch, openLivingSession, waitForSceneReady, writeFailureDiagnostics } from "./lib.mjs";

const RUN_ID = process.env.RUN_ID;
if (!RUN_ID) throw new Error("RUN_ID is required");
const OUT_DIR = process.env.OUT_DIR ?? join(import.meta.dirname, "../../docs/04_ui_ux_and_frontend/assets/v6-1-living");
const PREFIX = `phase5e-${RUN_ID}-audit`;
mkdirSync(OUT_DIR, { recursive: true });
const INTERIOR = ["Sảnh vào", "Phòng khách", "Bếp", "Phòng ăn", "Phòng ngủ khách", "WC tầng trệt", "Phòng ngủ chính", "Phòng ngủ thứ hai", "WC tầng lầu", "Hành lang", "Phòng làm việc"];
const out = { runId: RUN_ID, measuredAt: new Date().toISOString(), rooms: [], floors: [], postsDuringAudit: [], pageErrors: [], blocked: null };
const save = () => writeFileSync(join(OUT_DIR, `${PREFIX}.json`), JSON.stringify(out, null, 2));
let counting = true;

async function shot(page, name) {
  await page.locator("canvas:visible").first().scrollIntoViewIfNeeded({ timeout: 60000 });
  await page.locator("canvas:visible").first().screenshot({ path: join(OUT_DIR, `${PREFIX}-${name}.png`), timeout: 90000 });
  return `${PREFIX}-${name}.png`;
}
const slug = (s) => ({ "Sảnh vào": "foyer", "Phòng khách": "living", "Bếp": "kitchen", "Phòng ăn": "dining", "Phòng ngủ khách": "guest", "WC tầng trệt": "wc-ground", "Phòng ngủ chính": "master", "Phòng ngủ thứ hai": "bedroom2", "WC tầng lầu": "wc-upper", "Hành lang": "hall", "Phòng làm việc": "study" })[s];

const browser = await launch();
const session = await openLivingSession(browser, "owner", { width: 1440, height: 900 }, {});
const { context, page } = session;
page.on("pageerror", (e) => out.pageErrors.push(String(e.message).slice(0, 160)));
page.on("request", (req) => {
  if (counting && req.method() === "POST" && req.url().includes("/commands")) out.postsDuringAudit.push(req.url());
});

try {
  await page.goto(`${BASE}?stats=1`, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await page.getByRole("button", { name: "Nhà Living", exact: true }).first().waitFor({ timeout: 60000 }).catch(() => {});
  await waitForSceneReady(page, { timeoutMs: 120000 });
  await page.locator("details.inspect > summary", { hasText: "Kiểm tra chi tiết" }).click({ timeout: 60000 });
  const roomSelect = page.locator("label.inspect__room", { hasText: "Phòng" }).first().locator("select");
  for (const period of ["Trưa", "Đêm"]) {
    await page.getByRole("button", { name: period, exact: true }).click({ timeout: 60000 });
    await page.waitForTimeout(3000);
    for (const name of INTERIOR) {
      const labels = await roomSelect.locator("option").allTextContents();
      const index = labels.findIndex((label) => label.trim() === name);
      if (index < 0) throw new Error(`room option missing: ${name}`);
      await roomSelect.selectOption({ index });
      await page.waitForTimeout(2500);
      const key = `${slug(name)}-${period === "Đêm" ? "night" : "day"}`;
      out.rooms.push({ room: name, period, image: await shot(page, key) });
      save();
    }
  }
  // Outdoor spaces, from the floor views (no eye-level pose exists for them).
  counting = true;
  for (const [floor, file] of [["Tầng trệt", "ground-floor"], ["Tầng lầu", "upper-floor"]]) {
    await page.getByRole("button", { name: floor, exact: true }).first().click({ timeout: 60000 });
    await page.waitForTimeout(2500);
    out.floors.push({ floor, image: await shot(page, file) });
  }
  save();
} catch (error) {
  out.blocked = String(error.message).slice(0, 300);
  await writeFailureDiagnostics(page, OUT_DIR, PREFIX).catch(() => {});
  save();
  throw error;
} finally {
  counting = false;
  await context.close();
  await browser.close();
}
