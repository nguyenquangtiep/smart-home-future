// Phase 6C browser verification: multi-turn conversation, supersession and context integrity
// (ADR 0016, section 23). Real Chrome through playwright-core against the local API, dev identity
// headers only. The router is the normal deterministic one: no model double is used, so these
// checks prove the application routes, the context token lifecycle and the plan lifecycle, never
// the language understanding of a model. Each check reads the server's plan and command records.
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
const AC = "dev-living-ac";
const PAIR = "Bật đèn trần phòng khách và bật điều hòa phòng khách.";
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
function digestOf(record) {
  return Object.values(record).find((v) => typeof v === "string" && /^[0-9a-f]{64}$/.test(v)) ?? null;
}
async function postPlan(context, body) {
  return context.request.post(`${api}/plans`, {
    headers: { Origin: origin, "Content-Type": "application/json" },
    data: body,
  });
}
async function setBehavior(context, device, behavior) {
  const response = await context.request.put(`${api}/simulator/devices/${device}/behavior`, {
    headers: { Origin: origin, "Content-Type": "application/json" },
    data: { behavior },
  });
  return response.status();
}
function pendingIds(plans) {
  return new Set(plans.filter((p) => p.status === "pending_approval").map((p) => p.id));
}

async function main() {
  const browser = await launch();
  const owner = await openSession(browser, "owner", { width: 1440, height: 900 });
  // Every planning request sent by the page, and every planning reply, in order.
  const sent = [];
  const replies = [];
  owner.page.on("request", (req) => {
    if (req.method() === "POST" && new URL(req.url()).pathname.endsWith("/plans")) {
      sent.push(JSON.parse(req.postData() ?? "{}"));
    }
  });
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
    // Start from a clean state: any pending plan from an earlier run is withdrawn first.
    for (const p of (await listPlans(context)).filter((x) => x.status === "pending_approval")) {
      await context.request.post(`${api}/plans/${p.id}/reject`, { headers: { Origin: origin, "Content-Type": "application/json" }, data: { digest: digestOf(p) } });
    }
    const commands0 = await commandCount(context);

    // S1: a two-device request creates plan A. Nothing is sent before approval.
    await say(page, PAIR);
    const planA = (await listPlans(context)).find((p) => p.status === "pending_approval");
    check("S1 two-device request creates one pending plan", Boolean(planA), `plan=${planA?.id ?? "none"}`);
    check("S1 zero commands before approval", (await commandCount(context)) === commands0);

    // S2: "Thôi, hủy đi." in the next turn withdraws plan A, and only plan A.
    await say(page, "Thôi, hủy đi.");
    const afterCancel = await planById(context, planA.id);
    check("S2 cancellation in the next turn rejects the referenced plan", afterCancel.status === "rejected", `status=${afterCancel.status}`);
    check("S2 cancellation sends zero commands", (await commandCount(context)) === commands0);
    check("S2 the cancelling turn carried the previous context token", Boolean(sent[1]?.context_token), `captured=${sent.length}`);
    await page.screenshot({ path: `${OUT}/s2-cancelled.png` });

    // S3: a new request after the cancellation creates plan B; plan A is not restored.
    await say(page, PAIR);
    const planB = (await listPlans(context)).find((p) => p.status === "pending_approval");
    check("S3 a new request creates plan B", Boolean(planB) && planB.id !== planA.id, `plan=${planB?.id ?? "none"}`);
    check("S3 the cancelled plan A is not restored", (await planById(context, planA.id)).status === "rejected");
    check("S3 zero commands before approval", (await commandCount(context)) === commands0);
    log.push({ planA: planA.id, planB: planB?.id });

    // S4: replaying the context token that the cancelling turn already consumed is refused.
    const replay = await postPlan(context, sent[1]);
    const replayBody = await replay.json();
    check("S4 replayed consumed token is refused", JSON.stringify(replayBody).includes("CONTEXT_STALE"), `status=${replay.status()}`);
    check("S4 replay sends zero commands", (await commandCount(context)) === commands0);
    check("S4 replay leaves plan B pending", (await planById(context, planB.id)).status === "pending_approval");

    // S5: a direct approval of the cancelled plan A is refused by the server.
    const approveA = await context.request.post(`${api}/plans/${planA.id}/approve`, {
      headers: { Origin: origin, "Content-Type": "application/json" },
      data: { digest: digestOf(afterCancel) },
    });
    check("S5 direct approval of a cancelled plan is refused", approveA.status() === 409, `status=${approveA.status()}`);
    check("S5 refused approval sends zero commands", (await commandCount(context)) === commands0);

    // S6: an independent tab has no conversation of its own. Its acceptance does not run plan B.
    const tab2 = await context.newPage();
    await tab2.goto(BASE);
    await tab2.getByRole("button", { name: /Trợ lý/ }).first().click();
    await tab2.waitForTimeout(800);
    await say(tab2, "Ừ, làm đi.");
    check("S6 an independent tab's acceptance sends zero commands", (await commandCount(context)) === commands0);
    check("S6 plan B stays pending after the other tab's acceptance", (await planById(context, planB.id)).status === "pending_approval");
    await tab2.close();

    // S7: another household member cannot use the owner's live token.
    // The live token is the one the planning reply of plan B carried.
    const live = replies[replies.length - 1];
    check("S7 the live reply carries a context token", Boolean(live?.context_token), `reply status=${live?.status}`);
    const member = await openSession(browser, "member", { width: 1280, height: 800 });
    const memberTry = await postPlan(member.context, { message: "Ừ, làm đi.", history: [], context: live.context, context_token: live.context_token });
    const memberBody = await memberTry.json();
    check("S7 another member's use of the owner's live token is rejected", JSON.stringify(memberBody).includes("CONTEXT_REJECTED"), `status=${memberTry.status()}`);
    check("S7 member attempt sends zero commands", (await commandCount(context)) === commands0);
    check("S7 member attempt leaves plan B pending", (await planById(context, planB.id)).status === "pending_approval");
    await member.context.close();

    // S8: the device becomes unreachable between planning and approval. The approval must report
    // the outcome truthfully; no step may be recorded as succeeded for the unreachable device.
    // The owner's live token still works for a read-only question, which must not touch plan B.
    const question = await postPlan(context, { message: "Hôm nay trời thế nào?", history: [], context: live.context, context_token: live.context_token });
    const questionBody = await question.json();
    check("S8 the owner's live token still accepts a read-only question", question.status() === 200 && !JSON.stringify(questionBody).includes("CONTEXT_STALE"), `status=${question.status()}`);
    check("S8 a read-only question leaves plan B pending", (await planById(context, planB.id)).status === "pending_approval");
    const setOffline = await setBehavior(context, AC, "offline");
    check("S8 simulated air conditioner set unreachable", setOffline === 204, `status=${setOffline}`);
    const before = await commandCount(context);
    const approveB = await context.request.post(`${api}/plans/${planB.id}/approve`, {
      headers: { Origin: origin, "Content-Type": "application/json" },
      data: { digest: digestOf(planB) },
    });
    check("S8 approval is answered", approveB.status() === 200, `status=${approveB.status()}`);
    // Approval alone runs nothing: the run is a separate, explicit step (POST .../execute).
    const runB = await context.request.post(`${api}/plans/${planB.id}/execute`, {
      headers: { Origin: origin, "Content-Type": "application/json" },
      data: {},
    });
    const ran = await runB.json();
    const issued = (await commandCount(context)) - before;
    log.push({ runStatus: runB.status(), planStatus: ran.status, stepResults: ran.results, blockedReason: ran.blocked_reason ?? null, issued });
    const airConditioner = (ran.steps ?? []).findIndex((step) => step.device_id === AC);
    const acResult = airConditioner >= 0 ? (ran.results ?? [])[airConditioner] : null;
    check("S8 the run is answered", runB.status() === 200, `status=${runB.status()}`);
    check("S8 the unreachable device is not reported as succeeded", acResult !== null && acResult.status !== "succeeded", `ac=${JSON.stringify(acResult)?.slice(0, 160)}`);
    check("S8 the plan is not reported as fully succeeded", ran.status !== "succeeded", `plan status=${ran.status}, commands issued=${issued}`);
    check("S8 a blocked run states its reason", ran.status !== "blocked" || Boolean(ran.blocked_reason), `reason=${ran.blocked_reason ?? "none"}`);
    check("S8 no command was sent for a run that was blocked", ran.status !== "blocked" || issued === 0, `commands issued=${issued}`);
    await page.screenshot({ path: `${OUT}/s8-after-offline-approval.png` });
    await setBehavior(context, AC, "normal");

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
