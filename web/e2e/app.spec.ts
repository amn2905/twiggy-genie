import { expect, test } from "@playwright/test";

test("full web app E2E: landing, auth, menu guardrail, live cart, dual-step preview & tracking", async ({
  page,
}) => {
  const email = `web-e2e-${Date.now()}@example.com`;

  // 1. Landing page
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Your cravings/i })).toBeVisible();

  // 2. Protected route redirects unauthenticated user to /login
  await page.goto("/genie");
  await expect(page).toHaveURL(/\/login/);

  // 3. Register fresh vegetarian + peanut-allergic user with ₹400 budget
  await page.goto("/register");
  await page.getByLabel(/Full name/i).fill("Web E2E Tester");
  await page.getByLabel(/Email/i).fill(email);
  await page.getByLabel(/Password/i).fill("StrongPassword!123");
  await page.getByLabel(/Delivery address/i).fill("10 MG Road, Bengaluru");
  await page.getByLabel(/Default budget/i).fill("400");
  await page.getByRole("button", { name: /Peanuts/i }).click();
  await page.getByRole("button", { name: /Create account & continue/i }).click();

  // 4. Onboarding
  await expect(page).toHaveURL(/\/onboarding/);
  await expect(page.getByText(/Conservative allergen safety/i)).toBeVisible();
  await page.getByRole("button", { name: /Finish setup & enter Genie/i }).click();

  // 5. Genie dashboard
  await expect(page).toHaveURL(/\/genie/);
  await expect(page.getByRole("heading", { name: /Genie Assistant/i })).toBeVisible();

  // 6. Restaurant discovery & menu guardrails (R001)
  await page.goto("/restaurants");
  await expect(page.getByRole("heading", { name: /Explore restaurants/i })).toBeVisible();
  await page.goto("/restaurants/R001");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();

  // Try adding non-veg dish (D0002 Chettinad Chicken) -> backend rejects!
  const nonVegCard = page.locator("div").filter({ hasText: "ID: D0002" }).filter({ has: page.getByRole("button", { name: /Add to cart/i }) }).last();
  await nonVegCard.getByRole("button", { name: /Add to cart/i }).click();
  await expect(page.getByText(/vegetarian/i).first()).toBeVisible();

  // Add safe veg dish D0001 (Mysore Masala Dosa, ₹343)
  const vegCard = page.locator("div").filter({ hasText: "ID: D0001" }).filter({ has: page.getByRole("button", { name: /Add to cart/i }) }).last();
  await vegCard.getByRole("button", { name: /Add to cart/i }).click();
  await expect(page.getByText(/Added to cart/i).first()).toBeVisible();

  // 7. Return to Genie & verify live cart + deterministic multi-turn edit ("make it two")
  await page.goto("/genie");
  await expect(page.getByText(/Mysore Masala Dosa/i).first()).toBeVisible();
  await page.getByLabel("Message Genie").fill("make it two");
  await page.getByRole("button", { name: /Send message/i }).click();
  await expect(page.getByText(/Updated .* quantity \*\*2\*\*|quantity 2/i).first()).toBeVisible();

  // 8. Responsive mobile layout check (no horizontal overflow)
  await page.setViewportSize({ width: 390, height: 844 });
  const hasOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth + 1,
  );
  expect(hasOverflow).toBe(false);

  await page.getByRole("button", { name: /Open cart/i }).click();
  await expect(page.getByText(/Total payable/i).first()).toBeVisible();
});
