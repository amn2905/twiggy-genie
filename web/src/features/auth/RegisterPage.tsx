import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Check, Eye, EyeOff, Loader2 } from "lucide-react";
import { toast } from "sonner";
import { BrandLogo } from "@/components/common/BrandLogo";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { authApi } from "@/lib/api/auth";
import { ApiClientError } from "@/lib/api/client";
import { DIET_OPTIONS, KNOWN_ALLERGENS, KNOWN_CITIES, cn } from "@/lib/utils";
import { useAuthStore } from "@/stores/authStore";
import type { DietType } from "@/types/api";
import { GoogleSignInButton } from "./GoogleSignInButton";

const registerSchema = z.object({
  name: z.string().trim().min(1, "Full name is required.").max(120),
  email: z.string().trim().email("Enter a valid email address."),
  password: z.string().min(8, "Password must be at least 8 characters.").max(128),
  city: z.string().trim().min(1, "Select or enter your city.").max(64),
  delivery_address: z.string().trim().max(500).optional(),
  diet: z.enum(["veg", "nonveg", "jain", "eggetarian"]),
  default_budget: z.string().optional(),
});

type RegisterValues = z.infer<typeof registerSchema>;

export function RegisterPage() {
  const navigate = useNavigate();
  const setSession = useAuthStore((s) => s.setSession);
  const [showPassword, setShowPassword] = useState(false);
  const [selectedAllergens, setSelectedAllergens] = useState<string[]>([]);
  const [apiError, setApiError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    setValue,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<RegisterValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      name: "",
      email: "",
      password: "",
      city: "Bengaluru",
      delivery_address: "",
      diet: "veg",
      default_budget: "500",
    },
  });

  const diet = watch("diet");

  function toggleAllergen(value: string) {
    setSelectedAllergens((prev) =>
      prev.includes(value) ? prev.filter((item) => item !== value) : [...prev, value],
    );
  }

  async function onSubmit(values: RegisterValues) {
    setApiError(null);
    const budgetRaw = values.default_budget?.trim() ?? "";
    let parsedBudget: number | null = null;
    if (budgetRaw !== "") {
      const n = Number(budgetRaw);
      if (!Number.isInteger(n) || n <= 0) {
        setApiError("Default budget must be a positive whole rupee amount.");
        return;
      }
      parsedBudget = n;
    }

    try {
      const res = await authApi.register({
        name: values.name,
        email: values.email,
        password: values.password,
        city: values.city,
        delivery_address: values.delivery_address?.trim() || null,
        diet: values.diet as DietType,
        allergens: selectedAllergens,
        default_budget: parsedBudget,
      });
      setSession({
        access_token: res.access_token,
        expires_at: res.expires_at,
        user: res.user,
        needsOnboarding: true,
      });
      toast.success("Account created! Let's review your safety preferences.");
      navigate("/onboarding", { replace: true });
    } catch (err) {
      setApiError(
        err instanceof ApiClientError
          ? err.message
          : "Unable to create your account right now.",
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
          <Link to="/login">Sign in</Link>
        </Button>
      </header>

      <main className="flex flex-1 items-center justify-center px-4 py-8">
        <Card className="w-full max-w-2xl border-line shadow-card">
          <CardHeader className="space-y-2 pb-4">
            <h1 className="text-2xl font-bold tracking-tight text-ink">
              Create your Twiggy Genie account
            </h1>
            <CardDescription>
              Set your dietary rules, allergens, and default budget once—our backend enforces them on every order.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit(onSubmit)} className="space-y-5" noValidate>
              {apiError ? (
                <div
                  role="alert"
                  className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-danger"
                >
                  {apiError}
                </div>
              ) : null}

              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor="reg-name">Full name</Label>
                  <Input id="reg-name" placeholder="Asha Rao" {...register("name")} />
                  {errors.name ? <p className="text-xs text-danger">{errors.name.message}</p> : null}
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="reg-email">Email</Label>
                  <Input
                    id="reg-email"
                    type="email"
                    autoComplete="email"
                    placeholder="asha@example.com"
                    {...register("email")}
                  />
                  {errors.email ? <p className="text-xs text-danger">{errors.email.message}</p> : null}
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor="reg-password">Password</Label>
                  <div className="relative">
                    <Input
                      id="reg-password"
                      type={showPassword ? "text" : "password"}
                      autoComplete="new-password"
                      placeholder="Minimum 8 characters"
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
                  {errors.password ? <p className="text-xs text-danger">{errors.password.message}</p> : null}
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="reg-city">City</Label>
                  <select
                    id="reg-city"
                    className="flex h-10 w-full rounded-xl border border-line bg-surface px-3.5 py-2 text-sm text-ink focus-visible:border-brand-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500/20"
                    {...register("city")}
                  >
                    {KNOWN_CITIES.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                  {errors.city ? <p className="text-xs text-danger">{errors.city.message}</p> : null}
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-3">
                <div className="space-y-1.5 sm:col-span-2">
                  <Label htmlFor="reg-address">Delivery address</Label>
                  <Input
                    id="reg-address"
                    placeholder="Flat, street, landmark"
                    {...register("delivery_address")}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="reg-budget">Default budget (₹)</Label>
                  <Input
                    id="reg-budget"
                    type="number"
                    min={1}
                    placeholder="500"
                    {...register("default_budget")}
                  />
                </div>
              </div>

              <div className="space-y-2">
                <Label>Dietary preference</Label>
                <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                  {DIET_OPTIONS.map((opt) => {
                    const active = diet === opt.value;
                    return (
                      <button
                        key={opt.value}
                        type="button"
                        onClick={() => setValue("diet", opt.value)}
                        className={cn(
                          "rounded-xl border px-3 py-2.5 text-left transition-colors",
                          active
                            ? "border-brand-500 bg-brand-50 text-brand-700"
                            : "border-line bg-surface text-ink hover:border-brand-200",
                        )}
                      >
                        <div className="text-sm font-semibold">{opt.label}</div>
                        <div className="mt-0.5 text-[11px] text-ink-muted">{opt.hint}</div>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="space-y-2">
                <Label>Allergens to exclude</Label>
                <div className="flex flex-wrap gap-2">
                  {KNOWN_ALLERGENS.map((item) => {
                    const active = selectedAllergens.includes(item.value);
                    return (
                      <button
                        key={item.value}
                        type="button"
                        onClick={() => toggleAllergen(item.value)}
                        aria-pressed={active}
                        className={cn(
                          "inline-flex items-center gap-1.5 rounded-full border px-3.5 py-1.5 text-xs font-medium transition-colors",
                          active
                            ? "border-danger bg-red-50 text-danger"
                            : "border-line bg-surface text-ink-muted hover:border-brand-200 hover:text-ink",
                        )}
                      >
                        {active ? <Check className="h-3.5 w-3.5" /> : null}
                        {item.label}
                      </button>
                    );
                  })}
                </div>
              </div>

              <Button type="submit" className="w-full" size="lg" disabled={isSubmitting}>
                {isSubmitting ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                Create account & continue
              </Button>
            </form>

            <GoogleSignInButton redirectTo="/genie" onError={setApiError} />

            <p className="mt-5 text-center text-sm text-ink-muted">
              Already have an account?{" "}
              <Link to="/login" className="font-semibold text-brand-600 hover:underline">
                Sign in
              </Link>
            </p>
          </CardContent>
        </Card>
      </main>
    </div>
  );
}
