# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: g4_2_validation.spec.ts >> G4.2 deterministic browser validation (zero LLM calls, 4 viewports, toast offset, SSE proxy & reconnect)
- Location: e2e\g4_2_validation.spec.ts:8:1

# Error details

```
Error: [{"step":"sonner_toast_clears_header","status":"FAIL","detail":"toastTop=49.036537170410156, headerBottom=56"},{"step":"zero_console_errors","status":"FAIL","detail":"Failed to load resource: the server responded with a status of 401 (Unauthorized) | Failed to load resource: the server responded with a status of 401 (Unauthorized) | Failed to load resource: the server responded with a status of 409 (Conflict)"}]

expect(received).toBe(expected) // Object.is equality

Expected: 0
Received: 2
```

# Page snapshot

```yaml
- generic [ref=f5e2]:
  - generic [ref=f5e3]:
    - banner [ref=f5e4]:
      - generic [ref=f5e5]:
        - link "Twiggy Genie" [ref=f5e6] [cursor=pointer]:
          - /url: /genie
        - navigation "Primary navigation" [ref=f5e14]:
          - link "Genie" [ref=f5e15] [cursor=pointer]:
            - /url: /genie
          - link "Restaurants" [ref=f5e18] [cursor=pointer]:
            - /url: /restaurants
          - link "Groups" [ref=f5e22] [cursor=pointer]:
            - /url: /groups
          - link "Orders" [ref=f5e28] [cursor=pointer]:
            - /url: /orders
          - link "Profile" [ref=f5e33] [cursor=pointer]:
            - /url: /profile
          - link "Settings" [ref=f5e37] [cursor=pointer]:
            - /url: /settings
        - generic [ref=f5e41]:
          - 'button "Cart items: 0" [ref=f5e42] [cursor=pointer]':
            - generic [ref=f5e46]: Cart
            - generic [ref=f5e47]: "0"
          - button "Sign out" [ref=f5e48] [cursor=pointer]
    - main [ref=f5e52]:
      - link "Back to orders" [ref=f5e53] [cursor=pointer]:
        - /url: /orders
      - generic [ref=f5e57]:
        - generic [ref=f5e59]:
          - generic [ref=f5e60]:
            - heading "TWG-20261227-63713AD0" [level=1] [ref=f5e61]
            - generic [ref=f5e62]: DELIVERED
            - generic [ref=f5e63]: Completed
          - paragraph [ref=f5e64]: Chaat Hub 1
          - paragraph [ref=f5e65]: Placed 27 Dec 2026, 12:19 pm · ETA ~31 min
        - list "Order status timeline" [ref=f5e66]:
          - listitem [ref=f5e67]:
            - generic [ref=f5e72]: PLACED
          - listitem [ref=f5e73]:
            - generic [ref=f5e78]: ACCEPTED
          - listitem [ref=f5e79]:
            - generic [ref=f5e84]: PREPARING
          - listitem [ref=f5e85]:
            - generic [ref=f5e90]: OUT FOR DELIVERY
          - listitem [ref=f5e91]:
            - generic [ref=f5e96]: DELIVERED
        - generic [ref=f5e97]: This order has reached its final status. Live GPS map tracking is not provided because no courier GPS telemetry exists.
      - generic [ref=f5e101]:
        - generic [ref=f5e102]:
          - heading "Order items" [level=3] [ref=f5e104]
          - generic [ref=f5e105]:
            - list [ref=f5e106]:
              - listitem [ref=f5e107]:
                - generic [ref=f5e108]:
                  - strong [ref=f5e109]: 1×
                  - text: Mysore Masala Dosa
                - generic [ref=f5e110]: ₹343
            - generic [ref=f5e111]:
              - generic [ref=f5e112]:
                - generic [ref=f5e113]: Subtotal
                - generic [ref=f5e114]: ₹343
              - generic [ref=f5e115]:
                - generic [ref=f5e116]: Delivery fee
                - generic [ref=f5e117]: ₹35
              - generic [ref=f5e118]:
                - generic [ref=f5e119]: Service fee
                - generic [ref=f5e120]: ₹0
              - generic [ref=f5e121]:
                - generic [ref=f5e122]: Total paid
                - generic [ref=f5e123]: ₹378
            - generic [ref=f5e124]: 22 G42 Ave, Bengaluru
        - generic [ref=f5e129]:
          - heading "Status history" [level=3] [ref=f5e131]
          - list [ref=f5e133]:
            - listitem [ref=f5e134]:
              - generic [ref=f5e135]:
                - paragraph [ref=f5e136]: PLACED
                - paragraph [ref=f5e137]: Order placed after confirmation and server-side guardrail verification.
                - paragraph [ref=f5e138]: "Actor: user"
              - generic [ref=f5e139]: 27 Dec 2026, 12:19 pm
            - listitem [ref=f5e140]:
              - generic [ref=f5e141]:
                - paragraph [ref=f5e142]: ACCEPTED
                - paragraph [ref=f5e143]: Restaurant accepted the order (simulated).
                - paragraph [ref=f5e144]: "Actor: simulator"
              - generic [ref=f5e145]: 27 Dec 2026, 12:19 pm
            - listitem [ref=f5e146]:
              - generic [ref=f5e147]:
                - paragraph [ref=f5e148]: PREPARING
                - paragraph [ref=f5e149]: Kitchen started preparing your dishes (simulated).
                - paragraph [ref=f5e150]: "Actor: simulator"
              - generic [ref=f5e151]: 27 Dec 2026, 12:19 pm
            - listitem [ref=f5e152]:
              - generic [ref=f5e153]:
                - paragraph [ref=f5e154]: OUT FOR DELIVERY
                - paragraph [ref=f5e155]: Delivery partner picked up the order (simulated).
                - paragraph [ref=f5e156]: "Actor: simulator"
              - generic [ref=f5e157]: 27 Dec 2026, 12:19 pm
            - listitem [ref=f5e158]:
              - generic [ref=f5e159]:
                - paragraph [ref=f5e160]: DELIVERED
                - paragraph [ref=f5e161]: Order delivered to your address (simulated).
                - paragraph [ref=f5e162]: "Actor: simulator"
              - generic [ref=f5e163]: 27 Dec 2026, 12:19 pm
  - region "Notifications alt+T"
```

