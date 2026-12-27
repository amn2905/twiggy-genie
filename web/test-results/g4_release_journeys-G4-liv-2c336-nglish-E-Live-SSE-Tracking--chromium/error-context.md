# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: g4_release_journeys.spec.ts >> G4 live browser E2E: Journeys A (New User), B (Discovery), C (Cart/Checkout/Guardrails), D (Genie+Hinglish), E (Live SSE Tracking)
- Location: e2e\g4_release_journeys.spec.ts:16:1

# Error details

```
Error: [{"journey":"D","step":"genie_english_order_status","status":"FAIL","detail":"BLOCKED: Gemini HTTP 429 PROVIDER_RATE_LIMITED"},{"journey":"D","step":"genie_hinglish_discovery","status":"FAIL","detail":"BLOCKED: Gemini HTTP 429 PROVIDER_RATE_LIMITED"}]

expect(received).toBe(expected) // Object.is equality

Expected: 0
Received: 2
```

# Page snapshot

```yaml
- generic [ref=f8e2]:
  - generic [ref=f8e3]:
    - complementary [ref=f8e4]:
      - generic [ref=f8e5]:
        - link "Twiggy Genie" [ref=f8e7] [cursor=pointer]:
          - /url: /
        - button "New conversation" [ref=f8e16] [cursor=pointer]
        - generic [ref=f8e18]:
          - generic [ref=f8e19]:
            - paragraph [ref=f8e20]: Recent conversations
            - list [ref=f8e21]:
              - listitem [ref=f8e22]:
                - button "Show me my latest order status just now" [ref=f8e23] [cursor=pointer]:
                  - generic [ref=f8e26]:
                    - generic [ref=f8e27]: Show me my latest order status
                    - generic [ref=f8e28]: just now
                - generic [ref=f8e29]:
                  - button "Rename Show me my latest order status" [ref=f8e30] [cursor=pointer]
                  - button "Delete Show me my latest order status" [ref=f8e34] [cursor=pointer]
          - navigation "Workspace navigation" [ref=f8e38]:
            - link "Restaurant discovery" [ref=f8e39] [cursor=pointer]:
              - /url: /restaurants
            - link "Group orders" [ref=f8e43] [cursor=pointer]:
              - /url: /groups
            - link "Order history" [ref=f8e49] [cursor=pointer]:
              - /url: /orders
            - link "Preferences & profile" [ref=f8e54] [cursor=pointer]:
              - /url: /profile
            - link "Settings" [ref=f8e58] [cursor=pointer]:
              - /url: /settings
        - generic [ref=f8e63]:
          - generic [ref=f8e64]:
            - paragraph [ref=f8e65]: G4 Release Tester
            - paragraph [ref=f8e66]: Vegetarian · ₹400
          - button "Sign out" [ref=f8e67] [cursor=pointer]
    - main [ref=f8e71]:
      - generic [ref=f8e72]:
        - generic [ref=f8e75]:
          - heading "Genie Assistant" [level=1] [ref=f8e76]
          - generic [ref=f8e77]: Vegetarian
        - generic [ref=f8e78]:
          - group "Interaction mode" [ref=f8e79]:
            - button "Text" [pressed] [ref=f8e80] [cursor=pointer]
            - button "Voice" [ref=f8e84] [cursor=pointer]
          - combobox "Conversation language" [ref=f8e87]:
            - option "Auto" [selected]
            - option "English"
            - option "हिंदी"
            - option "Hinglish"
      - generic [ref=f8e90]:
        - paragraph [ref=f8e93]: Show me my latest order status
        - alert [ref=f8e95]: The AI model provider is currently rate-limited. Please try again shortly.
        - generic [ref=f8e101]:
          - paragraph [ref=f8e103]: The AI model provider is currently rate-limited. Please try again shortly.
          - generic [ref=f8e104]:
            - button "Listen to response" [ref=f8e105] [cursor=pointer]: Listen
            - button "Mute speech" [ref=f8e110] [cursor=pointer]
            - button "Speech settings" [ref=f8e115] [cursor=pointer]
        - paragraph [ref=f8e121]: Yaar kuch veg South Indian options batao budget ke andar
        - alert [ref=f8e123]: The AI model provider is currently rate-limited. Please try again shortly.
        - generic [ref=f8e129]:
          - paragraph [ref=f8e131]: The AI model provider is currently rate-limited. Please try again shortly.
          - generic [ref=f8e132]:
            - button "Listen to response" [ref=f8e133] [cursor=pointer]: Listen
            - button "Mute speech" [ref=f8e138] [cursor=pointer]
            - button "Speech settings" [ref=f8e143] [cursor=pointer]
      - generic [ref=f8e149]:
        - button "Start voice input" [ref=f8e150] [cursor=pointer]
        - textbox "Message Genie" [ref=f8e154]:
          - /placeholder: Ask Genie in English, Hindi, or Hinglish—or tap the mic to speak...
        - button "Send message" [disabled]
    - complementary [ref=f8e155]:
      - generic [ref=f8e156]:
        - heading "Live Cart" [level=2] [ref=f8e162]
        - generic [ref=f8e163]:
          - paragraph [ref=f8e168]: Your cart is empty
          - paragraph [ref=f8e169]: Ask Genie for recommendations or browse restaurants to add dietary-checked dishes.
  - region "Notifications alt+T":
    - list:
      - listitem [ref=f8e170]:
        - generic [ref=f8e174]: The AI model provider is currently rate-limited. Please try again shortly.
```

