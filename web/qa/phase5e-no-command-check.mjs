// Phase 5E governance: camera, floor, simulated time, quality preset and marker display changes must send no device
// command. Every change below runs with the POST counter on; the expected count is zero.
//   RUN_ID=g1 node qa/phase5e-no-command-check.mjs
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { BASE, launch, openLivingSession, waitForSceneReady, writeFailureDiagnostics } from "./lib.mjs";

const RUN_ID = process.env.RUN_ID;
if (!RUN_ID) throw new Error("RUN_ID is required");
const OUT_DIR = process.env.OUT_DIR ?? join(import.meta.dirname, "../../docs/04_ui_ux_and_frontend/assets/v6-1-living");
mkdirSync(OUT_DIR, { recursive: true });
const PREFIX = `phase5e-${RUN_ID}-nocommand`;
const out = { runId: RUN_ID, measuredAt: new Date().toISOString(), changes: [], postsTotal: 0, postsDetail: [], pageErrors: [], blocked: null };
const save = () => writeFileSync(join(OUT_DIR, `${PREFIX}.json`), JSON.stringify(out, null, 2));
let counting = false;

const browser = await launch();
const session = await openLivingSession(browser, "owner", { width: 1440, height: 900 }, {});
const { context, page } = session;
page.on("pageerror", (e) => out.pageErrors.push(String(e.message).slice(0, 160)));
page.on("request", (req) => {
  if (counting && req.method() === "POST") { out.postsTotal += 1; out.postsDetail.push(req.url()); }
});
async function change(label, action) {
  const before = out.postsTotal;
  counting = true;
  await action();
  await page.waitForTimeout(2000);
  counting = false;
  out.changes.push({ change: label, posts: out.postsTotal - before });
  save();
}
const select = (label) => page.locator("label.inspect__room", { hasText: label }).locator("select").first();

try {
  await page.goto(`${BASE}?stats=1`, { waitUntil: "networkidle" });
  await page.waitForSelector(".device-card", { timeout: 30000 });
  await page.getByRole("button", { name: /Mô hình 3D/ }).first().click();
  await page.getByRole("button", { name: "Nhà Living", exact: true }).first().waitFor({ timeout: 60000 }).catch(() => {});
  await waitForSceneReady(page, { timeoutMs: 120000 });
  await page.locator("details.inspect > summary", { hasText: "Kiểm tra chi tiết" }).click({ timeout: 60000 });
  await change("floor ground to upper", () => page.getByRole("button", { name: "Tầng lầu", exact: true }).first().click());
  await change("floor upper to ground", () => page.getByRole("button", { name: "Tầng trệt", exact: true }).first().click());
  await change("simulated time: Đêm", () => page.getByRole("button", { name: "Đêm", exact: true }).click());
  await change("simulated time: Trưa", () => page.getByRole("button", { name: "Trưa", exact: true }).click());
  for (const level of ["low", "medium", "high", "auto"]) {
    await change(`quality ${level}`, () => select("Chất lượng").selectOption(level));
  }
  for (const mode of ["all", "hidden", "smart"]) {
    await change(`marker display ${mode}`, () => select("Điểm đánh dấu").selectOption(mode));
  }
  await change("room inspection: living room", () => select("Phòng").selectOption({ label: "Phòng khách" }));
  await change("device focus: master air conditioner", () => select("Thiết bị").selectOption("lh-ac-master"));
  await change("camera move: overview reset", () => page.getByRole("button", { name: "Toàn nhà", exact: true }).first().click().catch(() => {}));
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
