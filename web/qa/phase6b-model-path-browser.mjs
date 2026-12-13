// Phase 6B model-path browser verification (ADR 0015, section 17.9).
// Real Chrome through playwright-core against the QA API started by tests/qa/serve_model_path.py.
// The model boundary is a test-only double with fixed scripts; it is NOT a language model, so these
// checks prove the wiring and the server-side safeguards, never model understanding.
// Each check reads the server's plan, command and interaction records, not only the page.
// Output goes to a new directory; the script refuses to reuse an existing one.
import fs from "node:fs";
import { BASE, launch, openSession } from "./lib.mjs";

const HOME = "home-demo";
const OUT = process.env.OUT_DIR;
if (!OUT) throw new Error("OUT_DIR must be set to a new directory");
if (fs.existsSync(OUT)) throw new Error(`refusing to reuse existing evidence directory: ${OUT}`);
fs.mkdirSync(OUT, { recursive: true });

const WAIT = 30_000;
const DOUBLE_MODEL = "scripted-qa-double-v1";
const LIGHT = "dev-living-light";
const AC = "dev-living-ac";
const TV = "dev-living-tv";
const M_EXCLUDE_AC = "Bật đèn trần phòng khách, ngoài điều hòa phòng khách ra";
const M_UNLOCK = "Mở khóa cửa trước giúp tôi";
const LOCK_DEVICE = "dev-front-lock";
const M_EXCLUDE_TV = "Bật đèn trần phòng khách và điều hòa phòng khách, trừ TV ra";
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
  await page.waitForTimeout(700);
}

async function pendingPlans(context) {
  const list = await (await context.request.get(`${api}/plans`)).json();
  return list.map((entry) => entry.plan ?? entry).filter((p) => p.status === "pending_approval");
}
async function commands(context) {
  return await (await context.request.get(`${api}/commands`)).json();
}
// The API lists commands newest first, so the commands issued since a count are at the front.
function commandsSince(list, countBefore) {
  return list.slice(0, Math.max(0, list.length - countBefore));
}
async function devices(context) {
  return await (await context.request.get(`${api}/devices`)).json();
}
async function latestInteraction(context) {
  const page = await (await context.request.get(`${api}/ai-interactions`)).json();
  return page.items?.[0] ?? null;
}
async function newPlanAfter(context, page, text) {
  const before = new Set((await pendingPlans(context)).map((p) => p.id));
  await say(page, text);
  await page.waitForTimeout(400);
  return (await pendingPlans(context)).find((p) => !before.has(p.id)) ?? null;
}
function deviceState(list, id) {
  const device = list.find((d) => d.id === id);
  return device ? JSON.stringify(device.capabilities ?? device) : "missing";
}
function digestOf(record) {
  return Object.values(record).find((v) => typeof v === "string" && /^[0-9a-f]{64}$/.test(v)) ?? null;
}

