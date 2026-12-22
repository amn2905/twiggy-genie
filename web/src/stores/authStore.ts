import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";
import type { UserResponse } from "@/types/api";
import { isJwtExpired } from "@/lib/utils";

interface AuthState {
  token: string | null;
  expiresAt: string | null;
  user: UserResponse | null;
  onboardingCompleted: boolean;
  setSession: (payload: {
    access_token: string;
    expires_at: string;
    user: UserResponse;
    needsOnboarding?: boolean;
  }) => void;
  setUser: (user: UserResponse) => void;
  completeOnboarding: () => void;
  clearSession: () => void;
  isAuthenticated: () => boolean;
}

/**
 * Stores the short-lived Commerce API JWT strictly in `sessionStorage`
 * (never persistent browser storage, never passwords, never raw MCP tokens).
 * Cleared immediately on tab close, logout, or 401 expiry.
 */
export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      token: null,
      expiresAt: null,
      user: null,
      onboardingCompleted: true,
      setSession: ({ access_token, expires_at, user, needsOnboarding = false }) =>
        set({
          token: access_token,
          expiresAt: expires_at,
          user,
          onboardingCompleted: !needsOnboarding,
        }),
      setUser: (user) => set({ user }),
      completeOnboarding: () => set({ onboardingCompleted: true }),
      clearSession: () =>
        set({
          token: null,
          expiresAt: null,
          user: null,
          onboardingCompleted: true,
        }),
      isAuthenticated: () => {
        const { token, expiresAt } = get();
        if (!token || isJwtExpired(expiresAt)) return false;
        return true;
      },
    }),
    {
      name: "twiggy_genie_session",
      storage: createJSONStorage(() => sessionStorage),
      partialize: (state) => ({
        token: state.token,
        expiresAt: state.expiresAt,
        user: state.user,
        onboardingCompleted: state.onboardingCompleted,
      }),
    },
  ),
);
