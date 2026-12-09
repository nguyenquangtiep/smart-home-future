// Screenshots of the V5.0.2 AI quota states. Needs a local backend with demo sign-in and synthetic
// data (live AI off). The last two shots replace two API answers in the browser (route.fulfill)
// to show the enabled and quota-exceeded states without any live AI call; they are labelled
// "mô phỏng phản hồi API" in the QA report.
// Example: BASE_URL=http://localhost:5187/ OUT=../../docs/08_quality_assurance/assets/ai-quota node ai-quota-screens.mjs
import { BASE, launch } from "./lib.mjs";

const OUT = process.env.OUT ?? ".";
const browser = await launch();

async function signedIn(role, viewport, mobile = false) {
  const context = await browser.newContext({ viewport, isMobile: mobile, hasTouch: mobile });
  const page = await context.newPage();
  await page.goto(BASE);
  await page.getByRole("button", { name: role === "owner" ? /Chủ nhà/ : /Thành viên/ }).first().click();
  await page.getByRole("button", { name: "Trợ lý" }).first().waitFor();
  return { context, page };
}

async function ask(page) {
  await page.getByRole("button", { name: "Trợ lý" }).first().click();
  await page.locator(".assistant__quota").first().waitFor();
  await page.getByLabel("Yêu cầu của bạn").fill("Tắt đèn phòng khách");
  await page.getByRole("button", { name: "Gửi" }).click();
  await page.locator(".plan-card").last().waitFor();
}

// 1. Desktop assistant, live AI off: the quota line and the "AI chưa bật" reply.
{
  const { context, page } = await signedIn("owner", { width: 1440, height: 900 });
  await ask(page);
  await page.screenshot({ path: `${OUT}/01_desktop_assistant_ai_off.png` });
  // 2. Governance quota section as a demo owner: demo pool only, no system totals.
  await page.getByRole("button", { name: "Quản trị AI" }).first().click();
  const panel = page.locator('section[aria-labelledby="quota-title"]');
  await panel.locator(".quota").waitFor();
  await panel.scrollIntoViewIfNeeded();
  await panel.screenshot({ path: `${OUT}/02_governance_quota_demo_view.png` });
  await context.close();
}

// 3. Mobile assistant as a demo member.
{
  const { context, page } = await signedIn("member", { width: 390, height: 844 }, true);
  await ask(page);
  await page.screenshot({ path: `${OUT}/03_mobile_assistant_ai_off.png` });
  await context.close();
}

// 4-5. Enabled allowance and a quota refusal (API answers replaced in the browser only).
{
  const { context, page } = await signedIn("owner", { width: 1440, height: 900 });
  const allowance = {
    enabled: true, pool: "demo", day: "2026-12-09", resets_at: "2026-12-10T08:00:00Z",
    timezone: "America/Los_Angeles", in_flight: false,
    today: { limit: 10, used: 10, remaining: 0 }, minute: { limit: 3, used: 0, remaining: 3 },
  };
  await context.route("**/ai-quota", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(allowance) }),
  );
  await context.route("**/plans", (route) =>
    route.request().method() === "POST"
      ? route.fulfill({
          status: 429,
          headers: { "Retry-After": "38520" },
          contentType: "application/json",
          body: JSON.stringify({
            detail: {
              code: "AI_QUOTA_EXCEEDED",
              message: "Bạn đã dùng hết lượt AI dùng thử của hôm nay. Thử lại sau khoảng 11 giờ.",
              scope: "visitor_day",
              retry_after_s: 38520,
            },
          }),
        })
      : route.continue(),
  );
  await ask(page);
  await page.screenshot({ path: `${OUT}/04_desktop_quota_exceeded_mocked.png` });
  await context.close();
}

await browser.close();
console.log("screenshots written");
