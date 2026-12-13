// Phase 6B browser verification: inferred multi-device plan confirmation (ADR 0015, section 17).
// Real Chrome through playwright-core, the local API in memory mode, dev identity headers only.
// Each check reads the server's plan and command list, not only the page. Output goes to a new
// directory; the script refuses to reuse an existing one.
import fs from "node:fs";
import { BASE, launch, openSession } from "./lib.mjs";

const HOME = "home-demo";
const OUT = process.env.OUT_DIR;
if (!OUT) throw new Error("OUT_DIR must be set to a new directory");
if (fs.existsSync(OUT)) throw new Error(`refusing to reuse existing evidence directory: ${OUT}`);
fs.mkdirSync(OUT, { recursive: true });

const WAIT = 30_000;
const api = `${BASE}api/v1/homes/${HOME}`;
const results = [];
const log = [];
function check(name, ok, detail = "") {
  results.push({ name, ok: Boolean(ok), detail });
  console.log(ok ? "PASS" : "FAIL", name, detail ? `- ${detail}` : "");
}

async function say(page, text) {
  await page.getByPlaceholder("Nhập yêu cầu…").fill(text);
  await page.getByRole("button", { name: "Gửi", exact: true }).click();
  await page.getByText("Đang lập kế hoạch…").waitFor({ state: "detached", timeout: WAIT }).catch(() => undefined);
  await page.waitForTimeout(600);
}

async function plans(context) {
  return (await (await context.request.get(`${api}/plans`)).json()).map((p) => p.plan);
}
async function commands(context) {
  return (await (await context.request.get(`${api}/commands`)).json());
}
async function planById(context, id) {
  return (await context.request.get(`${api}/plans/${id}`)).json();
}
function digestOf(record) {
  const hit = Object.values(record).find((v) => typeof v === "string" && /^[0-9a-f]{64}$/.test(v));
  return hit ?? null;
}

async function newPlanAfter(context, page, text) {
  const before = new Set((await plans(context)).filter((p) => p.status === "pending_approval").map((p) => p.id));
  await say(page, text);
  await page.waitForTimeout(400);
  const after = (await plans(context)).filter((p) => p.status === "pending_approval");
  return after.find((p) => !before.has(p.id)) ?? null;
}

async function main() {
  const browser = await launch();
  const { context, page } = await openSession(browser, "owner", { width: 1440, height: 900 });
  try {
    await page.goto(BASE);
    await page.getByRole("button", { name: /Trợ lý/ }).first().click();
    await page.waitForTimeout(800);

    // B1: an inferred multi-device request produces one server-held plan with two device steps.
    const cmd0 = (await commands(context)).length;
    const plan = await newPlanAfter(context, page, "Bật đèn trần phòng khách và bật điều hòa phòng khách.");
    check("B1 multi-device request creates a pending server plan", plan !== null);
    const cmd1 = (await commands(context)).length;
    check("B1 zero device commands before confirmation", cmd1 === cmd0, `commands ${cmd0} -> ${cmd1}`);
    const steps = plan ? plan.steps.map((s) => s.device_id) : [];
    check("B1 plan has the two expected devices", steps.includes("dev-living-light") && steps.includes("dev-living-ac"), `steps=${steps.join(",")}`);
    log.push({ plan: plan?.id, steps: plan?.steps, status: plan?.status, can_run: plan?.can_run });
    await page.screenshot({ path: `${OUT}/b1-pending-multi-device.png` });
    const cardText = await page.locator("body").innerText();
    check("B1 card shows the first device name", cardText.includes("Đèn trần phòng khách"));
    check("B1 card shows the second device name", cardText.includes("Điều hòa phòng khách"));
    check("B1 card shows the run button awaiting approval", (await page.getByRole("button", { name: "Thực hiện", exact: true }).count()) >= 1);

    // B2: cancellation by the person withdraws the plan and sends no command.
    const cancelPlan = await newPlanAfter(context, page, "Bật đèn trần phòng khách và bật điều hòa phòng khách.");
    await say(page, "Thôi, hủy đi.");
    await page.getByText("Đã hủy kế hoạch đang chờ").last().waitFor({ timeout: WAIT });
    const cancelled = await planById(context, cancelPlan.id);
    check("B2 cancellation sets the server status to rejected", cancelled?.status === "rejected", `status=${cancelled?.status}`);
    check("B2 cancellation sends zero commands", (await commands(context)).length === cmd1);

    // B3: approval of the displayed plan executes exactly its steps, once.
    const runBefore = (await commands(context)).length;
    await page.getByRole("button", { name: "Thực hiện", exact: true }).last().click();
    await page.waitForTimeout(2500);
    const approved = await planById(context, plan.id);
    check("B3 approval runs the displayed plan", ["succeeded", "approved", "executing"].includes(approved?.status), `status=${approved?.status}`);
    const runAfter = (await commands(context)).length;
    check("B3 exactly one command per device step", runAfter - runBefore === steps.length, `commands +${runAfter - runBefore}, steps ${steps.length}`);
    await page.screenshot({ path: `${OUT}/b3-after-approval.png` });

    // B4: duplicate approval of the same plan is refused and sends nothing.
    const stored = await planById(context, plan.id);
    const digest = digestOf(stored) ?? digestOf(stored.plan ?? {});
    check("B4 stored plan exposes its digest", digest !== null);
    const dup = await context.request.post(`${api}/plans/${plan.id}/approve`, {
      headers: { Origin: BASE.replace(/\/$/, ""), "Content-Type": "application/json" },
      data: { digest },
    });
    check("B4 duplicate approval refused", dup.status() === 409, `status=${dup.status()}`);
    check("B4 duplicate approval sends zero commands", (await commands(context)).length === runAfter);

    // B5: an exclusion in the request must not reach a runnable plan.
    const excl = await newPlanAfter(context, page, "Bật đèn trần phòng khách và bật điều hòa phòng khách, trừ điều hòa phòng khách.");
    const exclSteps = excl ? excl.steps.map((s) => s.device_id) : [];
    check("B5 excluded device absent from any runnable plan", !exclSteps.includes("dev-living-ac"), `steps=${exclSteps.join(",") || "none"}`);
    check("B5 exclusion request sends zero commands", (await commands(context)).length === runAfter);
    await page.screenshot({ path: `${OUT}/b5-exclusion.png` });

    fs.writeFileSync(`${OUT}/results.json`, JSON.stringify({ results, log }, null, 2));
  } finally {
    await browser.close();
  }
  const failed = results.filter((r) => !r.ok);
  console.log(`\n${results.length - failed.length}/${results.length} checks passed`);
  if (failed.length) process.exitCode = 1;
}

main().catch((err) => {
  console.error(err);
  process.exitCode = 2;
});
