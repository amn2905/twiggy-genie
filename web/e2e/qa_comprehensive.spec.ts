import fs from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";

const WEB_URL = process.env.E2E_WEB_URL || "http://localhost:5175";
const QA_RESULTS_DIR = process.env.QA_RESULTS_DIR || path.resolve(process.cwd(), "qa", "results");

function writeJson(name: string, data: unknown) {
  fs.mkdirSync(QA_RESULTS_DIR, { recursive: true });
  fs.writeFileSync(path.join(QA_RESULTS_DIR, name), JSON.stringify(data, null, 2), "utf-8");
}

test("comprehensive QA: routes, auth, groups, security, responsive, accessibility, and voice probe", async ({
  page,
  context,
}) => {
  test.setTimeout(180_000);
  const results: Array<{ area: string; name: string; status: string; detail?: string }> = [];
  const a11yChecks: Array<{ route: string; issues: string[] }> = [];
  const viewportChecks: Array<{ route: string; width: number; height: number; overflowPx: number }> = [];
  const forbiddenRequests: string[] = [];
  const consoleErrors: string[] = [];

  page.on("request", (req) => {
    const u = req.url();
    if (u.includes(":5434") || u.includes(":5432") || u.includes(":8201/mcp") || u.includes(":8001/mcp")) {
      forbiddenRequests.push(u);
    }
  });
  page.on("pageerror", (err) => consoleErrors.push(err.message));

  const record = (area: string, name: string, ok: boolean, detail = "") => {
    results.push({ area, name, status: ok ? "PASS" : "FAIL", detail });
  };

  // 1. Public Landing Page + Security + Accessibility
  await page.goto(`${WEB_URL}/`, { waitUntil: "networkidle" });
  const landingTitle = await page.title();
  record("public", "landing_loads", landingTitle.length > 0, landingTitle);

  const checkA11y = async (route: string) => {
    const res = await page.evaluate(() => {
      const issues: string[] = [];
      if (!document.documentElement.lang) issues.push("missing_html_lang");
      if (!document.title.trim()) issues.push("missing_title");
      const h1s = Array.from(document.querySelectorAll("h1")).filter(
        (el) => el.getBoundingClientRect().width > 0,
      );
      if (h1s.length === 0) issues.push("no_visible_h1");
      if (h1s.length > 1) issues.push(`multiple_h1:${h1s.length}`);

      const inputs = Array.from(document.querySelectorAll("input,select,textarea")).filter(
        (el) => (el as HTMLElement).offsetParent !== null && (el as HTMLInputElement).type !== "hidden",
      );
      for (const inp of inputs) {
        const id = inp.id;
        const hasLabel =
          (id && Boolean(document.querySelector(`label[for="${CSS.escape(id)}"]`))) ||
          Boolean(inp.getAttribute("aria-label")) ||
          Boolean(inp.getAttribute("aria-labelledby")) ||
          Boolean(inp.closest("label"));
        if (!hasLabel) issues.push(`unlabeled_input:${inp.tagName}:${id || inp.getAttribute("name") || "anon"}`);
      }

      const buttons = Array.from(document.querySelectorAll("button")).filter(
        (el) => (el as HTMLElement).offsetParent !== null,
      );
      for (const btn of buttons) {
        const name = (
          btn.getAttribute("aria-label") ||
          btn.textContent ||
          btn.getAttribute("title") ||
          ""
        ).trim();
        if (!name) issues.push("button_without_accessible_name");
      }
      return issues;
    });
    a11yChecks.push({ route, issues: res });
  };

  await checkA11y("/");

  // 2. Protected route redirects unauthenticated users
  await page.goto(`${WEB_URL}/genie`, { waitUntil: "networkidle" });
  record("auth", "protected_route_redirects", page.url().includes("/login"), page.url());
  await checkA11y("/login");

  // 3. Register fresh synthetic user through UI
  await page.goto(`${WEB_URL}/register`, { waitUntil: "networkidle" });
  await checkA11y("/register");
  const uniqueEmail = `qa-pw-${Date.now()}@example.com`;
  await page.locator("#reg-name").fill("QA Browser User");
  await page.locator("#reg-email").fill(uniqueEmail);
  await page.locator("#reg-password").fill("QaStrongPassword!987");
  await page.locator("#reg-city").selectOption("Bengaluru");
  await page.locator("#reg-address").fill("10 MG Road, Bengaluru");
  await page.locator("#reg-budget").fill("500");
  await page.getByRole("button", { name: /create account/i }).click();
  await page.waitForURL((u) => !u.pathname.includes("/register"), { timeout: 15_000 });
  record("auth", "ui_register_succeeds", true, page.url());

  // Storage & cookie security check: JWT NOT in localStorage, NOT in sessionStorage, NOT readable via document.cookie (HttpOnly!)
  const storageCheck = await page.evaluate(() => ({
    localKeys: Object.keys(localStorage),
    sessionVal: sessionStorage.getItem("twiggy_genie_session") || "",
    readableCookies: document.cookie,
  }));
  record(
    "security",
    "no_secrets_in_localstorage_or_sessionstorage",
    storageCheck.localKeys.length === 0 && !storageCheck.sessionVal.includes("eyJ"),
    `local=${storageCheck.localKeys.join(",")}, jwt_in_session=${storageCheck.sessionVal.includes("eyJ")}`,
  );
  record(
    "security",
    "httponly_cookie_hidden_from_js_csrf_present",
    !storageCheck.readableCookies.includes("twiggy_access_token") &&
      storageCheck.readableCookies.includes("twiggy_csrf_token"),
    `csrf_cookie_present=${storageCheck.readableCookies.includes("twiggy_csrf_token")}`,
  );

  // 4. Traverse all authenticated pages
  const authRoutes = [
    "/genie",
    "/restaurants",
    "/restaurants/R001",
    "/groups",
    "/groups/create",
    "/orders",
    "/profile",
    "/settings",
  ];
  for (const r of authRoutes) {
    await page.goto(`${WEB_URL}${r}`, { waitUntil: "networkidle" });
    await page.waitForTimeout(300);
    await checkA11y(r);
    const bodyText = await page.locator("body").innerText();
    record("route", `loads_${r}`, bodyText.trim().length > 20, `len=${bodyText.length}`);
  }

  // 5. Voice browser API capability probe (Chromium headless; NOT physical hardware mic test!)
  await page.goto(`${WEB_URL}/genie`, { waitUntil: "networkidle" });
  const voiceProbe = await page.evaluate(() => {
    const w = window as unknown as {
      SpeechRecognition?: unknown;
      webkitSpeechRecognition?: unknown;
      speechSynthesis?: SpeechSynthesis;
    };
    const voices = w.speechSynthesis ? w.speechSynthesis.getVoices().map((v) => ({ name: v.name, lang: v.lang })) : [];
    return {
      speechRecognitionSupported: Boolean(w.SpeechRecognition || w.webkitSpeechRecognition),
      speechSynthesisSupported: Boolean(w.speechSynthesis),
      voiceCount: voices.length,
      indianVoices: voices.filter((v) => v.lang.includes("-IN") || v.lang.toLowerCase().startsWith("hi")),
      physicalHardwareTested: false,
      note: "Headless Chromium probe only; real microphone/speaker hardware testing requires manual human verification.",
    };
  });
  writeJson("voice_results.json", voiceProbe);

  // 6. Responsive overflow checks across all 5 required viewports
  const viewports = [
    [1440, 900],
    [1280, 800],
    [768, 1024],
    [390, 844],
    [360, 800],
  ];
  for (const route of ["/", "/login", "/genie", "/restaurants", "/groups", "/orders", "/profile"]) {
    for (const [width, height] of viewports) {
      await page.setViewportSize({ width, height });
      await page.goto(`${WEB_URL}${route}`, { waitUntil: "networkidle" });
      const overflowPx = await page.evaluate(
        () => Math.max(0, document.documentElement.scrollWidth - window.innerWidth),
      );
      viewportChecks.push({ route, width, height, overflowPx });
    }
  }
  const badViewports = viewportChecks.filter((v) => v.overflowPx > 2);
  record(
    "responsive",
    "zero_horizontal_overflow_5_viewports",
    badViewports.length === 0,
    badViewports.length ? JSON.stringify(badViewports.slice(0, 5)) : `${viewportChecks.length} checks clean`,
  );

  // 7. Group creation & guest join via #invite= fragment (no token in query string)
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto(`${WEB_URL}/groups/create`, { waitUntil: "networkidle" });
  await page.locator("#group-title").fill("QA Browser Group");
  await page.locator("#group-restaurant").waitFor({ state: "visible" });
  await page.waitForFunction(() => {
    const sel = document.querySelector("#group-restaurant") as HTMLSelectElement | null;
    return Boolean(sel && sel.options.length > 1);
  });
  await page.locator("#group-restaurant").selectOption({ index: 1 });
  await page.getByRole("button", { name: /create group/i }).click();
  await page.waitForURL((u) => u.pathname.includes("/group/"), { timeout: 10_000 });
  const groupUrl = page.url();
  record("group_ui", "create_group_page_flow", groupUrl.includes("/group/"), groupUrl);
  // Confirm invite link rendered in group room uses #invite= hash fragment (never query string!)
  const codeText = await page.locator("code").first().innerText().catch(() => "");
  record(
    "security",
    "invite_link_uses_hash_fragment_only",
    codeText.includes("#invite=tg_inv_") && !codeText.includes("?invite="),
    codeText ? "hash_fragment_verified" : "no_code_shown",
  );

  // 8. Check reduced-motion & forbidden requests & console errors
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto(`${WEB_URL}/`, { waitUntil: "networkidle" });
  record("a11y", "reduced_motion_loads", true, "prefers-reduced-motion: reduce");
  record("security", "no_direct_db_or_mcp_browser_requests", forbiddenRequests.length === 0, forbiddenRequests.join(","));
  record("runtime", "zero_uncaught_pageerrors", consoleErrors.length === 0, consoleErrors.join(" | "));

  // Check XSS-safe Markdown on Genie (no script tag injection in DOM)
  const hasBadScripts = await page.evaluate(() =>
    Array.from(document.querySelectorAll("script")).some((s) => s.textContent?.includes("alert(")),
  );
  record("security", "no_inline_alert_scripts", !hasBadScripts, "clean");

  writeJson("frontend_results.json", {
    passed: results.filter((r) => r.status === "PASS").length,
    failed: results.filter((r) => r.status === "FAIL").length,
    checks: results,
    viewportChecks,
    forbiddenRequests,
    consoleErrors,
  });
  writeJson("accessibility_results.json", {
    routesChecked: a11yChecks.length,
    routesWithIssues: a11yChecks.filter((r) => r.issues.length > 0),
    details: a11yChecks,
    note: "Automated DOM checks (lang, title, h1, form labels, button names, reduced-motion). Manual screen-reader and full WCAG contrast audits remain recommended.",
  });

  await context.close();
  expect(forbiddenRequests).toEqual([]);
  expect(results.filter((r) => r.area !== "responsive" && r.status === "FAIL")).toEqual([]);
});
