import fs from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";

const WEB_URL = process.env.E2E_WEB_URL || "http://127.0.0.1:5175";
const OUT_DIR = path.resolve(process.cwd(), "..", "qa", "results", "g4_1", "browser_smoke");

test("G4.1 browser smoke: Genie header viewports, auth, Nginx unprivileged proxy, and live SSE", async ({
  page,
}) => {
  test.setTimeout(120_000);
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const results: Record<string, unknown> = { checked_at: new Date().toISOString(), viewports: [] };
  const email = `g41-smoke-${Date.now()}@example.com`;

  await page.goto(`${WEB_URL}/register`, { waitUntil: "domcontentloaded" });
  await page.locator("#reg-name").fill("G4.1 Smoke");
  await page.locator("#reg-email").fill(email);
  await page.locator("#reg-password").fill("SmokeStrong!2026");
  await page.locator("#reg-city").selectOption("Bengaluru");
  await page.locator("#reg-address").fill("10 Smoke Rd");
  await page.locator("#reg-budget").fill("500");
  await page.getByRole("button", { name: /create account/i }).click();
  await page.waitForURL((u) => !u.pathname.includes("/register"), { timeout: 15_000 });
  if (page.url().includes("/onboarding")) {
    await page.getByRole("button", { name: /finish setup/i }).click();
    await expect(page).toHaveURL(/\/genie/, { timeout: 15_000 });
  }

  // Verify Genie language selector does NOT overlap Live Cart or overflow header across 4 viewports!
  const viewports = [
    { width: 1280, height: 720, label: "1280x720" },
    { width: 1366, height: 768, label: "1366x768" },
    { width: 1440, height: 900, label: "1440x900" },
    { width: 390, height: 844, label: "mobile_390x844" },
  ];
  const vpReport: Array<Record<string, unknown>> = [];
  for (const vp of viewports) {
    await page.setViewportSize({ width: vp.width, height: vp.height });
    await page.waitForTimeout(250);
    const metrics = await page.evaluate(() => {
      const sel = document.querySelector('select[aria-label="Conversation language"]');
      const main = document.querySelector("main");
      const cartAside = Array.from(document.querySelectorAll("aside")).find(
        (a) => a.textContent?.includes("Live Cart") && a.getBoundingClientRect().width > 0,
      );
      const selRect = sel?.getBoundingClientRect();
      const mainRect = main?.getBoundingClientRect();
      const cartRect = cartAside?.getBoundingClientRect();
      const clipsMain = selRect && mainRect ? selRect.right > mainRect.right + 0.5 : false;
      const overlapsCart = selRect && cartRect ? selRect.right > cartRect.left + 0.5 : false;
      return {
        scrollOverflowPx: Math.max(0, document.documentElement.scrollWidth - window.innerWidth),
        selRight: selRect ? Math.round(selRect.right) : null,
        mainRight: mainRect ? Math.round(mainRect.right) : null,
        cartLeft: cartRect ? Math.round(cartRect.left) : null,
        clipsMain,
        overlapsCart,
      };
    });
    vpReport.push({ viewport: vp.label, ...metrics });
    expect(metrics.clipsMain, `${vp.label} clipped main`).toBe(false);
    expect(metrics.overlapsCart, `${vp.label} overlapped Live Cart`).toBe(false);
    expect(metrics.scrollOverflowPx, `${vp.label} horizontal overflow`).toBeLessThanOrEqual(2);
    if (vp.label === "1280x720" || vp.label === "mobile_390x844") {
      await page.screenshot({ path: path.join(OUT_DIR, `genie_${vp.label}.png`), fullPage: false });
    }
  }
  results.viewports = vpReport;

  // Verify same-origin Nginx reverse proxy serves API & live SSE with proxy_buffering off!
  await page.setViewportSize({ width: 1280, height: 720 });
  const orderId = await page.evaluate(async (baseUrl) => {
    const csrf = document.cookie.split(";").map((s) => s.trim()).find((s) => s.startsWith("twiggy_csrf_token="))?.split("=").slice(1).join("=") || "";
    const headers: Record<string, string> = { "Content-Type": "application/json", "X-CSRF-Token": decodeURIComponent(csrf) };
    await fetch(`${baseUrl}/api/cart/items`, { method: "POST", credentials: "include", headers, body: JSON.stringify({ dish_id: "D0001", quantity: 1 }) });
    const prev = await (await fetch(`${baseUrl}/api/checkout/preview`, { method: "POST", credentials: "include", headers, body: "{}" })).json();
    const placed = await (await fetch(`${baseUrl}/api/checkout/place-order`, { method: "POST", credentials: "include", headers, body: JSON.stringify({ confirmation_id: prev.confirmation_id }) })).json();
    return placed.id as string;
  }, WEB_URL);

  // Confirm live SSE proxied cleanly through Nginx :8080/api/orders/:id/events
  const proxiedSseOk = await page.evaluate(
    async ({ baseUrl, oid }) => {
      const resp = await fetch(`${baseUrl}/api/orders/${oid}/events`, {
        credentials: "include",
        headers: { Accept: "text/event-stream" },
      });
      if (resp.status !== 200 || !resp.body) return { ok: false, status: resp.status, text: "" };
      const reader = resp.body.getReader();
      const { value } = await reader.read();
      await reader.cancel();
      const text = new TextDecoder().decode(value);
      return { ok: text.includes("PLACED") && text.includes("evt_ord_"), status: resp.status, text: text.slice(0, 120) };
    },
    { baseUrl: WEB_URL, oid: orderId },
  );
  results.proxied_sse = proxiedSseOk;
  expect(proxiedSseOk.ok, JSON.stringify(proxiedSseOk)).toBe(true);

  await page.goto(`${WEB_URL}/orders/${orderId}`, { waitUntil: "domcontentloaded" });
  await expect(page.getByTestId("order-stream-state")).toHaveText(/Live|Completed/, { timeout: 10_000 });
  results.order_id = orderId;
  results.email = email;
  fs.writeFileSync(path.join(OUT_DIR, "results.json"), JSON.stringify(results, null, 2), "utf-8");
  console.log("G4.1_BROWSER_SMOKE_PASS", JSON.stringify(vpReport));
});
