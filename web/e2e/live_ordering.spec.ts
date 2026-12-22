import { expect, test } from "@playwright/test";

test("live Groq LLM browser ordering with dual approvals against isolated eval stack", async ({
  page,
}) => {
  test.setTimeout(180_000);
  const email = `pw-live-${Date.now()}@example.com`;
  const forbiddenRequests: string[] = [];

  page.on("request", (req) => {
    const url = req.url();
    if (
      url.includes(":8001") ||
      url.includes(":8101") ||
      url.includes("/api/checkout/place-order")
    ) {
      forbiddenRequests.push(url);
    }
  });

  // 1. Register fresh veg + peanut-allergic user with ₹400 default budget (isolated eval stack only!)
  await page.goto("/register");
  expect(page.url()).toContain(":5174");
  await page.getByLabel(/Full name/i).fill("Playwright Live Ordering");
  await page.getByLabel(/Email/i).fill(email);
  await page.getByLabel(/^Password$/i).fill("StrongPassword!123");
  await page.getByLabel(/Delivery address/i).fill("10 MG Road, Bengaluru");
  await page.getByLabel(/Default budget/i).fill("400");
  await page.getByRole("button", { name: /Peanuts/i }).click();
  await page.getByRole("button", { name: /Create account & continue/i }).click();

  // 2. Complete onboarding -> enter Genie
  await expect(page).toHaveURL(/\/onboarding/);
  await page.getByRole("button", { name: /Finish setup & enter Genie/i }).click();
  await expect(page).toHaveURL(/\/genie/);
  await expect(page.getByRole("heading", { name: /Genie Assistant/i })).toBeVisible();

  // 3. Natural-language food request handled by live Groq LLM + real MCP tools
  const input = page.getByLabel("Message Genie");
  const sendBtn = page.getByRole("button", { name: /Send message/i });
  await input.fill(
    "Show me the menu for Chaat Hub 1 (R001) and add Mysore Masala Dosa (D0001) to my cart.",
  );
  await sendBtn.click();

  // Observe real MCP tool traces and live cart update
  await expect(page.getByText(/get_menu/i).first()).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText(/add_to_cart/i).first()).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText(/Mysore Masala Dosa/i).first()).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/₹378/).first()).toBeVisible({ timeout: 30_000 });

  // Wait for streaming turn to finish before sending next message
  await expect(input).toBeEnabled({ timeout: 60_000 });

  // 4. Multi-turn quantity modification: 2x (₹721, exceeds ₹400 budget)
  await input.fill("make it two");
  await sendBtn.click();
  await expect(page.getByText(/update_cart_item/i).first()).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText(/₹721/).first()).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText(/Exceeds your saved budget/i).first()).toBeVisible({
    timeout: 20_000,
  });
  await expect(input).toBeEnabled({ timeout: 20_000 });

  // 5. Increase to 7x (₹2,436: exceeds BOTH ₹400 budget AND ₹2,000 high-value threshold)
  await input.fill("make it seven");
  await sendBtn.click();
  await expect(page.getByText(/₹2,436/).first()).toBeVisible({ timeout: 20_000 });
  await expect(input).toBeEnabled({ timeout: 20_000 });

  // 6. Ask live LLM to generate order preview via real MCP preview_order tool
  await input.fill("Please call preview_order for my cart now.");
  await sendBtn.click();

  const previewSection = page.getByRole("region", {
    name: /Order preview and confirmation/i,
  });
  await expect(previewSection).toBeVisible({ timeout: 60_000 });
  await expect(previewSection.getByText(/₹2,436/).first()).toBeVisible();
  await expect(
    previewSection.getByText(/1\. One-time budget override approval/i),
  ).toBeVisible();
  await expect(
    previewSection.getByText(/2\. High-value order/i),
  ).toBeVisible();

  // Final Confirm button must NOT be available yet!
  await expect(
    previewSection.getByRole("button", { name: /Confirm and place order/i }),
  ).toHaveCount(0);

  // 7. Complete independent approval #1: budget override
  await expect(input).toBeEnabled({ timeout: 60_000 });
  await previewSection
    .getByRole("button", { name: /Approve budget override/i })
    .click();

  // Still cannot confirm until independent high-value approval #2 is completed!
  await expect(
    previewSection.getByRole("button", { name: /Approve high-value order/i }),
  ).toBeVisible({ timeout: 30_000 });
  await expect(
    previewSection.getByRole("button", { name: /Confirm and place order/i }),
  ).toHaveCount(0);

  // 8. Complete independent approval #2: high-value (>₹2,000) confirmation
  await expect(input).toBeEnabled({ timeout: 30_000 });
  await previewSection
    .getByRole("button", { name: /Approve high-value order/i })
    .click();

  const confirmBtn = previewSection.getByRole("button", {
    name: /Confirm and place order/i,
  });
  await expect(confirmBtn).toBeVisible({ timeout: 30_000 });

  // 9. Explicit final confirmation through the UI
  await expect(input).toBeEnabled({ timeout: 30_000 });
  await confirmBtn.click();

  const orderNumLocator = page.getByText(/TWG-\d{8}-[A-F0-9]+/).first();
  await expect(orderNumLocator).toBeVisible({ timeout: 30_000 });
  const orderText = (await orderNumLocator.innerText()).trim();
  const match = orderText.match(/TWG-\d{8}-[A-F0-9]+/);
  expect(match).not.toBeNull();
  const orderNumber = match![0];

  // 10. Navigate to /orders and verify real order details display
  await page.goto("/orders");
  await expect(page.getByRole("heading", { name: /Your orders/i })).toBeVisible();
  await expect(page.getByText(orderNumber).first()).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/₹2,436/).first()).toBeVisible();

  // Emit structured markers for post-run SQL verification & cleanup
  console.log(`LIVE_E2E_EMAIL=${email}`);
  console.log(`LIVE_E2E_ORDER_NUMBER=${orderNumber}`);

  // 11. Enforce architectural boundary: browser never calls MCP or direct place-order
  expect(forbiddenRequests).toEqual([]);
});
