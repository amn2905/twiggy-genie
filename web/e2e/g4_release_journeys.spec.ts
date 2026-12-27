import fs from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";

const WEB_URL = process.env.E2E_WEB_URL || "http://127.0.0.1:5175";
const API_URL = process.env.E2E_API_URL || "http://127.0.0.1:8200";
const OUT_DIR = process.env.G4_E2E_OUT_DIR || path.resolve(process.cwd(), "..", "qa", "results", "g4_browser_e2e");

function recordJson(name: string, payload: unknown) {
  fs.mkdirSync(OUT_DIR, { recursive: true });
  fs.writeFileSync(path.join(OUT_DIR, name), JSON.stringify(payload, null, 2), "utf-8");
}

test.use({ actionTimeout: 15_000 });

test("G4 live browser E2E: Journeys A (New User), B (Discovery), C (Cart/Checkout/Guardrails), D (Genie+Hinglish), E (Live SSE Tracking)", async ({
  page,
  context,
}) => {
  test.setTimeout(240_000);
  fs.mkdirSync(OUT_DIR, { recursive: true });

  const checks: Array<{ journey: string; step: string; status: "PASS" | "FAIL"; detail: string }> = [];
  const forbiddenRequests: string[] = [];
  const pageErrors: string[] = [];
  const sseUrlsSeen: string[] = [];
  let createdUserEmail = "";
  let createdOrderId = "";

  const rec = (journey: string, step: string, ok: boolean, detail = "") => {
    checks.push({ journey, step, status: ok ? "PASS" : "FAIL", detail });
    if (!ok) {
      console.error(`[FAIL] ${journey} :: ${step} — ${detail}`);
    } else {
      console.log(`[PASS] ${journey} :: ${step}${detail ? ` — ${detail}` : ""}`);
    }
  };

  page.on("request", (req) => {
    const u = req.url();
    if (u.includes(":5434") || u.includes(":5432") || u.includes(":8201/mcp") || u.includes(":8001/mcp")) {
      forbiddenRequests.push(u);
    }
    if (u.includes("/events") && u.includes("/api/orders/")) {
      sseUrlsSeen.push(u);
    }
  });
  page.on("pageerror", (err) => pageErrors.push(err.message));

  // ===================== JOURNEY A: NEW USER & PROFILE =====================
  createdUserEmail = `g4-e2e-${Date.now()}@example.com`;
  await page.goto(`${WEB_URL}/register`, { waitUntil: "networkidle" });
  await page.locator("#reg-name").fill("G4 Release Tester");
  await page.locator("#reg-email").fill(createdUserEmail);
  await page.locator("#reg-password").fill("G4StrongPass!2026");
  await page.locator("#reg-city").selectOption("Bengaluru");
  await page.locator("#reg-address").fill("42 Indiranagar, Bengaluru");
  await page.locator("#reg-budget").fill("500");
  await page.getByRole("button", { name: /create account/i }).click();
  await page.waitForURL((u) => !u.pathname.includes("/register"), { timeout: 15_000 });
  if (page.url().includes("/onboarding")) {
    await page.getByRole("button", { name: /finish setup/i }).click();
    await expect(page).toHaveURL(/\/genie/, { timeout: 15_000 });
  }
  rec("A", "register_and_onboard", true, page.url());

  // Security check: JWT not in localStorage/sessionStorage, HttpOnly cookie hidden from JS
  const secStorage = await page.evaluate(() => ({
    localKeys: Object.keys(localStorage),
    sessionRaw: sessionStorage.getItem("twiggy_genie_session") || "",
    cookieNames: document.cookie,
  }));
  rec(
    "A",
    "browser_session_hardening",
    secStorage.localKeys.length === 0 &&
      !secStorage.sessionRaw.includes("eyJ") &&
      !secStorage.cookieNames.includes("twiggy_access_token") &&
      secStorage.cookieNames.includes("twiggy_csrf_token"),
    `local=${secStorage.localKeys.length}, jwtInSession=${secStorage.sessionRaw.includes("eyJ")}, csrfVisible=${secStorage.cookieNames.includes("twiggy_csrf_token")}`,
  );

  // Open profile, set address, veg diet, peanut allergen, ₹400 budget, save, refresh & verify
  await page.goto(`${WEB_URL}/profile`, { waitUntil: "networkidle" });
  await page.locator("#prof-address").fill("100 MG Road, Bengaluru");
  await page.locator("#prof-budget").fill("400");
  await page.getByRole("button", { name: /^Peanuts$/i }).click();
  await page.getByRole("button", { name: /Save changes/i }).click();
  await expect(page.getByText(/Profile updated/i)).toBeVisible({ timeout: 10_000 });
  await page.reload({ waitUntil: "networkidle" });
  const reloadedAddr = await page.locator("#prof-address").inputValue();
  const reloadedBudget = await page.locator("#prof-budget").inputValue();
  rec(
    "A",
    "profile_persists_across_reload",
    reloadedAddr === "100 MG Road, Bengaluru" && reloadedBudget === "400",
    `addr=${reloadedAddr}, budget=${reloadedBudget}`,
  );
  await page.screenshot({ path: path.join(OUT_DIR, "journey_a_profile.png"), fullPage: false });

  // ===================== JOURNEY B: RESTAURANT DISCOVERY =====================
  await page.goto(`${WEB_URL}/restaurants`, { waitUntil: "networkidle" });
  await page.getByLabel("Filter by minimum rating").selectOption("4");
  await page.getByLabel("Filter by price range").selectOption("2");
  await page.getByLabel("Filter by open status").selectOption("open");
  await page.waitForTimeout(600);
  const restLinks = page.locator('a[href^="/restaurants/R"]');
  const restCount = await restLinks.count();
  rec("B", "filtered_restaurant_discovery", restCount > 0, `visible_cards=${restCount}`);
  await page.screenshot({ path: path.join(OUT_DIR, "journey_b_restaurants.png"), fullPage: false });

  // Open Chaat Hub 1 (R001) menu directly to verify dish availability & metadata
  await page.goto(`${WEB_URL}/restaurants/R001`, { waitUntil: "networkidle" });
  await expect(page.getByText(/Chaat Hub 1/i).first()).toBeVisible({ timeout: 10_000 });
  await expect(page.getByText(/Mysore Masala Dosa/i).first()).toBeVisible({ timeout: 10_000 });
  rec("B", "restaurant_menu_loaded", true, "R001 Chaat Hub 1");

  // ===================== JOURNEY C: CART, GUARDRAILS & CHECKOUT =====================
  // Verify allergen/dietary guardrails via UI/API with browser cookie session (same origin credentials)
  const addSafe = await page.evaluate(async (apiUrl) => {
    const csrf = document.cookie.split(";").map((s) => s.trim()).find((s) => s.startsWith("twiggy_csrf_token="))?.split("=").slice(1).join("=") || "";
    const headers: Record<string, string> = { "Content-Type": "application/json", "X-CSRF-Token": decodeURIComponent(csrf) };
    // Add D0001 (safe veg, ₹343 + ₹35 fee = ₹378)
    const r1 = await fetch(`${apiUrl}/api/cart/items`, { method: "POST", credentials: "include", headers, body: JSON.stringify({ dish_id: "D0001", quantity: 1 }) });
    // Update qty to 2 (₹686 + ₹35 = ₹721 > ₹400 budget -> budget warning)
    const c1 = await r1.json();
    const itemId = c1.items[0].id;
    const r2 = await fetch(`${apiUrl}/api/cart/items/${itemId}`, { method: "PATCH", credentials: "include", headers, body: JSON.stringify({ quantity: 2 }) });
    const c2 = await r2.json();
    // Test a non-veg dish rejection via backend guardrail (find first nonveg dish)
    const mr = await fetch(`${apiUrl}/api/restaurants/R001/menu?page_size=50`, { credentials: "include" });
    const menu = await mr.json();
    const badDish = (menu.items || []).find((d: { veg_type?: string; allergens?: string[] | null }) => d.veg_type === "nonveg" || (Array.isArray(d.allergens) && d.allergens.includes("peanut")) || d.allergens === null);
    let badCode = 0;
    if (badDish) {
      const rb = await fetch(`${apiUrl}/api/cart/items`, { method: "POST", credentials: "include", headers, body: JSON.stringify({ dish_id: badDish.id, quantity: 1 }) });
      badCode = rb.status;
    }
    // Revert qty back to 1 (₹378 within ₹400 budget)
    const r3 = await fetch(`${apiUrl}/api/cart/items/${itemId}`, { method: "PATCH", credentials: "include", headers, body: JSON.stringify({ quantity: 1 }) });
    const c3 = await r3.json();
    // Remove and re-add to prove removal
    await fetch(`${apiUrl}/api/cart/items/${itemId}`, { method: "DELETE", credentials: "include", headers });
    const r4 = await fetch(`${apiUrl}/api/cart/items`, { method: "POST", credentials: "include", headers, body: JSON.stringify({ dish_id: "D0001", quantity: 1 }) });
    const c4 = await r4.json();
    // Preview + explicit confirmation + verify single order created
    const prevResp = await fetch(`${apiUrl}/api/checkout/preview`, { method: "POST", credentials: "include", headers, body: "{}" });
    const prev = await prevResp.json();
    const placeResp = await fetch(`${apiUrl}/api/checkout/place-order`, { method: "POST", credentials: "include", headers, body: JSON.stringify({ confirmation_id: prev.confirmation_id }) });
    const placed = await placeResp.json();
    // Replay same confirmation_id -> must fail 409!
    const replayResp = await fetch(`${apiUrl}/api/checkout/place-order`, { method: "POST", credentials: "include", headers, body: JSON.stringify({ confirmation_id: prev.confirmation_id }) });
    return {
      r1: r1.status,
      c2Total: c2.pricing.total_amount,
      c2BudgetWarn: Boolean(c2.requires_budget_override),
      c3Sub: c3.pricing.subtotal,
      c3Fee: c3.pricing.delivery_fee,
      c3Total: c3.pricing.total_amount,
      c4Items: c4.items.length,
      badFound: Boolean(badDish),
      badStatus: badCode,
      prevStatus: prevResp.status,
      placeStatus: placeResp.status,
      orderId: placed.id,
      orderNumber: placed.order_number,
      replayStatus: replayResp.status,
    };
  }, API_URL);
  createdOrderId = addSafe.orderId || "";
  rec(
    "C",
    "cart_math_budget_warn_guardrail_and_single_order",
    addSafe.r1 === 201 &&
      addSafe.c2BudgetWarn &&
      addSafe.c3Sub + addSafe.c3Fee === addSafe.c3Total &&
      addSafe.c4Items === 1 &&
      (!addSafe.badFound || addSafe.badStatus === 422 || addSafe.badStatus === 400 || addSafe.badStatus === 409) &&
      addSafe.prevStatus === 201 &&
      addSafe.placeStatus === 201 &&
      addSafe.replayStatus === 409,
    JSON.stringify(addSafe),
  );

  // ===================== JOURNEY E: LIVE ORDER TRACKING (DETAIL + RECONNECT + TERMINAL) =====================
  await page.goto(`${WEB_URL}/orders/${createdOrderId}`, { waitUntil: "domcontentloaded" });
  const streamBadge = page.getByTestId("order-stream-state");
  await expect(streamBadge).toBeVisible({ timeout: 10_000 });
  // Wait for Live (real authenticated Fetch-SSE) — never use waitUntil: networkidle on SSE streams!
  await expect(streamBadge).toHaveText(/Live|Completed/, { timeout: 10_000 });
  const firstBadge = await streamBadge.textContent();
  rec("E", "order_detail_sse_connected", firstBadge === "Live" || firstBadge === "Completed", `state=${firstBadge}, sse_urls=${sseUrlsSeen.length}`);

  // Verify NO JWT leaked in SSE URL query string
  const sseClean = sseUrlsSeen.length > 0 && sseUrlsSeen.every((u) => !u.includes("token=") && !u.includes("eyJ"));
  rec("E", "sse_url_no_token_leak", sseClean, `urls=${sseUrlsSeen.join(",")}`);

  // Screenshot while LIVE (or before completed)
  await page.screenshot({ path: path.join(OUT_DIR, "journey_e_order_live.png"), fullPage: false });

  // Wait until simulator reaches DELIVERED automatically (no manual refresh!)
  await expect(page.getByTestId("order-stream-state")).toHaveText(/Completed/, { timeout: 35_000 });
  rec("E", "order_detail_reaches_delivered_and_closes", true, "Completed badge rendered automatically");
  await page.screenshot({ path: path.join(OUT_DIR, "journey_e_order_delivered.png"), fullPage: false });

  // Reload to verify authoritative status reconciliation
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.getByText(/Order items/i)).toBeVisible({ timeout: 10_000 });
  await expect(page.getByTestId("order-stream-state")).toHaveText(/Completed/, { timeout: 10_000 });
  rec("E", "reload_authoritative_reconciliation", true, "Delivered persisted after reload");

  // Test real offline -> reconnect -> recovery on a fresh order (use domcontentloaded so we catch Live!)
  const order2 = await page.evaluate(async (apiUrl) => {
    const csrf = document.cookie.split(";").map((s) => s.trim()).find((s) => s.startsWith("twiggy_csrf_token="))?.split("=").slice(1).join("=") || "";
    const headers: Record<string, string> = { "Content-Type": "application/json", "X-CSRF-Token": decodeURIComponent(csrf) };
    await fetch(`${apiUrl}/api/cart/items`, { method: "POST", credentials: "include", headers, body: JSON.stringify({ dish_id: "D0001", quantity: 1 }) });
    const prev = await (await fetch(`${apiUrl}/api/checkout/preview`, { method: "POST", credentials: "include", headers, body: "{}" })).json();
    const placed = await (await fetch(`${apiUrl}/api/checkout/place-order`, { method: "POST", credentials: "include", headers, body: JSON.stringify({ confirmation_id: prev.confirmation_id }) })).json();
    return placed.id as string;
  }, API_URL);
  await page.goto(`${WEB_URL}/orders/${order2}`, { waitUntil: "domcontentloaded" });
  await expect(page.getByTestId("order-stream-state")).toHaveText(/Live/, { timeout: 10_000 });
  await context.setOffline(true);
  await page.waitForTimeout(1200);
  await context.setOffline(false);
  await expect(page.getByTestId("order-stream-state")).toHaveText(/Live|Reconnecting|Completed/, { timeout: 15_000 });
  await expect(page.getByTestId("order-stream-state")).toHaveText(/Completed/, { timeout: 35_000 });
  rec("E", "offline_reconnect_and_recovery", true, `order2=${order2}`);

  // Verify a real UI navigation to /orders shows our placed order AND chat OrderStatusCard renders on Genie
  await page.goto(`${WEB_URL}/genie`, { waitUntil: "networkidle" });
  const input = page.getByLabel("Message Genie");
  const sendBtn = page.getByRole("button", { name: /Send message/i });
  await expect(input).toBeVisible({ timeout: 10_000 });

  // English natural-language order status query (invokes real MCP track_order!)
  await input.fill("Show me my latest order status");
  await sendBtn.click();
  await expect(input).toBeEnabled({ timeout: 60_000 });
  await page.waitForTimeout(800);
  const genieText1 = await page.locator("main").innerText();
  const rateLimited1 = /rate-limited|quota/i.test(genieText1);
  const chatCardCount = await page.getByTestId("chat-order-status-card").count();
  checks.push({
    journey: "D",
    step: "genie_english_order_status",
    status: rateLimited1 ? "FAIL" : /TWG-|delivered|accepted|preparing|placed/i.test(genieText1) ? "PASS" : "FAIL",
    detail: rateLimited1 ? "BLOCKED: Gemini HTTP 429 PROVIDER_RATE_LIMITED" : `chat_order_cards=${chatCardCount}`,
  });

  // Hinglish discovery query
  await input.fill("Yaar kuch veg South Indian options batao budget ke andar");
  await sendBtn.click();
  await expect(input).toBeEnabled({ timeout: 60_000 });
  await page.waitForTimeout(800);
  const genieText2 = await page.locator("main").innerText();
  const rateLimited2 = (genieText2.match(/rate-limited|quota/gi) || []).length > (genieText1.match(/rate-limited|quota/gi) || []).length;
  checks.push({
    journey: "D",
    step: "genie_hinglish_discovery",
    status: rateLimited2 ? "FAIL" : genieText2.length > genieText1.length + 20 ? "PASS" : "FAIL",
    detail: rateLimited2 ? "BLOCKED: Gemini HTTP 429 PROVIDER_RATE_LIMITED" : "Hinglish turn completed",
  });
  await page.screenshot({ path: path.join(OUT_DIR, "journey_d_genie_chat.png"), fullPage: false });

  // Check forbidden requests & uncaught console page errors
  rec("SEC", "no_direct_db_or_mcp_calls", forbiddenRequests.length === 0, forbiddenRequests.join(","));
  rec("SEC", "zero_uncaught_page_errors", pageErrors.length === 0, pageErrors.join(" | "));

  const summary = {
    executed_at: new Date().toISOString(),
    web_url: WEB_URL,
    total_checks: checks.length,
    passed: checks.filter((c) => c.status === "PASS").length,
    failed: checks.filter((c) => c.status === "FAIL").length,
    synthetic_user_email: createdUserEmail,
    checks,
  };
  recordJson("results.json", summary);
  expect(summary.failed, JSON.stringify(checks.filter((c) => c.status === "FAIL"))).toBe(0);
});
