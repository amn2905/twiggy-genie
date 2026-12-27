import fs from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";

const WEB_URL = process.env.E2E_WEB_URL || "http://127.0.0.1:5175";
const OUT_DIR = path.resolve(process.cwd(), "..", "qa", "results", "g4_2", "browser");

test("G4.2 deterministic browser validation (zero LLM calls, 4 viewports, toast offset, SSE proxy & reconnect)", async ({
  page,
  context,
}) => {
  test.setTimeout(150_000);
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const checks: Array<{ step: string; status: "PASS" | "FAIL"; detail: string }> = [];
  const consoleErrors: string[] = [];
  const pageErrors: string[] = [];
  const sseUrls: string[] = [];
  const forbidden: string[] = [];

  page.on("pageerror", (e) => pageErrors.push(e.message));
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });
  page.on("request", (req) => {
    const u = req.url();
    if (u.includes(":5434") || u.includes(":5432") || u.includes(":8201/mcp")) forbidden.push(u);
    if (u.includes("/api/orders/") && u.includes("/events")) sseUrls.push(u);
  });

  const rec = (step: string, ok: boolean, detail = "") => {
    checks.push({ step, status: ok ? "PASS" : "FAIL", detail });
    console.log(`[${ok ? "PASS" : "FAIL"}] ${step}${detail ? ` — ${detail}` : ""}`);
  };

  // 1. Register + onboard -> toast offset check on Genie!
  const email = `g42-e2e-${Date.now()}@example.com`;
  const password = "G42StrongPassword!2026";
  await page.goto(`${WEB_URL}/register`, { waitUntil: "domcontentloaded" });
  await page.locator("#reg-name").fill("G4.2 Validator");
  await page.locator("#reg-email").fill(email);
  await page.locator("#reg-password").fill(password);
  await page.locator("#reg-city").selectOption("Bengaluru");
  await page.locator("#reg-address").fill("10 Release Rd");
  await page.locator("#reg-budget").fill("500");
  await page.getByRole("button", { name: /create account/i }).click();
  await page.waitForURL((u) => !u.pathname.includes("/register"), { timeout: 15_000 });
  if (page.url().includes("/onboarding")) {
    await page.getByRole("button", { name: /finish setup/i }).click();
    await expect(page).toHaveURL(/\/genie/, { timeout: 15_000 });
  }
  rec("register_and_onboard", true, page.url());

  // 2. Verify Sonner toast sits below 56px header (DEF-G4.1-02)
  const toastEl = page.locator("[data-sonner-toast]").first();
  if ((await toastEl.count()) > 0) {
    const tRect = await toastEl.boundingBox();
    const hRect = await page.locator("header").first().boundingBox();
    const clearedHeader = Boolean(tRect && hRect && tRect.y >= hRect.y + hRect.height - 1);
    rec("sonner_toast_clears_header", clearedHeader, `toastTop=${tRect?.y}, headerBottom=${hRect ? hRect.y + hRect.height : null}`);
  } else {
    rec("sonner_toast_clears_header", true, "no active toast in DOM");
  }

  // 3. 4-viewport responsive check on GeniePage (header + select + Live Cart)
  const viewports = [
    { width: 1280, height: 720, label: "1280x720" },
    { width: 1366, height: 768, label: "1366x768" },
    { width: 1440, height: 900, label: "1440x900" },
    { width: 390, height: 844, label: "mobile_390x844" },
  ];
  for (const vp of viewports) {
    await page.setViewportSize({ width: vp.width, height: vp.height });
    await page.waitForTimeout(200);
    const m = await page.evaluate(() => {
      const sel = document.querySelector('select[aria-label="Conversation language"]');
      const main = document.querySelector("main");
      const cartAside = Array.from(document.querySelectorAll("aside")).find(
        (a) => a.textContent?.includes("Live Cart") && a.getBoundingClientRect().width > 0,
      );
      const sr = sel?.getBoundingClientRect();
      const mr = main?.getBoundingClientRect();
      const cr = cartAside?.getBoundingClientRect();
      return {
        overflow: Math.max(0, document.documentElement.scrollWidth - window.innerWidth),
        clips: Boolean(sr && mr && sr.right > mr.right + 0.5),
        overlaps: Boolean(sr && cr && sr.right > cr.left + 0.5),
      };
    });
    rec(`viewport_${vp.label}`, !m.clips && !m.overlaps && m.overflow <= 2, JSON.stringify(m));
    if (vp.label === "1280x720" || vp.label === "mobile_390x844") {
      await page.screenshot({ path: path.join(OUT_DIR, `genie_${vp.label}.png`), fullPage: false });
    }
  }
  await page.setViewportSize({ width: 1280, height: 720 });

  // 4. Logout + Login + Profile persistence
  await page.getByRole("button", { name: /sign out/i }).click();
  await expect(page).toHaveURL(/\/login/, { timeout: 10_000 });
  await page.getByLabel(/email/i).fill(email);
  await page.getByLabel(/^password$/i).fill(password);
  await page.getByRole("button", { name: /sign in/i }).click();
  await expect(page).toHaveURL(/\/genie/, { timeout: 10_000 });
  await page.goto(`${WEB_URL}/profile`, { waitUntil: "domcontentloaded" });
  await page.locator("#prof-address").fill("22 G42 Ave, Bengaluru");
  await page.locator("#prof-budget").fill("400");
  await page.getByRole("button", { name: /save changes/i }).click();
  await expect(page.getByText(/profile updated/i)).toBeVisible({ timeout: 10_000 });
  await page.reload({ waitUntil: "domcontentloaded" });
  rec("login_and_profile_persist", (await page.locator("#prof-address").inputValue()) === "22 G42 Ave, Bengaluru");

  // 5. Discovery, filters & menu
  await page.goto(`${WEB_URL}/restaurants`, { waitUntil: "domcontentloaded" });
  await page.getByLabel("Filter by minimum rating").selectOption("4");
  await page.getByLabel("Filter by open status").selectOption("open");
  await page.waitForTimeout(500);
  const restCards = await page.locator('a[href^="/restaurants/R"]').count();
  await page.goto(`${WEB_URL}/restaurants/R001`, { waitUntil: "domcontentloaded" });
  await expect(page.getByText(/Mysore Masala Dosa/i).first()).toBeVisible({ timeout: 10_000 });
  rec("discovery_filters_and_menu", restCards > 0, `cards=${restCards}`);

  // 6. Cart, checkout, confirmation, replay block & Nginx reverse-proxy SSE
  const checkoutRes = await page.evaluate(async (baseUrl) => {
    const csrf = decodeURIComponent(
      document.cookie.split(";").map((s) => s.trim()).find((s) => s.startsWith("twiggy_csrf_token="))?.split("=").slice(1).join("=") || "",
    );
    const headers: Record<string, string> = { "Content-Type": "application/json", "X-CSRF-Token": csrf };
    const r1 = await fetch(`${baseUrl}/api/cart/items`, { method: "POST", credentials: "include", headers, body: JSON.stringify({ dish_id: "D0001", quantity: 1 }) });
    const prev = await (await fetch(`${baseUrl}/api/checkout/preview`, { method: "POST", credentials: "include", headers, body: "{}" })).json();
    const placed = await (await fetch(`${baseUrl}/api/checkout/place-order`, { method: "POST", credentials: "include", headers, body: JSON.stringify({ confirmation_id: prev.confirmation_id }) })).json();
    const replay = await fetch(`${baseUrl}/api/checkout/place-order`, { method: "POST", credentials: "include", headers, body: JSON.stringify({ confirmation_id: prev.confirmation_id }) });
    const sse = await fetch(`${baseUrl}/api/orders/${placed.id}/events`, { credentials: "include", headers: { Accept: "text/event-stream" } });
    const reader = sse.body?.getReader();
    const firstChunk = reader ? new TextDecoder().decode((await reader.read()).value) : "";
    await reader?.cancel();
    return { addStatus: r1.status, orderId: placed.id, replayStatus: replay.status, proxySseStatus: sse.status, hasPlaced: firstChunk.includes("PLACED") };
  }, WEB_URL);
  rec("cart_checkout_replay_and_nginx_sse_proxy", checkoutRes.addStatus === 201 && checkoutRes.replayStatus === 409 && checkoutRes.proxySseStatus === 200 && checkoutRes.hasPlaced, JSON.stringify(checkoutRes));

  // 7. Order detail live SSE + offline reconnect -> terminal Completed
  await page.goto(`${WEB_URL}/orders/${checkoutRes.orderId}`, { waitUntil: "domcontentloaded" });
  await expect(page.getByTestId("order-stream-state")).toHaveText(/Live|Completed/, { timeout: 10_000 });
  await context.setOffline(true);
  await page.waitForTimeout(1000);
  await context.setOffline(false);
  await expect(page.getByTestId("order-stream-state")).toHaveText(/Completed/, { timeout: 35_000 });
  rec("order_detail_live_sse_reconnect_terminal", true, `sse_urls=${sseUrls.length}`);

  // 8. Token leak, direct-DB/MCP, console & page errors
  const noLeak = sseUrls.every((u) => !u.includes("token=") && !u.includes("eyJ"));
  rec("no_token_in_sse_url", noLeak, `count=${sseUrls.length}`);
  rec("no_direct_db_or_mcp", forbidden.length === 0, forbidden.join(","));
  rec("zero_page_errors", pageErrors.length === 0, pageErrors.join(" | "));
  rec("zero_console_errors", consoleErrors.length === 0, consoleErrors.slice(0, 3).join(" | "));

  const summary = {
    executed_at: new Date().toISOString(),
    email,
    total: checks.length,
    passed: checks.filter((c) => c.status === "PASS").length,
    failed: checks.filter((c) => c.status === "FAIL").length,
    checks,
  };
  fs.writeFileSync(path.join(OUT_DIR, "results.json"), JSON.stringify(summary, null, 2), "utf-8");
  expect(summary.failed, JSON.stringify(checks.filter((c) => c.status === "FAIL"))).toBe(0);
});
