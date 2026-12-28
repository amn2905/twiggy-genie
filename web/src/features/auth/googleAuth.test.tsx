import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { useAuthStore } from "@/stores/authStore";

const envMock = vi.hoisted(() => ({
  commerceApiUrl: "http://localhost:8000",
  genieAgentUrl: "http://localhost:8002",
  sttEndpoint: "",
  googleClientId: "",
}));

vi.mock("@/lib/env", () => ({ env: envMock }));

vi.mock("@react-oauth/google", () => ({
  GoogleOAuthProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
  GoogleLogin: ({ onSuccess }: { onSuccess: (r: { credential: string }) => void }) => (
    <button
      type="button"
      onClick={() => onSuccess({ credential: "mock-google-id-token" })}
    >
      Continue with Google
    </button>
  ),
}));

import { LoginPage } from "./LoginPage";

describe("Google Sign-In integration", () => {
  beforeEach(() => {
    envMock.googleClientId = "";
    useAuthStore.getState().clearSession();
    vi.restoreAllMocks();
  });

  it("hides Google button gracefully when VITE_GOOGLE_CLIENT_ID is unset", () => {
    render(
      <MemoryRouter initialEntries={["/login"]}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
        </Routes>
      </MemoryRouter>,
    );
    expect(screen.getByRole("button", { name: /^Sign in$/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Continue with Google/i })).not.toBeInTheDocument();
  });

  it("sends credential to POST /api/auth/google, stores session, and redirects to /genie", async () => {
    envMock.googleClientId = "test-client.apps.googleusercontent.com";
    const user = userEvent.setup();
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          access_token: "jwt.google.token",
          token_type: "bearer",
          expires_at: new Date(Date.now() + 3600_000).toISOString(),
          user: {
            id: "g-user-1",
            name: "Priya Nair",
            email: "priya@example.com",
            is_active: true,
            created_at: new Date().toISOString(),
            profile: {
              phone: null,
              default_address: null,
              city: null,
              lat: null,
              lng: null,
              diet: "veg",
              allergens: [],
              default_budget: null,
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
          <Route path="/genie" element={<div>Genie Home</div>} />
        </Routes>
      </MemoryRouter>,
    );

    await user.click(screen.getByRole("button", { name: /Continue with Google/i }));

    await waitFor(() => {
      expect(screen.getByText("Genie Home")).toBeInTheDocument();
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0];
    expect(String(url)).toBe("http://localhost:8000/api/auth/google");
    expect(init?.method).toBe("POST");
    expect(JSON.parse(String(init?.body))).toEqual({ credential: "mock-google-id-token" });
    expect(useAuthStore.getState().token).toBe("jwt.google.token");
    expect(useAuthStore.getState().user?.email).toBe("priya@example.com");
  });
});
