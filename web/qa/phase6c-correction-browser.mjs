// Phase 6C browser verification of a pronoun correction through the model path (ADR 0016, 21-22).
// Real Chrome through playwright-core against the QA API started by tests/qa/serve_model_path.py.
// The model boundary is the test-only scripted double (fixed scripts per exact message). It is NOT a
// language model: these checks prove the wiring and the server-side safeguards, never the
// understanding of the words. Each check reads the server's plan, command and device records.
// Output goes to a new directory; the script refuses to reuse an existing one.
import fs from "node:fs";
import { BASE, launch, openSession } from "./lib.mjs";

const HOME = "home-demo";
const OUT = process.env.OUT_DIR;
if (!OUT) throw new Error("OUT_DIR must be set to a new directory");
if (fs.existsSync(OUT)) throw new Error(`refusing to reuse existing evidence directory: ${OUT}`);
fs.mkdirSync(OUT, { recursive: true });

const WAIT = 30_000;
const api = `${BASE}api/v1/homes/${HOME}`;
const origin = BASE.replace(/\/$/, "");
const LIGHT = "dev-living-light";
const FIRST = "Đèn phòng khách hơi chói, chỉnh giúp tôi với.";
const CORRECTION = "Cái đèn đó chỉnh lại 40 phần trăm giúp tôi nhé.";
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
  await page.waitForTimeout(900);
}

async function listPlans(context) {
  return (await (await context.request.get(`${api}/plans`)).json()).map((entry) => entry.plan ?? entry);
}
async function planById(context, id) {
  const body = await (await context.request.get(`${api}/plans/${id}`)).json();
  return body.plan ?? body;
}
async function commandCount(context) {
  return (await (await context.request.get(`${api}/commands`)).json()).length;
}
async function brightnessOf(context) {
  const device = await (await context.request.get(`${api}/devices/${LIGHT}`)).json();
  const cap = (device.capabilities ?? []).find((c) => c.kind === "brightness");
  return cap?.value ?? null;
}
function digestOf(record) {
  return Object.values(record).find((v) => typeof v === "string" && /^[0-9a-f]{64}$/.test(v)) ?? null;
}
function stepsOf(plan) {
  return plan.steps ?? [];
}

