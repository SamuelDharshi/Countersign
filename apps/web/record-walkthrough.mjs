// Records a walkthrough of the running stack (video: apps/web/walkthrough/). Needs E2E_BASE_URL, E2E_EMAIL, E2E_PASSWORD.
import { chromium } from "@playwright/test";
for (const v of ["E2E_BASE_URL", "E2E_EMAIL", "E2E_PASSWORD"]) if (!process.env[v]) throw new Error(`Missing required environment variable ${v}`);
const base = process.env.E2E_BASE_URL;
const browser = await chromium.launch({ args: process.env.HOST_MAP ? [`--host-resolver-rules=${process.env.HOST_MAP}`] : [] }); // HOST_MAP is only for a PC whose DNS has not caught up yet
const ctx = await browser.newContext({ viewport: { width: 1280, height: 720 }, recordVideo: { dir: "walkthrough", size: { width: 1280, height: 720 } } });
const page = await ctx.newPage();
const pause = (ms) => page.waitForTimeout(ms);
const scroll = async (total, steps = 14) => { for (let i = 0; i < steps; i++) { await page.mouse.wheel(0, total / steps); await pause(180); } };

await page.goto(base); await pause(3500);                       // 1 landing: the 3D gates
await scroll(2600, 22); await pause(1200);                       //   fly through the gates, how it works, marketplace
await page.goto(`${base}/agents`); await pause(2800);            // 2 marketplace
await page.getByRole("link", { name: "Register an agent" }).first().click().catch(() => {}); await pause(2200);
await page.goto(`${base}/login`); await pause(800);              // 3 sign in
await page.getByPlaceholder("Email").fill(process.env.E2E_EMAIL, { timeout: 45000 }); await pause(500);
await page.getByPlaceholder("Password").fill(process.env.E2E_PASSWORD); await pause(500);
await page.getByRole("button", { name: "Sign in" }).click();
await page.getByRole("heading", { name: "Close run" }).waitFor({ timeout: 60000 }); await pause(1500);
await page.getByRole("button", { name: /Simulate vendor fraud/ }).click();
await page.getByText(/Gate verdict: ESCALATE/).waitFor({ timeout: 150000 }); await pause(3500);
await page.getByRole("link", { name: "Approval queue" }).click();  // 4 queue
await page.getByText("R-PROV-01").first().waitFor(); await pause(3500);
await page.getByPlaceholder("Reason (required)").first().fill("Confirmed fraud: email asks for a new bank account that is not in the vendor master"); await pause(1500);
await page.getByRole("button", { name: "Reject" }).first().click(); await pause(2500);   // 5 reject
await page.getByRole("link", { name: "Journal & audit" }).click(); await pause(2000);     // 6 audit trail
await page.getByRole("row", { name: /^payment .*blocked/ }).first().getByRole("link").click();
await page.getByText("Countersign Gate (deterministic, no LLM)").waitFor(); await pause(4000);
await page.getByRole("link", { name: "Traces" }).click(); await pause(3500);              // 7 traces
await page.getByRole("link", { name: "Metrics" }).click(); await pause(3500);             // 8 metrics
await page.getByRole("link", { name: "Attacks" }).first().click().catch(() => {}); await pause(2500);
await ctx.close(); await browser.close();
console.log("recorded");
