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

    // MP3: a sensitive step needs a second explicit confirmation in the dialog (PlanCard). The first
    // click opens the dialog and sends nothing; cancelling it keeps the plan pending and sends nothing.
    const plan3 = await newPlanAfter(context, page, M_EXCLUDE_AC);
    check("MP3 the new plan is the only pending plan", (await pendingPlans(context)).length === 1);
    const beforeDialog = (await commands(context)).length;
    await page.getByRole("button", { name: "Thực hiện", exact: true }).last().click();
    await page.getByText("Xác nhận thao tác nhạy cảm?").waitFor({ timeout: WAIT });
    const dialogText = await page.locator("body").innerText();
    check("MP3 the dialog names the displayed light and action", dialogText.includes("Đèn trần phòng khách") && dialogText.includes("Bật"));
    check("MP3 zero commands while the dialog is open", (await commands(context)).length === beforeDialog);
    await page.screenshot({ path: `${OUT}/mp3a-second-confirmation-dialog.png` });
    await page.getByRole("button", { name: "Hủy", exact: true }).last().click();
    await page.waitForTimeout(800);
    check("MP3 cancelling the dialog sends zero commands", (await commands(context)).length === beforeDialog);
    check("MP3 cancelling the dialog keeps the plan pending", (await pendingPlans(context)).some((p) => p.id === plan3.id));

    // MP3b: the second confirmation runs exactly the displayed plan: the light, once.
    const runBefore = (await commands(context)).length;
    await page.getByRole("button", { name: "Thực hiện", exact: true }).last().click();
    await page.getByText("Xác nhận thao tác nhạy cảm?").waitFor({ timeout: WAIT });
    await page.getByRole("button", { name: "Xác nhận và thực hiện", exact: true }).click();
    await page.waitForTimeout(2500);
    const runAfter = await commands(context);
    const newCommands = runAfter.slice(runBefore);
    check("MP3b exactly one command after the second confirmation", newCommands.length === 1, `+${newCommands.length}`);
    check("MP3b the command targets the displayed light", newCommands.every((c) => c.device_id === LIGHT));
    check("MP3b no command reached the excluded air conditioner", !runAfter.some((c) => c.device_id === AC));
    const dev3 = await devices(context);
    check("MP3b excluded air conditioner state is unchanged", deviceState(dev3, AC) === acBefore);
    check("MP3b television state is unchanged", deviceState(dev3, TV) === tvBefore);
    await page.screenshot({ path: `${OUT}/mp3b-after-approval.png` });

    // MP4: duplicate approval of the same plan is refused and sends nothing.
    const stored = await (await context.request.get(`${api}/plans/${plan3.id}`)).json();
    const digest = digestOf(stored) ?? digestOf(stored.plan ?? {});
    const dup = await context.request.post(`${api}/plans/${plan3.id}/approve`, {
      headers: { Origin: BASE.replace(/\/$/, ""), "Content-Type": "application/json" },
      data: { digest },
    });
    check("MP4 duplicate approval refused", dup.status() === 409, `status=${dup.status()}`);
    check("MP4 duplicate approval sends zero commands", (await commands(context)).length === runAfter.length);

    // MP5: the model proposes the excluded TV. The plan is rejected, nothing is offered, nothing runs.
    const beforeTv = (await commands(context)).length;
    await say(page, M_EXCLUDE_TV);
    const body5 = await page.locator("body").innerText();
    check("MP5 the excluded television is named as refused", body5.includes("TV phòng khách") && body5.includes("bị loại theo yêu cầu"));
    check("MP5 no approval button is offered for the rejected plan", (await page.getByRole("button", { name: "Thực hiện", exact: true }).count()) === 0);
    check("MP5 zero commands and no television command", (await commands(context)).length === beforeTv && !(await commands(context)).some((c) => c.device_id === TV));
    await page.screenshot({ path: `${OUT}/mp5-rejected-excluded-tv.png` });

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
