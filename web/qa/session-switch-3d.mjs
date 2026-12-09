// Regression check for the 3D "removeChild ... not a child of this node" error (V5.0.1).
// Signs in with a demo account, opens the 3D view, switches demo role and signs out, and fails on
// any uncaught page error. Needs a backend with SMARTHOME_DEMO_LOGIN_ENABLED and synthetic data.
// Example: BASE_URL=http://localhost:5179/ node session-switch-3d.mjs
import { BASE, launch } from "./lib.mjs";

const browser = await launch();
const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
const page = await context.newPage();
const errors = [];
page.on("pageerror", (error) => errors.push(`${error.name}: ${error.message}`));

async function openModel() {
  await page.getByRole("button", { name: "Mô hình 3D" }).first().click();
  await page.locator(".stage__labels .hotspot").first().waitFor({ timeout: 30_000 });
}

await page.goto(BASE);
await page.getByRole("button", { name: /Chủ nhà/ }).first().click();
await openModel();
await page.getByLabel("Vai trò demo").selectOption("member");
await page.getByLabel("Vai trò demo").waitFor();
await openModel();
await page.getByRole("button", { name: "Đăng xuất" }).click();
await page.getByText("Dùng thử nhanh").waitFor();
await browser.close();

if (errors.length > 0) {
  console.error(`FAIL: ${errors.length} page error(s)\n${errors.join("\n")}`);
  process.exit(1);
}
console.log("PASS: no page error across role switch and sign-out with the 3D view opened");