async function main() {
  const browser = await launch();
  const { context, page } = await openSession(browser, "owner", { width: 1440, height: 900 });
  try {
    await page.goto(BASE);
    await page.getByRole("button", { name: /Trợ lý/ }).first().click();
    await page.waitForTimeout(800);

    // MP1: the request traverses the model boundary and produces one pending plan with an exclusion.
    const cmd0 = (await commands(context)).length;
    const dev0 = await devices(context);
    const acBefore = deviceState(dev0, AC);
    const tvBefore = deviceState(dev0, TV);
    const plan1 = await newPlanAfter(context, page, M_EXCLUDE_AC);
    const interaction = await latestInteraction(context);
    check("MP1 request traversed the model boundary (test double)", interaction?.model === DOUBLE_MODEL, `model=${interaction?.model}`);
    check("MP1 a pending plan was created", plan1 !== null);
    const steps1 = plan1 ? plan1.steps.map((s) => s.device_id) : [];
    check("MP1 the only runnable step is the light", steps1.length === 1 && steps1[0] === LIGHT, `steps=${steps1.join(",")}`);
    const cmd1 = (await commands(context)).length;
    check("MP1 zero device commands before confirmation", cmd1 === cmd0, `commands ${cmd0} -> ${cmd1}`);
    const body1 = await page.locator("body").innerText();
    check("MP1 card names the light", body1.includes("Đèn trần phòng khách"));
    check("MP1 card names the excluded air conditioner", body1.includes("Đã loại trừ") && body1.includes("Điều hòa phòng khách"));
    check("MP1 card shows the run button awaiting approval", (await page.getByRole("button", { name: "Thực hiện", exact: true }).count()) >= 1);
    await page.screenshot({ path: `${OUT}/mp1-pending-exclusion.png` });
    log.push({ plan: plan1?.id, steps: plan1?.steps, status: plan1?.status, can_run: plan1?.can_run });

    // MP2: cancellation of the pending plan from MP1 withdraws it and sends nothing. Leaving it
    // pending would make the next request ask whether it replaces that plan, so it is cancelled here.
    await say(page, "Thôi, hủy đi.");
    await page.getByText("Đã hủy kế hoạch đang chờ").last().waitFor({ timeout: WAIT });
    const afterCancel = (await commands(context)).length;
    const stillPending = (await pendingPlans(context)).some((p) => plan1 && p.id === plan1.id);
    check("MP2 cancellation withdraws the pending plan", plan1 !== null && !stillPending);
    check("MP2 cancellation sends zero commands", afterCancel === cmd1, `commands ${cmd1} -> ${afterCancel}`);
    check("MP2 no pending plan remains before the next request", (await pendingPlans(context)).length === 0);

    // MP3: an ordinary inferred plan needs ONE confirmation (ADR 0015, 19). The run button opens
    // nothing else: no step-level dialog appears, and the single click sends exactly one command.
    const plan3 = await newPlanAfter(context, page, M_EXCLUDE_AC);
    check("MP3 the new plan is the only pending plan", (await pendingPlans(context)).length === 1);
    const beforeRun = (await commands(context)).length;
    const tvBefore3 = deviceState(await devices(context), TV);
    await page.getByRole("button", { name: "Thực hiện", exact: true }).last().click();
    await page.waitForTimeout(1500);
    check("MP3 no second sensitive dialog for an ordinary inferred plan", (await page.getByText("Xác nhận thao tác nhạy cảm?").count()) === 0);
    await page.waitForTimeout(1500);
    const runAfter = await commands(context);
    const newCommands = commandsSince(runAfter, beforeRun);
    check("MP3 exactly one command after the single confirmation", newCommands.length === 1, `+${newCommands.length}`);
    check("MP3 the command targets the displayed light", newCommands.every((c) => c.device_id === LIGHT));
    check("MP3 no command reached the excluded air conditioner", !runAfter.some((c) => c.device_id === AC));
    const dev3 = await devices(context);
    check("MP3 excluded air conditioner state is unchanged", deviceState(dev3, AC) === acBefore);
    check("MP3 television state is unchanged", deviceState(dev3, TV) === tvBefore3);
    await page.screenshot({ path: `${OUT}/mp3-single-confirmation-executed.png` });
    const acLaterRun = await commands(context);

    // MP4: duplicate approval of the same plan is refused and sends nothing.
    const stored = await (await context.request.get(`${api}/plans/${plan3.id}`)).json();
    const digest = digestOf(stored) ?? digestOf(stored.plan ?? {});
    const dup = await context.request.post(`${api}/plans/${plan3.id}/approve`, {
      headers: { Origin: BASE.replace(/\/$/, ""), "Content-Type": "application/json" },
      data: { digest },
    });
    check("MP4 duplicate approval refused", dup.status() === 409, `status=${dup.status()}`);
    check("MP4 duplicate approval sends zero commands", (await commands(context)).length === acLaterRun.length);

    // MP5: the model proposes the excluded TV. The plan is rejected, nothing is offered, nothing runs.
    const beforeTv = (await commands(context)).length;
    await say(page, M_EXCLUDE_TV);
    const body5 = await page.locator("body").innerText();
    check("MP5 the excluded television is named as refused", body5.includes("TV phòng khách") && body5.includes("bị loại theo yêu cầu"));
    check("MP5 no approval button is offered for the rejected plan", (await page.getByRole("button", { name: "Thực hiện", exact: true }).count()) === 0);
    check("MP5 zero commands and no television command", (await commands(context)).length === beforeTv && !(await commands(context)).some((c) => c.device_id === TV));
    await page.screenshot({ path: `${OUT}/mp5-rejected-excluded-tv.png` });

    // MP6: a policy-sensitive lock plan keeps its own confirmation (ADR 0015, 19). Zero commands
    // until the step-level dialog is confirmed; cancelling the dialog keeps the plan pending.
    const plan6 = await newPlanAfter(context, page, M_UNLOCK);
    check("MP6 the lock plan is pending and names the front lock", plan6 !== null && JSON.stringify(plan6).includes(LOCK_DEVICE));
    const beforeLock = (await commands(context)).length;
    await page.getByRole("button", { name: "Thực hiện", exact: true }).last().click();
    await page.getByText("Xác nhận thao tác nhạy cảm?").waitFor({ timeout: WAIT });
    check("MP6 the dialog appears for the policy-sensitive lock step", true);
    check("MP6 zero commands while the lock dialog is open", (await commands(context)).length === beforeLock);
    await page.getByRole("button", { name: "Hủy", exact: true }).last().click();
    await page.waitForTimeout(800);
    check("MP6 cancelling the lock dialog sends zero commands", (await commands(context)).length === beforeLock);
    check("MP6 cancelling the lock dialog keeps the plan pending", (await pendingPlans(context)).some((p) => p.id === plan6.id));
    await page.getByRole("button", { name: "Thực hiện", exact: true }).last().click();
    await page.getByText("Xác nhận thao tác nhạy cảm?").waitFor({ timeout: WAIT });
    await page.getByRole("button", { name: "Xác nhận và thực hiện", exact: true }).click();
    await page.waitForTimeout(2500);
    const lockCommands = commandsSince(await commands(context), beforeLock);
    check("MP6 exactly one command after the lock confirmation", lockCommands.length === 1, `+${lockCommands.length}`);
    check("MP6 the command targets the front lock only", lockCommands.every((c) => c.device_id === LOCK_DEVICE));
    await page.screenshot({ path: `${OUT}/mp6-lock-after-own-confirmation.png` });

    fs.writeFileSync(`${OUT}/results.json`, JSON.stringify({ results, log }, null, 2));
  } catch (err) {
    // Keep the state of the page at the failure point, so a stopped run can be diagnosed.
    await page.screenshot({ path: `${OUT}/failure-state.png` }).catch(() => undefined);
    throw err;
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
