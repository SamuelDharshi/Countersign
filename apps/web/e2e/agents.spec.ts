import { expect, test } from "@playwright/test";

// Marketplace is public; registering an agent needs a signed-in user. The new card must appear in the marketplace.
test("browse the marketplace, register an agent, see its card", async ({ page }) => {
  const name = `E2E Agent ${Date.now()}`;
  await page.goto("/agents");
  for (const built of ["Reconciler", "Accruals", "Variance", "Auditor"]) await expect(page.getByRole("heading", { name: built })).toBeVisible();

  await page.goto("/login");
  await page.getByPlaceholder("Email").fill(process.env.E2E_EMAIL!);
  await page.getByPlaceholder("Password").fill(process.env.E2E_PASSWORD!);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/close$/);

  await page.goto("/agents/register");
  await page.locator("input").first().fill(name);
  await page.locator("textarea").fill("Checks tax codes on invoices.");
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByRole("button", { name: "journal entry" }).click();
  await page.getByRole("button", { name: "invoices_in_period" }).click();
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByRole("button", { name: "Register", exact: true }).click();
  await expect(page.getByText(`${name} is registered`)).toBeVisible();

  await page.getByRole("link", { name: "See it in the marketplace" }).click();
  await expect(page.getByRole("heading", { name })).toBeVisible();
});
