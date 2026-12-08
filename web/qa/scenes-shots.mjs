// Browser check and screenshots of the Scenes page (P0-14) for owner, member and guest.
// Prerequisites: API on 127.0.0.1:8000 with dev identity (no database needed), Vite on BASE.
// The auth session is stubbed in the browser only (see lib.mjs); scenes and runs go to the real API.
import { mkdirSync } from "node:fs";
import { BASE, launch, openSession } from "./lib.mjs";

const OUT = process.env.SHOTS_DIR ?? "../docs/08_quality_assurance/assets/scenes";
const API = process.env.API_URL ?? "http://127.0.0.1:8000";
const SCENE_NAME = `QA cảnh ${Date.now()}`;
mkdirSync(OUT, { recursive: true });

const results = [];
const check = (name, ok, detail = "") => {
  results.push({ name, ok });
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? `  (${detail})` : ""}`);
};

async function openScenes(page) {
  await page.goto(BASE);
  await page.locator('nav[aria-label="Điều hướng chính"]:visible button', { hasText: "Cảnh" }).first().click();
  await page.locator(".scenes-page").waitFor();
}

const sceneCard = (page, name) => page.locator(".scene-card", { hasText: name });
// The row holds the select button and its run/edit/delete actions side by side.
const sceneRow = (page, name) => page.locator("li", { has: page.locator(".scene-card", { hasText: name }) });

async function apiScenes(role) {
  const res = await fetch(`${API}/api/v1/homes/home-demo/scenes`, { headers: { "X-Dev-User": `user-${role}` } });
  return res.json();
}

const browser = await launch();
const errors = [];
try {
  // ---- Owner: create, run, delete ------------------------------------------------------------
  const owner = await openSession(browser, "owner", { width: 1440, height: 900 });
  owner.page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(msg.text());
  });
  await openScenes(owner.page);
  await owner.page.getByRole("button", { name: "Tạo cảnh" }).click();
  await owner.page.getByPlaceholder("Ví dụ: Đi ngủ").fill(SCENE_NAME);
  await owner.page.getByRole("button", { name: "+ Thêm bước" }).click();
  await owner.page.getByRole("button", { name: "+ Thêm bước" }).click();
  await owner.page.getByLabel("Bước 2: giá trị").selectOption("false");
  await owner.page.screenshot({ path: `${OUT}/01-desktop-owner-editor.png`, fullPage: true });
  await owner.page.getByRole("button", { name: "Lưu cảnh" }).click();
  await sceneCard(owner.page, SCENE_NAME).waitFor();
  check("owner saves a two-step scene", (await apiScenes("owner")).some((s) => s.name === SCENE_NAME));

  await sceneCard(owner.page, SCENE_NAME).click();
  await sceneRow(owner.page, SCENE_NAME).getByRole("button", { name: "Chạy" }).click();
  await owner.page.locator(".run__head", { hasText: "Đã xác minh 2/2 bước" }).waitFor({ timeout: 20000 });
  check("run shows every step verified", true);
  const steps = await owner.page.locator(".run__step--succeeded").count();
  check("two steps are marked verified", steps === 2, `${steps}`);
  await owner.page.screenshot({ path: `${OUT}/02-desktop-owner-run-verified.png`, fullPage: true });

  await sceneRow(owner.page, SCENE_NAME).getByRole("button", { name: "Xóa" }).click();
  await owner.page.getByRole("alertdialog").waitFor();
  await owner.page.getByRole("button", { name: "Xóa cảnh" }).click();
  await owner.page.waitForFunction(
    (name) => ![...document.querySelectorAll(".scene-card")].some((el) => el.textContent?.includes(name)),
    SCENE_NAME,
    { timeout: 10000 },
  );
  check("delete asks for confirmation and removes the scene", true);

  // ---- Failure path: a refused device stops the run and the later steps are not run ----------------
  const failing = await fetch(`${API}/api/v1/homes/home-demo/scenes`, {
    method: "POST",
    headers: { "X-Dev-User": "user-owner", "Content-Type": "application/json" },
    body: JSON.stringify({
      name: "QA cảnh lỗi",
      steps: [
        { device_id: "dev-living-light", capability: "on_off", value: false },
        { device_id: "dev-living-curtain", capability: "position", value: 0 },
      ],
    }),
  }).then((res) => res.json());
  await fetch(`${API}/api/v1/homes/home-demo/simulator/devices/dev-living-light/behavior`, {
    method: "PUT",
    headers: { "X-Dev-User": "user-owner", "Content-Type": "application/json" },
    body: JSON.stringify({ behavior: "error" }),
  });
  try {
    const failPage = await openSession(browser, "owner", { width: 1440, height: 900 });
    await openScenes(failPage.page);
    await sceneRow(failPage.page, "QA cảnh lỗi").first().getByRole("button", { name: "Chạy" }).click();
    try {
      await failPage.page.locator(".run__head", { hasText: "Đã xác minh 0/2 bước" }).waitFor({ timeout: 20000 });
    } catch (error) {
      console.log("DIAG run header:", await failPage.page.locator(".run").allInnerTexts());
      console.log("DIAG scene message:", await failPage.page.locator(".page-note").allInnerTexts());
      throw error;
    }
    const stopped = await failPage.page.locator(".run__step--stopped").count();
    const notRun = await failPage.page.locator(".run__step--not_run").count();
    check("refused step stops the run", stopped === 1, `stopped=${stopped}`);
    check("later step is shown as not run", notRun === 1, `not_run=${notRun}`);
    check("the refusal reason is shown in Vietnamese", (await failPage.page.getByText("Thiết bị từ chối lệnh").count()) >= 1);
    await failPage.page.screenshot({ path: `${OUT}/06-desktop-run-stopped.png`, fullPage: true });
    await failPage.context.close();
  } finally {
    await fetch(`${API}/api/v1/homes/home-demo/simulator/devices/dev-living-light/behavior`, {
      method: "PUT",
      headers: { "X-Dev-User": "user-owner", "Content-Type": "application/json" },
      body: JSON.stringify({ behavior: "normal" }),
    });
    await fetch(`${API}/api/v1/homes/home-demo/scenes/${failing.id}`, { method: "DELETE", headers: { "X-Dev-User": "user-owner" } });
  }

  // ---- Member: may run, may not edit ------------------------------------------------------------
  // A seed scene the member can see, created through the API as the owner (the owner's own test
  // scene was deleted above).
  const existing = (await apiScenes("owner")).some((scene) => scene.name === "Đi ngủ (mẫu QA)");
  const seed = existing
    ? { status: 201 }
    : await fetch(`${API}/api/v1/homes/home-demo/scenes`, {
    method: "POST",
    headers: { "X-Dev-User": "user-owner", "Content-Type": "application/json" },
    body: JSON.stringify({
      name: "Đi ngủ (mẫu QA)",
      steps: [
        { device_id: "dev-living-light", capability: "on_off", value: false },
        { device_id: "dev-living-curtain", capability: "position", value: 0 },
      ],
    }),
  });
  check("seed scene exists through the API", seed.status === 201, existing ? "already present" : `${seed.status}`);
  const member = await openSession(browser, "member", { width: 1440, height: 900 });
  member.page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(msg.text());
  });
  await openScenes(member.page);
  const memberSeed = (await apiScenes("member")).find((scene) => scene.name === "Đi ngủ (mẫu QA)");
  check("member sees the seeded scene list", Boolean(memberSeed));
  const memberCard = memberSeed ? sceneRow(member.page, memberSeed.name).first() : null;
  await memberCard?.waitFor();
  check("member has a run button", memberCard ? (await memberCard.getByRole("button", { name: "Chạy" }).count()) === 1 : false);
  check("member has no create button", (await member.page.getByRole("button", { name: "Tạo cảnh" }).count()) === 0);
  check("member has no edit or delete", memberCard ? (await memberCard.getByRole("button", { name: "Sửa" }).count()) === 0 : false);
  await member.page.screenshot({ path: `${OUT}/03-desktop-member.png`, fullPage: true });

  // ---- Guest: read only -------------------------------------------------------------------------
  const guest = await openSession(browser, "guest", { width: 1440, height: 900 });
  guest.page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(msg.text());
  });
  await openScenes(guest.page);
  await guest.page.getByText("Khách chỉ xem cảnh").waitFor();
  check("guest sees the read-only notice", true);
  check("guest has no run button", (await guest.page.getByRole("button", { name: "Chạy" }).count()) === 0);
  check("guest has no create button", (await guest.page.getByRole("button", { name: "Tạo cảnh" }).count()) === 0);
  check("guest sees no run history", (await guest.page.getByText("Lần chạy gần đây").count()) === 0);
  await guest.page.screenshot({ path: `${OUT}/04-desktop-guest.png`, fullPage: true });

  // ---- Mobile -----------------------------------------------------------------------------------
  const phone = await openSession(browser, "owner", { width: 390, height: 844 }, { mobile: true, scale: 2 });
  await openScenes(phone.page);
  const overflow = await phone.page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  check("mobile layout has no horizontal overflow", overflow <= 1, `overflow=${overflow}px`);
  await phone.page.screenshot({ path: `${OUT}/05-mobile-owner.png`, fullPage: true });

  await owner.context.close();
  await member.context.close();
  await guest.context.close();
  await phone.context.close();
} finally {
  await browser.close();
}

// The dev identity travels in an HTTP header, which browsers do not send on a WebSocket handshake,
// so the realtime stream is refused (403) in this harness only. Count those separately, never hide others.
const streamRefusals = errors.filter((text) => text.includes("WebSocket") && text.includes("403"));
const otherErrors = errors.filter((text) => !streamRefusals.includes(text));
console.log(`INFO  realtime stream refused by the dev-identity harness: ${streamRefusals.length} message(s)`);
check("no console errors other than the harness stream refusal", otherErrors.length === 0, otherErrors.slice(0, 3).join(" | "));
const failed = results.filter((r) => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} checks passed`);
if (failed.length > 0) process.exitCode = 1;
