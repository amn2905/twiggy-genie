import { expect, test } from "@playwright/test";

test("full web app E2E against isolated eval stack", async ({ page }) => {
  const email = `pw-e2e-${Date.now()}@example.com`;
  const forbiddenRequests: string[] = [];

  page.on("request", (req) => {
    const url = req.url();
    if (url.includes(":8001") || url.includes(":8101") || url.includes("/api/checkout/place-order")) {
      forbiddenRequests.push(url);
    }
  });

  // 1. Landing page
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Your cravings/i })).toBeVisible();

  // 2. Protected route redirects unauthenticated user to /login
  await page.goto("/genie");
  await expect(page).toHaveURL(/\/login/);

  // 3. Register fresh veg + peanut-allergic user with ₹400 budget
  await page.goto("/register");
  await page.getByLabel(/Full name/i).fill("Playwright E2E User");
  await page.getByLabel(/Email/i).fill(email);
  await page.getByLabel(/^Password$/i).fill("StrongPassword!123");
  await page.getByLabel(/Delivery address/i).fill("10 MG Road, Bengaluru");
  await page.getByLabel(/Default budget/i).fill("400");
  await page.getByRole("button", { name: /Peanuts/i }).click();
  await page.getByRole("button", { name: /Create account & continue/i }).click();

  // 4. Onboarding
  await expect(page).toHaveURL(/\/onboarding/);
  await expect(page.getByText(/Conservative allergen safety/i)).toBeVisible();
  await page.getByRole("button", { name: /Finish setup & enter Genie/i }).click();
  await expect(page).toHaveURL(/\/genie/);

  // 5. Logout & login again (verifies real revocation + login flow)
  await page.getByRole("button", { name: /Sign out/i }).click();
  await expect(page).toHaveURL(/\/login/);
  await page.getByLabel(/Email/i).fill(email);
  await page.getByLabel(/^Password$/i).fill("StrongPassword!123");
  await page.getByRole("button", { name: /^Sign in$/i }).click();
  await expect(page).toHaveURL(/\/genie/);
  await expect(page.getByRole("heading", { name: /Genie Assistant/i })).toBeVisible();

  // 6. Restaurant discovery & server-side city filter
  await page.goto("/restaurants");
  await expect(page.getByRole("heading", { name: /Explore restaurants/i })).toBeVisible();
  await page.getByLabel("Filter by city").selectOption("Bengaluru");
  await expect(page.locator('a[href^="/restaurants/"]').filter({ hasText: "Bengaluru" }).first()).toBeVisible();

  // 7. Restaurant menu (R001): non-veg rejected, safe veg added
  await page.goto("/restaurants/R001");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();

  const nonVegCard = page
    .locator("div")
    .filter({ hasText: "ID: D0002" })
    .filter({ has: page.getByRole("button", { name: /Add to cart/i }) })
    .last();
  await nonVegCard.getByRole("button", { name: /Add to cart/i }).click();
  await expect(page.getByText(/nonveg/i).first()).toBeVisible();

  const vegCard = page
    .locator("div")
    .filter({ hasText: "ID: D0001" })
    .filter({ has: page.getByRole("button", { name: /Add to cart/i }) })
    .last();
  await vegCard.getByRole("button", { name: /Add to cart/i }).click();
  await expect(page.getByText(/Added to cart/i).first()).toBeVisible();

  // 8. Genie live cart + SSE streaming + tool execution trace ("make it two")
  await page.goto("/genie");
  await expect(page.getByText(/Mysore Masala Dosa/i).first()).toBeVisible();
  await page.getByLabel("Message Genie").fill("make it two");
  await page.getByRole("button", { name: /Send message/i }).click();
  await expect(page.getByText(/update_cart_item/i).first()).toBeVisible();
  await expect(page.getByText(/₹721/).first()).toBeVisible();
  await expect(page.getByText(/Exceeds your saved budget/i).first()).toBeVisible();

  // 9. Orders, Profile, and Settings pages
  await page.goto("/orders");
  await expect(page.getByRole("heading", { name: /Your orders/i })).toBeVisible();
  await page.goto("/profile");
  await expect(page.getByRole("heading", { name: /Profile & dietary safety/i })).toBeVisible();
  await page.getByLabel(/Phone/i).fill("+919900000111");
  await page.getByRole("button", { name: /Save changes/i }).click();
  await expect(page.getByText(/Profile updated/i).first()).toBeVisible();

  await page.goto("/settings");
  await expect(page.getByRole("heading", { name: /Settings/i })).toBeVisible();
  await expect(page.getByText(/External MCP client tokens/i)).toBeVisible();

  // 10. Responsive mobile viewport check (390x844) on /genie
  await page.goto("/genie");
  await page.setViewportSize({ width: 390, height: 844 });
  const hasOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth + 1,
  );
  expect(hasOverflow).toBe(false);
  await page.getByRole("button", { name: /Open cart/i }).click();
  await expect(page.getByRole("button", { name: /Close cart/i })).toBeVisible();
  await expect(page.getByText(/Total payable/i).last()).toBeVisible();

  // 11. Zero direct browser requests to MCP or checkout/place-order
  expect(forbiddenRequests).toEqual([]);
});
