import fs from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";

const WEB_URL = process.env.E2E_WEB_URL || "http://127.0.0.1:5175";
const OUT_DIR = process.env.E2E_OUT_DIR
  ? path.resolve(process.env.E2E_OUT_DIR)
  : path.resolve(process.cwd(), "..", "qa", "results", "g4_2_1", "browser");

type ConsoleRecord = {
  text: string;
  url: string;
  expected: boolean;
  reason?: string;
};

function boxesOverlap(
  a: { x: number; y: number; width: number; height: number },
  b: { x: number; y: number; width: number; height: number },
): boolean {
  return (
    a.x < b.x + b.width - 0.5 &&
    a.x + a.width > b.x + 0.5 &&
    a.y < b.y + b.height - 0.5 &&
    a.y + a.height > b.y + 0.5
  );
}

async function waitForToastSettled(page: Page) {
  const toastEl = page.locator("[data-sonner-toast]").first();
  await expect(toastEl).toBeVisible({ timeout: 5_000 });

  // Wait until Sonner CSS slide/entry animations complete and bounding box stops moving.
  let prev = await toastEl.boundingBox();
  let stableCount = 0;
  const deadline = Date.now() + 3_000;
  while (Date.now() < deadline) {
    await page.waitForTimeout(100);
    const animsRunning = await toastEl.evaluate((el) => {
      const container = el.closest("[data-sonner-toaster]") || el;
      return container
        .getAnimations({ subtree: true })
        .some((a) => a.playState === "running");
    });
    const curr = await toastEl.boundingBox();
    if (
      curr &&
      prev &&
      Math.abs(curr.y - prev.y) < 0.5 &&
      Math.abs(curr.x - prev.x) < 0.5 &&
      Math.abs(curr.height - prev.height) < 0.5 &&
      !animsRunning
    ) {
      stableCount += 1;
      if (stableCount >= 2) {
        return { toastEl, toastRect: curr };
      }
    } else {
      stableCount = 0;
    }
    prev = curr;
  }
  const finalRect = await toastEl.boundingBox();
  return { toastEl, toastRect: finalRect };
}

async function checkToastAgainstHeader(page: Page) {
  const { toastRect } = await waitForToastSettled(page);
  const headerCheck = await page.evaluate(() => {
    const header = document.querySelector("header");
    if (!header) return { headerRect: null, controls: [] as Array<{ label: string; x: number; y: number; width: number; height: number }> };
    const hr = header.getBoundingClientRect();
    const controls = Array.from(
      header.querySelectorAll('button, a, select, input, [role="button"]'),
    )
      .map((el) => {
        const r = el.getBoundingClientRect();
        return {
          label: el.getAttribute("aria-label") || el.textContent?.trim() || el.tagName,
          x: r.x,
          y: r.y,
          width: r.width,
          height: r.height,
        };
      })
      .filter((r) => r.width > 0 && r.height > 0);
    return {
      headerRect: { x: hr.x, y: hr.y, width: hr.width, height: hr.height },
      controls,
    };
  });

  if (!toastRect || !headerCheck.headerRect) {
    return { ok: false, detail: `toastRect=${JSON.stringify(toastRect)}, headerRect=${JSON.stringify(headerCheck.headerRect)}` };
  }
  const headerBottom = headerCheck.headerRect.y + headerCheck.headerRect.height;
  const overlappingControls = headerCheck.controls.filter((c) => boxesOverlap(toastRect, c));
  const clearedHeader = toastRect.y >= headerBottom - 1;
  return {
    ok: clearedHeader && overlappingControls.length === 0,
    detail: `toastTop=${toastRect.y.toFixed(2)}, headerBottom=${headerBottom.toFixed(2)}, overlappingControls=${overlappingControls.map((c) => c.label).join(",") || "none"}`,
  };
}

