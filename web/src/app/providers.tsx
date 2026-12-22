import { useEffect, type ReactNode } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Toaster } from "sonner";
import { useAuthStore } from "@/stores/authStore";
import { authApi } from "@/lib/api/auth";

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
      .catch(() => {
        if (!cancelled) {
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
  return (
    <QueryClientProvider client={queryClient}>
      <SessionHydrator>{children}</SessionHydrator>
      <Toaster
        position="top-right"
        richColors
        toastOptions={{
          className: "rounded-xl font-sans",
        }}
      />
    </QueryClientProvider>
  );
}
