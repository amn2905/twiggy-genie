import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Eye, EyeOff, Loader2, ShieldCheck } from "lucide-react";
import { toast } from "sonner";
import { BrandLogo } from "@/components/common/BrandLogo";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { authApi } from "@/lib/api/auth";
import { ApiClientError } from "@/lib/api/client";
import { useAuthStore } from "@/stores/authStore";
import { GoogleSignInButton } from "./GoogleSignInButton";

const loginSchema = z.object({
  email: z.string().trim().email("Enter a valid email address."),
  password: z.string().min(1, "Password is required."),
});

type LoginValues = z.infer<typeof loginSchema>;

export function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const setSession = useAuthStore((s) => s.setSession);
  const [showPassword, setShowPassword] = useState(false);
  const [apiError, setApiError] = useState<string | null>(null);

  const from =
    (location.state as { from?: string } | null)?.from || "/genie";

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "" },
  });

  async function onSubmit(values: LoginValues) {
    setApiError(null);
    try {
      const res = await authApi.login(values);
      setSession({
        access_token: res.access_token,
        expires_at: res.expires_at,
        user: res.user,
        needsOnboarding: false,
      });
      toast.success(`Welcome back, ${res.user.name.split(" ")[0]}!`);
      navigate(from, { replace: true });
    } catch (err) {
      setApiError(
        err instanceof ApiClientError
          ? err.message
          : "Unable to sign in right now. Please try again.",
      );
    }
  }

  return (
    <div className="min-h-screen bg-cream flex flex-col">
      <header className="mx-auto flex h-16 w-full max-w-6xl items-center justify-between px-4 sm:px-6">
        <Link to="/">
          <BrandLogo size="sm" />
        </Link>
        <Button asChild variant="ghost" size="sm">
          <Link to="/register">Create account</Link>
        </Button>
      </header>

      <main className="flex flex-1 items-center justify-center px-4 py-10">
        <Card className="w-full max-w-md border-line shadow-card">
          <CardHeader className="space-y-2 pb-4">
            <h1 className="text-2xl font-bold tracking-tight text-ink">Sign in to Twiggy Genie</h1>
            <CardDescription>
              Access your personal dietary guardrails, live cart, and order history.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
              {apiError ? (
                <div
                  role="alert"
                  className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-danger"
                >
                  {apiError}
                </div>
              ) : null}

              <div className="space-y-1.5">
                <Label htmlFor="login-email">Email</Label>
                <Input
                  id="login-email"
                  type="email"
                  autoComplete="email"
                  placeholder="you@example.com"
                  {...register("email")}
                />
                {errors.email ? (
                  <p className="text-xs text-danger">{errors.email.message}</p>
                ) : null}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="login-password">Password</Label>
                <div className="relative">
                  <Input
                    id="login-password"
                    type={showPassword ? "text" : "password"}
                    autoComplete="current-password"
                    placeholder="Enter your password"
                    className="pr-10"
                    {...register("password")}
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((prev) => !prev)}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-md p-1 text-ink-muted hover:text-ink"
                    aria-label={showPassword ? "Hide password" : "Show password"}
                  >
                    {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
                {errors.password ? (
                  <p className="text-xs text-danger">{errors.password.message}</p>
                ) : null}
              </div>

              <Button type="submit" className="w-full" size="lg" disabled={isSubmitting}>
                {isSubmitting ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                Sign in
              </Button>
            </form>

            <GoogleSignInButton redirectTo={from} onError={setApiError} />

            <div className="mt-5 flex items-center justify-center gap-2 rounded-xl bg-cream px-3 py-2 text-xs text-ink-muted">
              <ShieldCheck className="h-4 w-4 text-success shrink-0" />
              <span>Sessions use short-lived revocable tokens stored only for this tab.</span>
            </div>

            <p className="mt-5 text-center text-sm text-ink-muted">
              New to Twiggy Genie?{" "}
              <Link to="/register" className="font-semibold text-brand-600 hover:underline">
                Create an account
              </Link>
            </p>
          </CardContent>
        </Card>
      </main>
    </div>
  );
}