test("G4.2.1 deterministic browser validation (zero LLM calls, 4 viewports, toast settle, placeholder, SSE proxy & strict console classification)", async ({
  page,
  context,
}) => {
  test.setTimeout(150_000);
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const checks: Array<{ step: string; status: "PASS" | "FAIL"; detail: string }> = [];
  const consoleRecords: ConsoleRecord[] = [];
  const pageErrors: string[] = [];
  const sseUrls: string[] = [];
  const forbidden: string[] = [];
  const httpErrors: Array<{ url: string; status: number; method: string; expected: boolean }> = [];

  let expectUnauthSession401 = true;
  let expectReplay409 = false;
  let replay409Count = 0;

  page.on("pageerror", (e) => pageErrors.push(e.message));
  page.on("response", (resp) => {
    const status = resp.status();
    if (status >= 400) {
      const url = resp.url();
      const method = resp.request().method();
      const isExpected401 =
        status === 401 &&
        expectUnauthSession401 &&
        (url.endsWith("/api/auth/me") || url.endsWith("/api/profile") || url.endsWith("/api/cart"));
      const isExpected409 =
        status === 409 &&
        expectReplay409 &&
        method === "POST" &&
        url.endsWith("/api/checkout/place-order") &&
        replay409Count < 1;
      if (isExpected409) replay409Count += 1;
      httpErrors.push({ url, status, method, expected: isExpected401 || isExpected409 });
    }
  });
  page.on("console", (msg) => {
    if (msg.type() !== "error") return;
    const text = msg.text();
    const url = msg.location().url || "";
    const is401Text = /status of 401 \(Unauthorized\)/i.test(text);
    const is409Text = /status of 409 \(Conflict\)/i.test(text);
    if (
      is401Text &&
      expectUnauthSession401 &&
      (url === "" || url.endsWith("/api/auth/me") || url.endsWith("/api/profile") || url.endsWith("/api/cart"))
    ) {
      consoleRecords.push({ text, url, expected: true, reason: "intentional unauthenticated/post-logout session check" });
      return;
    }
    if (
      is409Text &&
      expectReplay409 &&
      (url === "" || url.endsWith("/api/checkout/place-order"))
    ) {
      consoleRecords.push({ text, url, expected: true, reason: "intentional confirmation replay security probe" });
      return;
    }
    consoleRecords.push({ text, url, expected: false });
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

  // 1. Register + onboard -> toast settle check on desktop Genie
  await page.setViewportSize({ width: 1280, height: 720 });
  const email = `g421-e2e-${Date.now()}@example.com`;
  const password = "G421StrongPassword!2026";
  await page.goto(`${WEB_URL}/register`, { waitUntil: "domcontentloaded" });
  await page.locator("#reg-name").fill("G4.2.1 Validator");
  await page.locator("#reg-email").fill(email);
  await page.locator("#reg-password").fill(password);
  await page.locator("#reg-city").selectOption("Bengaluru");
  await page.locator("#reg-address").fill("10 Release Rd");
  await page.locator("#reg-budget").fill("500");
  await page.getByRole("button", { name: /create account/i }).click();
  await page.waitForURL((u) => !u.pathname.includes("/register"), { timeout: 15_000 });
  expectUnauthSession401 = false;
  if (page.url().includes("/onboarding")) {
    await page.getByRole("button", { name: /finish setup/i }).click();
    await expect(page).toHaveURL(/\/genie/, { timeout: 15_000 });
  }
  rec("register_and_onboard", true, page.url());

  // 2. Verify settled Sonner toast clears 56px header & interactive controls (desktop 1280x720)
  const desktopToast = await checkToastAgainstHeader(page);
  rec("sonner_toast_desktop_clears_header", desktopToast.ok, desktopToast.detail);

  // 3. 4-viewport responsive check on GeniePage (header + select + Live Cart + composer placeholder)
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

    if (vp.label === "mobile_390x844") {
      const composer = await page.evaluate(() => {
        const ta = document.querySelector('textarea[aria-label="Message Genie"]') as HTMLTextAreaElement | null;
        if (!ta) return null;
        const r = ta.getBoundingClientRect();
        return {
          placeholder: ta.placeholder,
          clientHeight: ta.clientHeight,
          scrollHeight: ta.scrollHeight,
          renderedHeight: Math.round(r.height),
          renderedWidth: Math.round(r.width),
        };
      });
      // Confirm rendered height comfortably fits full placeholder without vertical clipping
      const mobileComposerOk = Boolean(
        composer &&
          composer.placeholder.length > 0 &&
          composer.clientHeight >= 60 &&
          composer.scrollHeight <= composer.clientHeight + 1,
      );
      rec("mobile_composer_placeholder_unclipped", mobileComposerOk, JSON.stringify(composer));
      await page.screenshot({ path: path.join(OUT_DIR, `genie_${vp.label}.png`), fullPage: false });
    }
    if (vp.label === "1280x720") {
      await page.screenshot({ path: path.join(OUT_DIR, `genie_${vp.label}.png`), fullPage: false });
    }
  }
  await page.setViewportSize({ width: 1280, height: 720 });

  // 4. Logout + Login + Profile persistence + mobile toast settle check
  expectUnauthSession401 = true;
  await page.getByRole("button", { name: /sign out/i }).click();
  await expect(page).toHaveURL(/\/login/, { timeout: 10_000 });
  await page.getByLabel(/email/i).fill(email);
  await page.getByLabel(/^password$/i).fill(password);
  await page.getByRole("button", { name: /sign in/i }).click();
  await expect(page).toHaveURL(/\/genie/, { timeout: 10_000 });
  expectUnauthSession401 = false;

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`${WEB_URL}/profile`, { waitUntil: "domcontentloaded" });
  await page.locator("#prof-address").fill("22 G421 Ave, Bengaluru");
  await page.locator("#prof-budget").fill("400");
  await page.getByRole("button", { name: /save changes/i }).click();
  const mobileToast = await checkToastAgainstHeader(page);
  rec("sonner_toast_mobile_clears_header", mobileToast.ok, mobileToast.detail);
  await page.screenshot({ path: path.join(OUT_DIR, "profile_mobile_toast_390x844.png"), fullPage: false });

  await page.setViewportSize({ width: 1280, height: 720 });
  await expect(page.getByText(/profile updated/i)).toBeVisible({ timeout: 10_000 });
  await page.reload({ waitUntil: "domcontentloaded" });
  rec("login_and_profile_persist", (await page.locator("#prof-address").inputValue()) === "22 G421 Ave, Bengaluru");

  // 5. Discovery, filters & menu
  await page.goto(`${WEB_URL}/restaurants`, { waitUntil: "domcontentloaded" });
  await page.getByLabel("Filter by minimum rating").selectOption("4");
  await page.getByLabel("Filter by open status").selectOption("open");
  await page.waitForTimeout(500);
  const restCards = await page.locator('a[href^="/restaurants/R"]').count();
  await page.goto(`${WEB_URL}/restaurants/R001`, { waitUntil: "domcontentloaded" });
  await expect(page.getByText(/Mysore Masala Dosa/i).first()).toBeVisible({ timeout: 10_000 });
  rec("discovery_filters_and_menu", restCards > 0, `cards=${restCards}`);

  // 6. Cart, checkout, confirmation, replay block (intentional 409) & Nginx reverse-proxy SSE
  expectReplay409 = true;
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
  expectReplay409 = false;
  rec("cart_checkout_replay_and_nginx_sse_proxy", checkoutRes.addStatus === 201 && checkoutRes.replayStatus === 409 && checkoutRes.proxySseStatus === 200 && checkoutRes.hasPlaced, JSON.stringify(checkoutRes));

  // 7. Order detail live SSE + offline reconnect -> terminal Completed
  await page.goto(`${WEB_URL}/orders/${checkoutRes.orderId}`, { waitUntil: "domcontentloaded" });
  await expect(page.getByTestId("order-stream-state")).toHaveText(/Live|Completed/, { timeout: 10_000 });
  await context.setOffline(true);
  await page.waitForTimeout(1000);
  await context.setOffline(false);
  await expect(page.getByTestId("order-stream-state")).toHaveText(/Completed/, { timeout: 35_000 });
  rec("order_detail_live_sse_reconnect_terminal", true, `sse_urls=${sseUrls.length}`);

  // 8. Token leak, direct-DB/MCP, page errors & strict console/HTTP classification
  const noLeak = sseUrls.every((u) => !u.includes("token=") && !u.includes("eyJ"));
  rec("no_token_in_sse_url", noLeak, `count=${sseUrls.length}`);
  rec("no_direct_db_or_mcp", forbidden.length === 0, forbidden.join(","));
  rec("zero_page_errors", pageErrors.length === 0, pageErrors.join(" | "));

  const unexpectedConsole = consoleRecords.filter((c) => !c.expected);
  const expectedConsole = consoleRecords.filter((c) => c.expected);
  const unexpectedHttp = httpErrors.filter((h) => !h.expected);
  rec(
    "zero_console_errors",
    unexpectedConsole.length === 0 && unexpectedHttp.length === 0,
    unexpectedConsole.length === 0 && unexpectedHttp.length === 0
      ? `expected_http_console=${expectedConsole.length}, unexpected=0`
      : JSON.stringify({ unexpectedConsole, unexpectedHttp }),
  );

  const summary = {
    executed_at: new Date().toISOString(),
    email,
    total: checks.length,
    passed: checks.filter((c) => c.status === "PASS").length,
    failed: checks.filter((c) => c.status === "FAIL").length,
    expected_console_events: expectedConsole,
    http_error_responses: httpErrors,
    checks,
  };
  fs.writeFileSync(path.join(OUT_DIR, "results.json"), JSON.stringify(summary, null, 2), "utf-8");
  expect(summary.failed, JSON.stringify(checks.filter((c) => c.status === "FAIL"))).toBe(0);
});