# Test source

```ts
  180 |       addSafe.placeStatus === 201 &&
  181 |       addSafe.replayStatus === 409,
  182 |     JSON.stringify(addSafe),
  183 |   );
  184 | 
  185 |   // ===================== JOURNEY E: LIVE ORDER TRACKING (DETAIL + RECONNECT + TERMINAL) =====================
  186 |   await page.goto(`${WEB_URL}/orders/${createdOrderId}`, { waitUntil: "domcontentloaded" });
  187 |   const streamBadge = page.getByTestId("order-stream-state");
  188 |   await expect(streamBadge).toBeVisible({ timeout: 10_000 });
  189 |   // Wait for Live (real authenticated Fetch-SSE) — never use waitUntil: networkidle on SSE streams!
  190 |   await expect(streamBadge).toHaveText(/Live|Completed/, { timeout: 10_000 });
  191 |   const firstBadge = await streamBadge.textContent();
  192 |   rec("E", "order_detail_sse_connected", firstBadge === "Live" || firstBadge === "Completed", `state=${firstBadge}, sse_urls=${sseUrlsSeen.length}`);
  193 | 
  194 |   // Verify NO JWT leaked in SSE URL query string
  195 |   const sseClean = sseUrlsSeen.length > 0 && sseUrlsSeen.every((u) => !u.includes("token=") && !u.includes("eyJ"));
  196 |   rec("E", "sse_url_no_token_leak", sseClean, `urls=${sseUrlsSeen.join(",")}`);
  197 | 
  198 |   // Screenshot while LIVE (or before completed)
  199 |   await page.screenshot({ path: path.join(OUT_DIR, "journey_e_order_live.png"), fullPage: false });
  200 | 
  201 |   // Wait until simulator reaches DELIVERED automatically (no manual refresh!)
  202 |   await expect(page.getByTestId("order-stream-state")).toHaveText(/Completed/, { timeout: 35_000 });
  203 |   rec("E", "order_detail_reaches_delivered_and_closes", true, "Completed badge rendered automatically");
  204 |   await page.screenshot({ path: path.join(OUT_DIR, "journey_e_order_delivered.png"), fullPage: false });
  205 | 
  206 |   // Reload to verify authoritative status reconciliation
  207 |   await page.reload({ waitUntil: "domcontentloaded" });
  208 |   await expect(page.getByText(/Order items/i)).toBeVisible({ timeout: 10_000 });
  209 |   await expect(page.getByTestId("order-stream-state")).toHaveText(/Completed/, { timeout: 10_000 });
  210 |   rec("E", "reload_authoritative_reconciliation", true, "Delivered persisted after reload");
  211 | 
  212 |   // Test real offline -> reconnect -> recovery on a fresh order (use domcontentloaded so we catch Live!)
  213 |   const order2 = await page.evaluate(async (apiUrl) => {
  214 |     const csrf = document.cookie.split(";").map((s) => s.trim()).find((s) => s.startsWith("twiggy_csrf_token="))?.split("=").slice(1).join("=") || "";
  215 |     const headers: Record<string, string> = { "Content-Type": "application/json", "X-CSRF-Token": decodeURIComponent(csrf) };
  216 |     await fetch(`${apiUrl}/api/cart/items`, { method: "POST", credentials: "include", headers, body: JSON.stringify({ dish_id: "D0001", quantity: 1 }) });
  217 |     const prev = await (await fetch(`${apiUrl}/api/checkout/preview`, { method: "POST", credentials: "include", headers, body: "{}" })).json();
  218 |     const placed = await (await fetch(`${apiUrl}/api/checkout/place-order`, { method: "POST", credentials: "include", headers, body: JSON.stringify({ confirmation_id: prev.confirmation_id }) })).json();
  219 |     return placed.id as string;
  220 |   }, API_URL);
  221 |   await page.goto(`${WEB_URL}/orders/${order2}`, { waitUntil: "domcontentloaded" });
  222 |   await expect(page.getByTestId("order-stream-state")).toHaveText(/Live/, { timeout: 10_000 });
  223 |   await context.setOffline(true);
  224 |   await page.waitForTimeout(1200);
  225 |   await context.setOffline(false);
  226 |   await expect(page.getByTestId("order-stream-state")).toHaveText(/Live|Reconnecting|Completed/, { timeout: 15_000 });
  227 |   await expect(page.getByTestId("order-stream-state")).toHaveText(/Completed/, { timeout: 35_000 });
  228 |   rec("E", "offline_reconnect_and_recovery", true, `order2=${order2}`);
  229 | 
  230 |   // Verify a real UI navigation to /orders shows our placed order AND chat OrderStatusCard renders on Genie
  231 |   await page.goto(`${WEB_URL}/genie`, { waitUntil: "networkidle" });
  232 |   const input = page.getByLabel("Message Genie");
  233 |   const sendBtn = page.getByRole("button", { name: /Send message/i });
  234 |   await expect(input).toBeVisible({ timeout: 10_000 });
  235 | 
  236 |   // English natural-language order status query (invokes real MCP track_order!)
  237 |   await input.fill("Show me my latest order status");
  238 |   await sendBtn.click();
  239 |   await expect(input).toBeEnabled({ timeout: 60_000 });
  240 |   await page.waitForTimeout(800);
  241 |   const genieText1 = await page.locator("main").innerText();
  242 |   const rateLimited1 = /rate-limited|quota/i.test(genieText1);
  243 |   const chatCardCount = await page.getByTestId("chat-order-status-card").count();
  244 |   checks.push({
  245 |     journey: "D",
  246 |     step: "genie_english_order_status",
  247 |     status: rateLimited1 ? "FAIL" : /TWG-|delivered|accepted|preparing|placed/i.test(genieText1) ? "PASS" : "FAIL",
  248 |     detail: rateLimited1 ? "BLOCKED: Gemini HTTP 429 PROVIDER_RATE_LIMITED" : `chat_order_cards=${chatCardCount}`,
  249 |   });
  250 | 
  251 |   // Hinglish discovery query
  252 |   await input.fill("Yaar kuch veg South Indian options batao budget ke andar");
  253 |   await sendBtn.click();
  254 |   await expect(input).toBeEnabled({ timeout: 60_000 });
  255 |   await page.waitForTimeout(800);
  256 |   const genieText2 = await page.locator("main").innerText();
  257 |   const rateLimited2 = (genieText2.match(/rate-limited|quota/gi) || []).length > (genieText1.match(/rate-limited|quota/gi) || []).length;
  258 |   checks.push({
  259 |     journey: "D",
  260 |     step: "genie_hinglish_discovery",
  261 |     status: rateLimited2 ? "FAIL" : genieText2.length > genieText1.length + 20 ? "PASS" : "FAIL",
  262 |     detail: rateLimited2 ? "BLOCKED: Gemini HTTP 429 PROVIDER_RATE_LIMITED" : "Hinglish turn completed",
  263 |   });
  264 |   await page.screenshot({ path: path.join(OUT_DIR, "journey_d_genie_chat.png"), fullPage: false });
  265 | 
  266 |   // Check forbidden requests & uncaught console page errors
  267 |   rec("SEC", "no_direct_db_or_mcp_calls", forbiddenRequests.length === 0, forbiddenRequests.join(","));
  268 |   rec("SEC", "zero_uncaught_page_errors", pageErrors.length === 0, pageErrors.join(" | "));
  269 | 
  270 |   const summary = {
  271 |     executed_at: new Date().toISOString(),
  272 |     web_url: WEB_URL,
  273 |     total_checks: checks.length,
  274 |     passed: checks.filter((c) => c.status === "PASS").length,
  275 |     failed: checks.filter((c) => c.status === "FAIL").length,
  276 |     synthetic_user_email: createdUserEmail,
  277 |     checks,
  278 |   };
  279 |   recordJson("results.json", summary);
> 280 |   expect(summary.failed, JSON.stringify(checks.filter((c) => c.status === "FAIL"))).toBe(0);
      |                                                                                     ^ Error: [{"journey":"D","step":"genie_english_order_status","status":"FAIL","detail":"BLOCKED: Gemini HTTP 429 PROVIDER_RATE_LIMITED"},{"journey":"D","step":"genie_hinglish_discovery","status":"FAIL","detail":"BLOCKED: Gemini HTTP 429 PROVIDER_RATE_LIMITED"}]
  281 | });
  282 | 
```