# Test source

```ts
  64  |   // 3. 4-viewport responsive check on GeniePage (header + select + Live Cart)
  65  |   const viewports = [
  66  |     { width: 1280, height: 720, label: "1280x720" },
  67  |     { width: 1366, height: 768, label: "1366x768" },
  68  |     { width: 1440, height: 900, label: "1440x900" },
  69  |     { width: 390, height: 844, label: "mobile_390x844" },
  70  |   ];
  71  |   for (const vp of viewports) {
  72  |     await page.setViewportSize({ width: vp.width, height: vp.height });
  73  |     await page.waitForTimeout(200);
  74  |     const m = await page.evaluate(() => {
  75  |       const sel = document.querySelector('select[aria-label="Conversation language"]');
  76  |       const main = document.querySelector("main");
  77  |       const cartAside = Array.from(document.querySelectorAll("aside")).find(
  78  |         (a) => a.textContent?.includes("Live Cart") && a.getBoundingClientRect().width > 0,
  79  |       );
  80  |       const sr = sel?.getBoundingClientRect();
  81  |       const mr = main?.getBoundingClientRect();
  82  |       const cr = cartAside?.getBoundingClientRect();
  83  |       return {
  84  |         overflow: Math.max(0, document.documentElement.scrollWidth - window.innerWidth),
  85  |         clips: Boolean(sr && mr && sr.right > mr.right + 0.5),
  86  |         overlaps: Boolean(sr && cr && sr.right > cr.left + 0.5),
  87  |       };
  88  |     });
  89  |     rec(`viewport_${vp.label}`, !m.clips && !m.overlaps && m.overflow <= 2, JSON.stringify(m));
  90  |     if (vp.label === "1280x720" || vp.label === "mobile_390x844") {
  91  |       await page.screenshot({ path: path.join(OUT_DIR, `genie_${vp.label}.png`), fullPage: false });
  92  |     }
  93  |   }
  94  |   await page.setViewportSize({ width: 1280, height: 720 });
  95  | 
  96  |   // 4. Logout + Login + Profile persistence
  97  |   await page.getByRole("button", { name: /sign out/i }).click();
  98  |   await expect(page).toHaveURL(/\/login/, { timeout: 10_000 });
  99  |   await page.getByLabel(/email/i).fill(email);
  100 |   await page.getByLabel(/^password$/i).fill(password);
  101 |   await page.getByRole("button", { name: /sign in/i }).click();
  102 |   await expect(page).toHaveURL(/\/genie/, { timeout: 10_000 });
  103 |   await page.goto(`${WEB_URL}/profile`, { waitUntil: "domcontentloaded" });
  104 |   await page.locator("#prof-address").fill("22 G42 Ave, Bengaluru");
  105 |   await page.locator("#prof-budget").fill("400");
  106 |   await page.getByRole("button", { name: /save changes/i }).click();
  107 |   await expect(page.getByText(/profile updated/i)).toBeVisible({ timeout: 10_000 });
  108 |   await page.reload({ waitUntil: "domcontentloaded" });
  109 |   rec("login_and_profile_persist", (await page.locator("#prof-address").inputValue()) === "22 G42 Ave, Bengaluru");
  110 | 
  111 |   // 5. Discovery, filters & menu
  112 |   await page.goto(`${WEB_URL}/restaurants`, { waitUntil: "domcontentloaded" });
  113 |   await page.getByLabel("Filter by minimum rating").selectOption("4");
  114 |   await page.getByLabel("Filter by open status").selectOption("open");
  115 |   await page.waitForTimeout(500);
  116 |   const restCards = await page.locator('a[href^="/restaurants/R"]').count();
  117 |   await page.goto(`${WEB_URL}/restaurants/R001`, { waitUntil: "domcontentloaded" });
  118 |   await expect(page.getByText(/Mysore Masala Dosa/i).first()).toBeVisible({ timeout: 10_000 });
  119 |   rec("discovery_filters_and_menu", restCards > 0, `cards=${restCards}`);
  120 | 
  121 |   // 6. Cart, checkout, confirmation, replay block & Nginx reverse-proxy SSE
  122 |   const checkoutRes = await page.evaluate(async (baseUrl) => {
  123 |     const csrf = decodeURIComponent(
  124 |       document.cookie.split(";").map((s) => s.trim()).find((s) => s.startsWith("twiggy_csrf_token="))?.split("=").slice(1).join("=") || "",
  125 |     );
  126 |     const headers: Record<string, string> = { "Content-Type": "application/json", "X-CSRF-Token": csrf };
  127 |     const r1 = await fetch(`${baseUrl}/api/cart/items`, { method: "POST", credentials: "include", headers, body: JSON.stringify({ dish_id: "D0001", quantity: 1 }) });
  128 |     const prev = await (await fetch(`${baseUrl}/api/checkout/preview`, { method: "POST", credentials: "include", headers, body: "{}" })).json();
  129 |     const placed = await (await fetch(`${baseUrl}/api/checkout/place-order`, { method: "POST", credentials: "include", headers, body: JSON.stringify({ confirmation_id: prev.confirmation_id }) })).json();
  130 |     const replay = await fetch(`${baseUrl}/api/checkout/place-order`, { method: "POST", credentials: "include", headers, body: JSON.stringify({ confirmation_id: prev.confirmation_id }) });
  131 |     const sse = await fetch(`${baseUrl}/api/orders/${placed.id}/events`, { credentials: "include", headers: { Accept: "text/event-stream" } });
  132 |     const reader = sse.body?.getReader();
  133 |     const firstChunk = reader ? new TextDecoder().decode((await reader.read()).value) : "";
  134 |     await reader?.cancel();
  135 |     return { addStatus: r1.status, orderId: placed.id, replayStatus: replay.status, proxySseStatus: sse.status, hasPlaced: firstChunk.includes("PLACED") };
  136 |   }, WEB_URL);
  137 |   rec("cart_checkout_replay_and_nginx_sse_proxy", checkoutRes.addStatus === 201 && checkoutRes.replayStatus === 409 && checkoutRes.proxySseStatus === 200 && checkoutRes.hasPlaced, JSON.stringify(checkoutRes));
  138 | 
  139 |   // 7. Order detail live SSE + offline reconnect -> terminal Completed
  140 |   await page.goto(`${WEB_URL}/orders/${checkoutRes.orderId}`, { waitUntil: "domcontentloaded" });
  141 |   await expect(page.getByTestId("order-stream-state")).toHaveText(/Live|Completed/, { timeout: 10_000 });
  142 |   await context.setOffline(true);
  143 |   await page.waitForTimeout(1000);
  144 |   await context.setOffline(false);
  145 |   await expect(page.getByTestId("order-stream-state")).toHaveText(/Completed/, { timeout: 35_000 });
  146 |   rec("order_detail_live_sse_reconnect_terminal", true, `sse_urls=${sseUrls.length}`);
  147 | 
  148 |   // 8. Token leak, direct-DB/MCP, console & page errors
  149 |   const noLeak = sseUrls.every((u) => !u.includes("token=") && !u.includes("eyJ"));
  150 |   rec("no_token_in_sse_url", noLeak, `count=${sseUrls.length}`);
  151 |   rec("no_direct_db_or_mcp", forbidden.length === 0, forbidden.join(","));
  152 |   rec("zero_page_errors", pageErrors.length === 0, pageErrors.join(" | "));
  153 |   rec("zero_console_errors", consoleErrors.length === 0, consoleErrors.slice(0, 3).join(" | "));
  154 | 
  155 |   const summary = {
  156 |     executed_at: new Date().toISOString(),
  157 |     email,
  158 |     total: checks.length,
  159 |     passed: checks.filter((c) => c.status === "PASS").length,
  160 |     failed: checks.filter((c) => c.status === "FAIL").length,
  161 |     checks,
  162 |   };
  163 |   fs.writeFileSync(path.join(OUT_DIR, "results.json"), JSON.stringify(summary, null, 2), "utf-8");
> 164 |   expect(summary.failed, JSON.stringify(checks.filter((c) => c.status === "FAIL"))).toBe(0);
      |                                                                                     ^ Error: [{"step":"sonner_toast_clears_header","status":"FAIL","detail":"toastTop=49.036537170410156, headerBottom=56"},{"step":"zero_console_errors","status":"FAIL","detail":"Failed to load resource: the server responded with a status of 401 (Unauthorized) | Failed to load resource: the server responded with a status of 401 (Unauthorized) | Failed to load resource: the server responded with a status of 409 (Conflict)"}]
  165 | });
  166 | 
```