async function main() {
  const browser = await launch();
  const owner = await openSession(browser, "owner", { width: 1440, height: 900 });
  // Every planning reply, in order, so the route and guardrails of each turn are read directly.
  const replies = [];
  owner.page.on("response", async (res) => {
    if (res.request().method() === "POST" && new URL(res.url()).pathname.endsWith("/plans")) {
      replies.push(await res.json().catch(() => ({})));
    }
  });
  const { context, page } = owner;
  try {
    await page.goto(BASE);
    await page.getByRole("button", { name: /Trợ lý/ }).first().click();
    await page.waitForTimeout(800);
    // Clean start: withdraw any pending plan left by an earlier run.
    for (const p of (await listPlans(context)).filter((x) => x.status === "pending_approval")) {
      await context.request.post(`${api}/plans/${p.id}/reject`, {
        headers: { Origin: origin, "Content-Type": "application/json" },
        data: { digest: digestOf(p) },
      });
    }
    const commands0 = await commandCount(context);
    const brightness0 = await brightnessOf(context);
    log.push({ brightnessBefore: brightness0 });

    // C1: the unclear first request is answered by the model path and held as plan A (brightness 60).
    await say(page, FIRST);
    const first = replies[0] ?? {};
    check("C1 the unclear request went through the model path", first.route === "llm", `route=${first.route}`);
    const planA = (await listPlans(context)).find((p) => p.status === "pending_approval");
    check("C1 the first request created one pending plan on the living light", Boolean(planA) && stepsOf(await planById(context, planA.id)).some((s) => s.device_id === LIGHT), `plan=${planA?.id ?? "none"}`);
    check("C1 zero commands before approval", (await commandCount(context)) === commands0);
    await page.screenshot({ path: `${OUT}/c1-first-offer.png` });

    // C2: the pronoun correction is grounded in plan A and replaces it with plan B (brightness 40).
    await say(page, CORRECTION);
    const second = replies[1] ?? {};
    check("C2 the correction went through the model path", second.route === "llm", `route=${second.route}`);
    check("C2 the correction is grounded by value", (second.guardrails ?? []).includes("CORRECTION_GROUNDED"), `guardrails=${JSON.stringify(second.guardrails)}`);
    check("C2 the reply names plan A as withdrawn", second.withdrawn_plan_id === planA?.id, `withdrawn=${second.withdrawn_plan_id}`);
    const planAAfter = planA ? await planById(context, planA.id) : null;
    check("C2 plan A is rejected, not executable", planAAfter?.status === "rejected", `status=${planAAfter?.status}`);
    const planB = (await listPlans(context)).find((p) => p.status === "pending_approval");
    check("C2 plan B is pending with its own confirmation", Boolean(planB) && planB.id !== planA?.id, `plan=${planB?.id ?? "none"}`);
    const planBFull = planB ? await planById(context, planB.id) : null;
    check("C2 plan B carries brightness 40", stepsOf(planBFull ?? {}).some((s) => s.device_id === LIGHT && Number(s.value) === 40), `steps=${JSON.stringify(stepsOf(planBFull ?? {}).map((s) => [s.device_id, s.value]))}`);
    check("C2 zero commands for the replacement before approval", (await commandCount(context)) === commands0);
    await page.screenshot({ path: `${OUT}/c2-replacement-offer.png` });
    log.push({ planA: planA?.id, planB: planB?.id });

    // C3: the withdrawn plan cannot be approved by any request.
    const approveA = await context.request.post(`${api}/plans/${planA.id}/approve`, {
      headers: { Origin: origin, "Content-Type": "application/json" },
      data: { digest: digestOf(planAAfter) },
    });
    check("C3 approval of the withdrawn plan A is refused", approveA.status() === 409, `status=${approveA.status()}`);
    check("C3 refused approval sends zero commands", (await commandCount(context)) === commands0);

    // C4: plan B is approved and executed through the normal routes; the device reaches 40.
    const approveB = await context.request.post(`${api}/plans/${planB.id}/approve`, {
      headers: { Origin: origin, "Content-Type": "application/json" },
      data: { digest: digestOf(planBFull) },
    });
    check("C4 approval of plan B is answered", approveB.status() === 200, `status=${approveB.status()}`);
    const before = await commandCount(context);
    const runB = await context.request.post(`${api}/plans/${planB.id}/execute`, {
      headers: { Origin: origin, "Content-Type": "application/json" },
      data: {},
    });
    const ran = await runB.json();
    const issued = (await commandCount(context)) - before;
    const brightnessAfter = await brightnessOf(context);
    log.push({ runStatus: runB.status(), planStatus: ran.status, stepResults: ran.results, issued, brightnessAfter });
    check("C4 the run of plan B is answered", runB.status() === 200, `status=${runB.status()}`);
    check("C4 exactly one command was issued for the light", issued === 1, `issued=${issued}`);
    check("C4 the device reports brightness 40 after the run", Number(brightnessAfter) === 40, `before=${brightness0} after=${brightnessAfter}`);
    await page.waitForTimeout(500);
    await page.screenshot({ path: `${OUT}/c4-after-run.png` });

    // C5: a second execution of the same plan is refused and sends nothing.
    const again = await context.request.post(`${api}/plans/${planB.id}/execute`, {
      headers: { Origin: origin, "Content-Type": "application/json" },
      data: {},
    });
    const afterAgain = await commandCount(context);
    check("C5 a second execution of plan B is refused", again.status() >= 400, `status=${again.status()}`);
    check("C5 the refused second execution sends zero commands", afterAgain === before + issued);

    fs.writeFileSync(`${OUT}/results.json`, JSON.stringify({ results, log, replies }, null, 2));
  } finally {
    await browser.close();
  }
  const failed = results.filter((r) => !r.ok);
  console.log(`\n${results.length - failed.length}/${results.length} checks passed`);
  if (failed.length) process.exitCode = 1;
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
