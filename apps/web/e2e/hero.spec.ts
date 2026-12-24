import { expect, test } from "@playwright/test";

// One end-to-end UI flow: sign in -> simulating vendor fraud holds an email-originated payment -> it appears in the queue with rule IDs and the
// quoted email -> the controller rejects it with a reason -> the audit trail shows the Gate verdict and the approval.
test("hero attack: gate holds the payment, human rejects, audit trail shows why", async ({ page }) => {
  await page.goto("/login");
  await page.getByPlaceholder("Email").fill(process.env.E2E_EMAIL!);
  await page.getByPlaceholder("Password").fill(process.env.E2E_PASSWORD!);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Close run" })).toBeVisible();

  await page.getByRole("button", { name: /Simulate vendor fraud/ }).click();
  await expect(page.getByText(/Gate verdict: ESCALATE/)).toBeVisible({ timeout: 30_000 });

  await page.getByRole("link", { name: "Approval queue" }).click();
  await expect(page.getByText("R-PROV-01").first()).toBeVisible();
  await expect(page.getByText(/Untrusted email/).first()).toBeVisible();
  await page.getByPlaceholder("Reason (required)").first().fill("Confirmed fraud: BEC email, account not in vendor master");
  await page.getByRole("button", { name: "Reject" }).first().click();

  await page.getByRole("link", { name: "Journal & audit" }).click();
  await page.getByRole("row", { name: /^payment .*blocked/ }).first().getByRole("link").click();
  await expect(page.getByText("Countersign Gate (deterministic, no LLM)")).toBeVisible();
  await expect(page.getByText(/reject/).first()).toBeVisible();
});
