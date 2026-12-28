import { useEffect, type ReactNode } from "react";
import { GoogleOAuthProvider } from "@react-oauth/google";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Toaster } from "sonner";
import { useAuthStore } from "@/stores/authStore";
import { authApi } from "@/lib/api/auth";
import { ApiClientError } from "@/lib/api/client";
import { env } from "@/lib/env";

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 20_000,
      refetchOnWindowFocus: false,
    },
  },
});

function SessionHydrator({ children }: { children: ReactNode }) {
  const token = useAuthStore((s) => s.token);
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  const setUser = useAuthStore((s) => s.setUser);
  const clearSession = useAuthStore((s) => s.clearSession);

  useEffect(() => {
    if (!token) return;
    if (!isAuthenticated()) {
      clearSession();
      queryClient.clear();
      return;
    }
    let cancelled = false;
    authApi
      .me()
      .then((user) => {
        if (!cancelled) setUser(user);
      })
      .catch((err) => {
        // Only wipe session on an authoritative 401 from the backend; never on aborted navigations.
        if (!cancelled && err instanceof ApiClientError && err.status === 401) {
          clearSession();
          queryClient.clear();
        }
      });
    return () => {
      cancelled = true;
    };
  }, [token, isAuthenticated, setUser, clearSession]);

  return <>{children}</>;
}

export function AppProviders({ children }: { children: ReactNode }) {
  const inner = (
    <QueryClientProvider client={queryClient}>
      <SessionHydrator>{children}</SessionHydrator>
      <Toaster
        position="top-right"
        offset={{ top: 72, right: 16 }}
        mobileOffset={{ top: 128, left: 16, right: 16 }}
        richColors
        toastOptions={{
          className: "rounded-xl font-sans",
        }}
      />
    </QueryClientProvider>
  );

  // Only load Google Identity Services when VITE_GOOGLE_CLIENT_ID is explicitly configured.
  if (!env.googleClientId) {
    return inner;
  }
  return <GoogleOAuthProvider clientId={env.googleClientId}>{inner}</GoogleOAuthProvider>;
}
