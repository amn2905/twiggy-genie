import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { GoogleLogin, type CredentialResponse } from "@react-oauth/google";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";
import { authApi } from "@/lib/api/auth";
import { ApiClientError } from "@/lib/api/client";
import { env } from "@/lib/env";
import { useAuthStore } from "@/stores/authStore";

interface GoogleSignInButtonProps {
  redirectTo?: string;
  onError: (message: string | null) => void;
}

export function GoogleSignInButton({
  redirectTo = "/genie",
  onError,
}: GoogleSignInButtonProps) {
  const navigate = useNavigate();
  const setSession = useAuthStore((s) => s.setSession);
  const [submitting, setSubmitting] = useState(false);

  // Gracefully hide Google Sign-In when VITE_GOOGLE_CLIENT_ID is not configured.
  if (!env.googleClientId) {
    return null;
  }

  async function handleSuccess(credentialResponse: CredentialResponse) {
    const credential = credentialResponse.credential?.trim();
    if (!credential) {
      onError("Google did not return a valid credential. Please try again.");
      return;
    }

    onError(null);
    setSubmitting(true);
    try {
      const res = await authApi.googleLogin({ credential });
      setSession({
        access_token: res.access_token,
        expires_at: res.expires_at,
        user: res.user,
        needsOnboarding: false,
      });
      toast.success(`Welcome, ${res.user.name.split(" ")[0]}!`);
      navigate(redirectTo, { replace: true });
    } catch (err) {
      onError(
        err instanceof ApiClientError
          ? err.message
          : "Unable to sign in with Google right now. Please try again.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="mt-4 space-y-4">
      <div className="relative flex items-center">
        <div className="flex-grow border-t border-line" />
        <span className="mx-3 shrink-0 text-xs uppercase tracking-wide text-ink-muted">
          or
        </span>
        <div className="flex-grow border-t border-line" />
      </div>

      <div className="flex min-h-[44px] flex-col items-center justify-center">
        {submitting ? (
          <div className="inline-flex items-center gap-2 text-sm text-ink-muted">
            <Loader2 className="h-4 w-4 animate-spin" />
            <span>Signing in with Google…</span>
          </div>
        ) : (
          <GoogleLogin
            onSuccess={handleSuccess}
            onError={() => onError("Google sign-in was cancelled or failed. Please try again.")}
            text="continue_with"
            theme="outline"
            size="large"
            shape="pill"
          />
        )}
      </div>
    </div>
  );
}
