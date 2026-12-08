import { chromium } from "playwright-core";

export const CHROME = process.env.CHROME_PATH ?? "C:/Program Files/Google/Chrome/Application/chrome.exe";
export const BASE = process.env.BASE_URL ?? "http://localhost:5173/";
export const ROLE_USER = { owner: "user-owner", member: "user-member", guest: "user-guest" };
export const ROLE_NAME = { owner: "owner", member: "member", guest: "guest" };

/** Browser-side stub for /api/v1/auth/session only (no DB credentials here). Data and commands go to the real API. */
export async function openSession(browser, role, viewport, { mobile = false, scale = 1 } = {}) {
  const context = await browser.newContext({
    viewport,
    isMobile: mobile,
    hasTouch: mobile,
    deviceScaleFactor: scale,
    extraHTTPHeaders: { "X-Dev-User": ROLE_USER[role] },
  });
  await context.route("**/api/v1/auth/session", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        user: { id: ROLE_USER[role], email: `${ROLE_USER[role]}@dev.invalid`, display_name: ROLE_NAME[role] },
        homes: [{ id: "home-demo", name: "Nhà mẫu (giả lập)", role: ROLE_NAME[role] }],
        csrf_token: "dev-csrf",
      }),
    }),
  );
  const page = await context.newPage();
  return { context, page };
}

export function launch(args = []) {
  return chromium.launch({
    executablePath: CHROME,
    headless: true,
    args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", ...args],
  });
}
