import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Check, Loader2, ShieldAlert, ShieldCheck, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { BrandLogo } from "@/components/common/BrandLogo";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { profileApi } from "@/lib/api/profile";
import { ApiClientError } from "@/lib/api/client";
import { DIET_OPTIONS, KNOWN_ALLERGENS, KNOWN_CITIES, cn } from "@/lib/utils";
import { useAuthStore } from "@/stores/authStore";
import type { DietType } from "@/types/api";

export function OnboardingPage() {
  const navigate = useNavigate();
  const user = useAuthStore((s) => s.user);
  const setUser = useAuthStore((s) => s.setUser);
  const completeOnboarding = useAuthStore((s) => s.completeOnboarding);

  const [name, setName] = useState(user?.name ?? "");
  const [city, setCity] = useState(user?.profile.city ?? "Bengaluru");
  const [address, setAddress] = useState(user?.profile.default_address ?? "");
  const [diet, setDiet] = useState<DietType>(user?.profile.diet ?? "veg");
  const [allergens, setAllergens] = useState<string[]>(user?.profile.allergens ?? []);
  const [budget, setBudget] = useState(
    user?.profile.default_budget ? String(user.profile.default_budget) : "",
  );
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function toggleAllergen(val: string) {
    setAllergens((prev) =>
      prev.includes(val) ? prev.filter((item) => item !== val) : [...prev, val],
    );
  }

  async function handleFinish() {
    setError(null);
    let parsedBudget: number | null = null;
    if (budget.trim() !== "") {
      const n = Number(budget);
      if (!Number.isInteger(n) || n <= 0) {
        setError("Default budget must be a positive whole rupee amount.");
        return;
      }
      parsedBudget = n;
    }

    setSaving(true);
    try {
      const updated = await profileApi.update({
        name: name.trim() || undefined,
        city,
        default_address: address.trim() || null,
        diet,
        allergens,
        default_budget: parsedBudget,
      });
      setUser(updated);
      completeOnboarding();
      toast.success("Preferences saved. Ready to order with Genie!");
      navigate("/genie", { replace: true });
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err.message
          : "Could not save your preferences.",
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="min-h-screen bg-cream px-4 py-8 sm:py-12">
      <div className="mx-auto max-w-2xl space-y-6">
        <div className="flex items-center justify-between">
          <BrandLogo size="sm" />
          <span className="rounded-full bg-brand-100 px-3 py-1 text-xs font-semibold text-brand-700">
            Quick setup
          </span>
        </div>

        <Card className="border-line shadow-card">
          <CardHeader>
            <CardTitle className="text-2xl font-bold tracking-tight">
              Confirm your food safety profile
            </CardTitle>
            <CardDescription>
              Genie reads these saved settings before recommending dishes, and our backend blocks incompatible items before they ever enter your cart.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-5">
            {error ? (
              <div
                role="alert"
                className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-danger"
              >
                {error}
              </div>
            ) : null}

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="ob-name">Name</Label>
                <Input id="ob-name" value={name} onChange={(e) => setName(e.target.value)} />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="ob-city">City</Label>
                <select
                  id="ob-city"
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  className="flex h-10 w-full rounded-xl border border-line bg-surface px-3.5 py-2 text-sm text-ink focus-visible:border-brand-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500/20"
                >
                  {KNOWN_CITIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-3">
              <div className="space-y-1.5 sm:col-span-2">
                <Label htmlFor="ob-address">Delivery address</Label>
                <Input
                  id="ob-address"
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  placeholder="Flat, street, area"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="ob-budget">Default budget (₹)</Label>
                <Input
                  id="ob-budget"
                  type="number"
                  min={1}
                  value={budget}
                  onChange={(e) => setBudget(e.target.value)}
                  placeholder="500"
                />
              </div>
            </div>

            <div className="space-y-2">
              <Label>Dietary preference</Label>
              <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                {DIET_OPTIONS.map((opt) => (
                  <button
                    key={opt.value}
                    type="button"
                    onClick={() => setDiet(opt.value)}
                    className={cn(
                      "rounded-xl border px-3 py-2.5 text-left transition-colors",
                      diet === opt.value
                        ? "border-brand-500 bg-brand-50 text-brand-700"
                        : "border-line bg-surface text-ink hover:border-brand-200",
                    )}
                  >
                    <div className="text-sm font-semibold">{opt.label}</div>
                    <div className="mt-0.5 text-[11px] text-ink-muted">{opt.hint}</div>
                  </button>
                ))}
              </div>
            </div>

            <div className="space-y-2">
              <Label>Allergens</Label>
              <div className="flex flex-wrap gap-2">
                {KNOWN_ALLERGENS.map((item) => {
                  const active = allergens.includes(item.value);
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

            <div className="grid gap-3 sm:grid-cols-2">
              <div className="flex gap-2.5 rounded-xl border border-amber-200 bg-amber-50/70 p-3.5 text-xs text-ink">
                <ShieldAlert className="h-4 w-4 shrink-0 text-warning mt-0.5" />
                <p>
                  <strong>Conservative allergen safety:</strong> If a dish has missing or unknown allergen metadata, it is never treated as safe and is blocked when you have allergen restrictions.
                </p>
              </div>
              <div className="flex gap-2.5 rounded-xl border border-green-200 bg-green-50/70 p-3.5 text-xs text-ink">
                <ShieldCheck className="h-4 w-4 shrink-0 text-success mt-0.5" />
                <p>
                  <strong>Your privacy:</strong> Your dietary preferences and address are stored only to validate your orders and are never shared across accounts.
                </p>
              </div>
            </div>

            <Button className="w-full" size="lg" onClick={handleFinish} disabled={saving}>
              {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
              Finish setup & enter Genie
            </Button>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
