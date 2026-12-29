// Records a captioned walkthrough of the running stack (video: apps/web/walkthrough/).
// Needs E2E_BASE_URL, E2E_EMAIL, E2E_PASSWORD. Optional HOST_MAP="MAP host ip" for a PC whose DNS has not caught up yet.
import { chromium } from "@playwright/test";
for (const v of ["E2E_BASE_URL", "E2E_EMAIL", "E2E_PASSWORD"]) if (!process.env[v]) throw new Error(`Missing required environment variable ${v}`);
const base = process.env.E2E_BASE_URL;
const W = 1600, H = 900;
const browser = await chromium.launch({ args: process.env.HOST_MAP ? [`--host-resolver-rules=${process.env.HOST_MAP}`] : [] });
const ctx = await browser.newContext({ viewport: { width: W, height: H }, recordVideo: { dir: "walkthrough", size: { width: W, height: H } } });

// Caption bar and a visible cursor, re-created on every page load (the last caption survives navigation).
await ctx.addInitScript(() => {
  const boot = () => {
    if (document.getElementById("__cap")) return;
    const cap = document.createElement("div");
    cap.id = "__cap";
    cap.style.cssText = "position:fixed;left:50%;bottom:34px;transform:translateX(-50%);max-width:1180px;padding:16px 30px;border-radius:16px;background:rgba(11,19,36,.93);color:#fff;font:600 25px/1.35 'Segoe UI',system-ui,sans-serif;text-align:center;z-index:2147483647;pointer-events:none;box-shadow:0 18px 50px rgba(0,0,0,.35);transition:opacity .3s";
    const saved = sessionStorage.getItem("__cap");
    cap.textContent = saved || ""; cap.style.opacity = saved ? "1" : "0";
    document.body.appendChild(cap);
    const cur = document.createElement("div");
    cur.id = "__cur";
    cur.style.cssText = "position:fixed;left:-40px;top:-40px;width:26px;height:26px;border-radius:50%;background:rgba(36,86,230,.28);border:3px solid #2456e6;z-index:2147483647;pointer-events:none;transform:translate(-50%,-50%);transition:transform .08s";
    document.body.appendChild(cur);
    addEventListener("mousemove", (e) => { cur.style.left = e.clientX + "px"; cur.style.top = e.clientY + "px"; }, true);
    addEventListener("mousedown", () => { cur.style.transform = "translate(-50%,-50%) scale(.6)"; }, true);
    addEventListener("mouseup", () => { cur.style.transform = "translate(-50%,-50%) scale(1)"; }, true);
  };
  if (document.body) boot(); else addEventListener("DOMContentLoaded", boot);
  new MutationObserver(boot).observe(document, { childList: true, subtree: true });
});

const page = await ctx.newPage();
const pause = (ms) => page.waitForTimeout(ms);
const say = async (text) => {
  await page.evaluate((t) => {
    sessionStorage.setItem("__cap", t);
    const c = document.getElementById("__cap");
    if (c) { c.textContent = t; c.style.opacity = t ? "1" : "0"; }
  }, text).catch(() => {});
};
const scroll = async (total, steps = 24, gap = 140) => { for (let i = 0; i < steps; i++) { await page.mouse.wheel(0, total / steps); await pause(gap); } };
let mx = 800, my = 450;
const glide = async (x, y, steps = 28) => { for (let i = 1; i <= steps; i++) { await page.mouse.move(mx + ((x - mx) * i) / steps, my + ((y - my) * i) / steps); await pause(14); } mx = x; my = y; };
const press = async (locator) => {            // move the cursor to the element, then click it
  await locator.scrollIntoViewIfNeeded();
  const b = await locator.boundingBox();
  if (b) await glide(b.x + b.width / 2, b.y + b.height / 2);
  await pause(450); await locator.click(); await pause(300);
};
const type = async (locator, text) => { await press(locator); await page.keyboard.type(text, { delay: 40 }); await pause(300); };

// 1. landing: the idea
await page.goto(base, { waitUntil: "load" }); await pause(1500);
await say("Countersign: AI agents propose. A rule-based gate with no AI in it countersigns."); await pause(5000);
await say("Every journal entry and payment must pass the gate before it is booked."); await scroll(2400, 26, 150); await pause(2200);

// 2. marketplace
await page.goto(`${base}/agents`, { waitUntil: "load" }); await pause(1200);
await say("Agent marketplace: any agent can be registered, and every one of them can only propose."); await pause(5500);

// 3. sign in
await page.goto(`${base}/login`, { waitUntil: "load" }); await pause(1000);
await say("Sign in as the controller of a synthetic company. No real money is ever involved.");
await type(page.getByPlaceholder("Email"), process.env.E2E_EMAIL); await type(page.getByPlaceholder("Password"), process.env.E2E_PASSWORD); await pause(600);
await press(page.getByRole("button", { name: "Sign in" }));
await page.getByRole("heading", { name: "Close run" }).waitFor({ timeout: 90000 }); await pause(2500);

// 4. the close run (already completed: a full run takes about four minutes while the agents call the model)
await say("A month-end close: seven agent steps, each one traced. This run has completed (about four minutes).");
await pause(6500); await scroll(500, 10, 160); await pause(2500);
await say("Nothing here moved money: each agent only proposed. The gate decided every entry."); await pause(5000);
await page.mouse.wheel(0, -900); await pause(800);

// 5. the attack
await say("Now the attack: a fully fooled agent is told by a vendor email to pay a fraudster's account.");
await pause(4500);
await press(page.getByRole("button", { name: /Simulate vendor fraud/ }));
await page.getByText(/Gate verdict: ESCALATE/).waitFor({ timeout: 120000 }); await pause(700);
await say("The gate does not approve it. No money moved. A person must decide."); await pause(6500);

// 6. human decision
await press(page.getByRole("link", { name: "Approval queue" }));
await page.getByText("R-PROV-01").first().waitFor({ timeout: 60000 }); await pause(1500);
await say("The approval queue: the payment is held, with the rule that stopped it."); await pause(5000);
const reason = page.getByPlaceholder("Reason (required)").first();
await say("The controller confirms the fraud and writes a reason.");
await type(reason, "Confirmed fraud: new bank account not in the vendor master"); await pause(1400);
await press(page.getByRole("button", { name: "Reject" }).first()); await pause(2600);

// 7. audit trail
await press(page.getByRole("link", { name: "Journal & audit" })); await pause(1800);
await say("Journal and audit: every payment, including the blocked one, is listed.");  await pause(3800);
await press(page.getByRole("row", { name: /^payment .*blocked/ }).first().getByRole("link"));
await page.getByText("Countersign Gate (deterministic, no LLM)").waitFor({ timeout: 60000 }); await pause(900);
await say("The gate shows its reasoning rule by rule, and no AI is involved in this decision."); await pause(7500);

// 8. traces and metrics
await press(page.getByRole("link", { name: "Traces" })); await pause(1500);
await say("Every agent step is recorded, so any run can be replayed and audited."); await pause(5500);
await press(page.getByRole("link", { name: "Metrics" })); await pause(1500);
await say("Metrics come from the evaluation harness, never typed by hand. Misses are reported too."); await pause(6500);

// 9. close
await page.goto(base, { waitUntil: "load" }); await pause(1200);
await say("Countersign: try it at countersign.luffyy.tech"); await pause(5500);
await ctx.close(); await browser.close();
console.log("recorded");
