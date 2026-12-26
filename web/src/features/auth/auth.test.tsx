import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { LoginPage } from "./LoginPage";
import { ProtectedRoute } from "@/components/layout/ProtectedRoute";
import { useAuthStore } from "@/stores/authStore";

describe("Authentication and protected routes", () => {
  beforeEach(() => {
    useAuthStore.getState().clearSession();
    vi.restoreAllMocks();
  });

  it("redirects unauthenticated access to /login", () => {
    render(
      <MemoryRouter initialEntries={["/genie"]}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route element={<ProtectedRoute />}>
            <Route path="/genie" element={<div>Protected Genie</div>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    );

    expect(screen.getByRole("heading", { name: /Sign in to Twiggy Genie/i })).toBeInTheDocument();
    expect(screen.queryByText("Protected Genie")).not.toBeInTheDocument();
  });

  it("shows API error on invalid credentials and stores JWT only in sessionStorage on success", async () => {
    const user = userEvent.setup();
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            error: { code: "INVALID_CREDENTIALS", message: "Invalid email or password." },
          }),
          { status: 401, headers: { "Content-Type": "application/json" } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            access_token: "jwt.test.token",
            token_type: "bearer",
            expires_at: new Date(Date.now() + 3600_000).toISOString(),
            user: {
              id: "u1",
              name: "Asha Rao",
              email: "asha@example.com",
              is_active: true,
              created_at: new Date().toISOString(),
              profile: {
                phone: null,
                default_address: "MG Road",
                city: "Bengaluru",
                lat: null,
                lng: null,
                diet: "veg",
                allergens: ["peanut"],
                default_budget: 500,
                updated_at: new Date().toISOString(),
              },
            },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );

    render(
      <MemoryRouter initialEntries={["/login"]}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/genie" element={<div>Genie Dashboard</div>} />
        </Routes>
      </MemoryRouter>,
    );

    await user.type(screen.getByLabelText(/Email/i), "asha@example.com");
    await user.type(screen.getByLabelText(/^Password$/i), "WrongPass!");
    await user.click(screen.getByRole("button", { name: /^Sign in$/i }));

    expect(await screen.findByText(/Invalid email or password/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /^Sign in$/i }));
    await waitFor(() => {
      expect(screen.getByText("Genie Dashboard")).toBeInTheDocument();
    });
    expect(fetchMock).toHaveBeenCalledTimes(2);
    // Raw JWT must NOT be persisted in sessionStorage or localStorage (HttpOnly cookie handles reload auth).
    const stored = sessionStorage.getItem("twiggy_genie_session") || "";
    expect(stored).not.toContain("jwt.test.token");
    expect(stored).toContain("asha@example.com");
    expect(localStorage.getItem("twiggy_genie_session")).toBeNull();
  });
});
