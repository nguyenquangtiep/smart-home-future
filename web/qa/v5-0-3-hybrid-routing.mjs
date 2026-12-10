// V5.0.3 QA (part 2): deterministic routing, advisory recommendations, status answers and the
// governance routing panel. Needs the same local backend as v5-0-3-chat-approvals.mjs (dev
// identity, deterministic mock planner, never live AI), served through Vite.
// Example: BASE_URL=http://127.0.0.1:5173/ OUT=../../docs/08_quality_assurance/assets/v5-0-3 node v5-0-3-hybrid-routing.mjs
import { BASE, launch, openSession } from "./lib.mjs";

const OUT = process.env.OUT ?? ".";
const DESKTOP = { width: 1440, height: 900 };
const PHONE = { width: 390, height: 844 };
const results = [];
const browser = await launch();

function check(name, ok, detail = "") {
  results.push({ name, ok, detail });
  console.log(`${ok ? "PASS" : "FAIL"} ${name}${detail ? ` — ${detail}` : ""}`);
}

async function nav(page, name, mobile) {
  const scope = page.locator(mobile ? "nav.nav--bottom" : "nav.nav--side");
  await scope.getByRole("button", { name: new RegExp(`^${name}`) }).click();
}

async function send(page, text) {
  const before = await page.locator(".plan-card").count();
  const input = page.getByLabel("Yêu cầu của bạn");
  await input.fill(text);
  await input.press("Enter");
  await page.waitForFunction((n) => document.querySelectorAll(".plan-card").length > n, before, { timeout: 15000 });
  return page.locator(".plan-card").last();
}

// 12-13. A simple command and a status question are answered without an AI call.
{
  const { context, page } = await openSession(browser, "owner", DESKTOP);
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto(BASE);
  await nav(page, "Trợ lý", false);
  const command = await send(page, "Tắt hết đèn");
  const commandText = await command.innerText();
  check("simple command shows the no-AI badge", commandText.includes("Không dùng lượt AI"));
  check("simple command is runnable", (await command.getByRole("button", { name: "Xác nhận và thực hiện" }).count()) === 1);
  await page.screenshot({ path: `${OUT}/12_desktop_deterministic_command.png` });
  const answer = await send(page, "Điều hòa phòng khách đang bật không?");
  const answerText = await answer.innerText();
  check("status question is answered from current state", answerText.includes("Điều hòa phòng khách:"));
  check("status answer has no run button", (await answer.getByRole("button", { name: "Xác nhận và thực hiện" }).count()) === 0);
  await page.screenshot({ path: `${OUT}/13_desktop_status_answer.png` });
  check("no page errors", errors.length === 0, errors.join(" | "));
  await context.close();
}

// 14-15. A future arrival is advisory only; follow-ups refine it; "tôi về rồi" makes it runnable.
{
  const { context, page } = await openSession(browser, "owner", DESKTOP);
  await page.goto(BASE);
  await nav(page, "Trợ lý", false);
  const advisory = await send(page, "Tối nay 7h tôi về nhà, hãy chuẩn bị.");
  const text = await advisory.innerText();
  check("arrival request is labelled advisory", text.includes("Gợi ý cho") && text.includes("Chưa hẹn giờ") && text.includes("Sẽ kiểm tra lại khi thực hiện"));
  check("advisory card has no run button", (await advisory.getByRole("button", { name: "Xác nhận và thực hiện" }).count()) === 0);
  await send(page, "Về lúc 8h nhé");
  const refined = await send(page, "để 25 độ");
  const refinedText = await refined.innerText();
  check("refinement updates time and temperature", refinedText.includes("20:00") && refinedText.includes("25"));
  await page.screenshot({ path: `${OUT}/14_desktop_advisory_arrival_refined.png` });
  const now = await send(page, "tôi về rồi");
  check("arrival now becomes a runnable plan", (await now.getByRole("button", { name: "Xác nhận và thực hiện" }).count()) === 1);
  await context.close();
}

// 15. Mobile: a goal-oriented recommendation ("Tôi thấy nóng quá") with the composer visible.
{
  const { context, page } = await openSession(browser, "owner", PHONE);
  await page.goto(BASE);
  await nav(page, "Trợ lý", true);
  const hot = await send(page, "Tôi thấy nóng quá.");
  const hotText = await hot.innerText();
  check("goal request becomes a recommendation", hotText.includes("Đề xuất theo nhu cầu"));
  const box = await page.locator(".assistant__composer").boundingBox();
  check("composer stays visible on mobile", box !== null && box.y + box.height <= PHONE.height);
  await page.screenshot({ path: `${OUT}/15_mobile_goal_recommendation.png` });
  await context.close();
}

// 16. Governance: rule-handled requests are separated from AI calls, with guardrail counts.
{
  const { context, page } = await openSession(browser, "owner", DESKTOP);
  await page.goto(BASE);
  await nav(page, "Quản trị AI", false);
  const panel = page.locator("section[aria-labelledby=\"routing-title\"]");
  await panel.waitFor({ timeout: 15000 });
  await panel.scrollIntoViewIfNeeded();
  const panelText = await panel.innerText();
  check("governance shows rule-handled requests", panelText.includes("Xử lý bằng quy tắc"));
  check("governance names the temporal guardrail", panelText.includes("TEMPORAL_ADVISORY"));
  await panel.screenshot({ path: `${OUT}/16_desktop_governance_routing.png` });
  await context.close();
}

await browser.close();
const failed = results.filter((r) => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} checks passed`);
process.exit(failed.length === 0 ? 0 : 1);
