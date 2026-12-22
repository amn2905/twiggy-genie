import { useEffect, useState } from "react";
import { Check, Loader2, ShieldCheck } from "lucide-react";
import { toast } from "sonner";
import { AppHeader } from "@/components/layout/AppHeader";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { profileApi } from "@/lib/api/profile";
import { ApiClientError } from "@/lib/api/client";
import { DIET_OPTIONS, KNOWN_ALLERGENS, KNOWN_CITIES, cn } from "@/lib/utils";
import { useAuthStore } from "@/stores/authStore";
import type { DietType } from "@/types/api";

export function ProfilePage() {
  const user = useAuthStore((s) => s.user);
  const setUser = useAuthStore((s) => s.setUser);

  const [name, setName] = useState(user?.name ?? "");
  const [phone, setPhone] = useState(user?.profile.phone ?? "");
  const [city, setCity] = useState(user?.profile.city ?? "Bengaluru");
  const [address, setAddress] = useState(user?.profile.default_address ?? "");
  const [diet, setDiet] = useState<DietType>(user?.profile.diet ?? "veg");
  const [allergens, setAllergens] = useState<string[]>(user?.profile.allergens ?? []);
  const [budget, setBudget] = useState(
    user?.profile.default_budget ? String(user.profile.default_budget) : "",
  );
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    setName(user.name);
    setPhone(user.profile.phone ?? "");
    setCity(user.profile.city ?? "Bengaluru");
    setAddress(user.profile.default_address ?? "");
    setDiet(user.profile.diet);
    setAllergens(user.profile.allergens);
    setBudget(user.profile.default_budget ? String(user.profile.default_budget) : "");
  }, [user]);

  function toggleAllergen(val: string) {
    setAllergens((prev) =>
      prev.includes(val) ? prev.filter((item) => item !== val) : [...prev, val],
    );
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (!name.trim()) {
      setError("Name cannot be empty.");
      return;
    }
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
        name: name.trim(),
        phone: phone.trim() || null,
        city,
        default_address: address.trim() || null,
        diet,
        allergens,
        default_budget: parsedBudget,
      });
      setUser(updated);
      toast.success("Profile updated. New safety rules apply immediately.");
    } catch (err) {
      const msg = err instanceof ApiClientError ? err.message : "Failed to save profile.";
      setError(msg);
      toast.error(msg);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="min-h-screen bg-cream">
      <AppHeader />
      <main className="mx-auto max-w-3xl px-4 py-8 sm:px-6 space-y-6">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-ink sm:text-3xl">
            Profile & dietary safety
          </h1>
          <p className="mt-1 text-sm text-ink-muted">
            Changes take effect immediately on future cart additions, order previews, and Genie checks.
          </p>
        </div>

        <Card className="border-line">
          <CardHeader>
            <CardTitle>Personal & delivery details</CardTitle>
            <CardDescription>Signed in as {user?.email}</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSave} className="space-y-5">
              {error ? (
                <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-danger">
                  {error}
                </div>
              ) : null}

              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor="prof-name">Full name</Label>
                  <Input id="prof-name" value={name} onChange={(e) => setName(e.target.value)} />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="prof-email">Email (read-only)</Label>
                  <Input id="prof-email" value={user?.email ?? ""} disabled />
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-3">
                <div className="space-y-1.5">
                  <Label htmlFor="prof-phone">Phone</Label>
                  <Input
                    id="prof-phone"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder="+91..."
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="prof-city">City</Label>
                  <select
                    id="prof-city"
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
                    className="flex h-10 w-full rounded-xl border border-line bg-surface px-3.5 py-2 text-sm text-ink"
                  >
                    {KNOWN_CITIES.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="prof-budget">Default budget (₹)</Label>
                  <Input
                    id="prof-budget"
                    type="number"
                    min={1}
                    value={budget}
                    onChange={(e) => setBudget(e.target.value)}
                    placeholder="No limit"
                  />
                </div>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="prof-address">Default delivery address</Label>
                <Input
                  id="prof-address"
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  placeholder="Flat, street, landmark"
                />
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
                <Label>Allergens to exclude</Label>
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

              <div className="flex items-center justify-between gap-4 border-t border-line pt-4">
                <span className="inline-flex items-center gap-1.5 text-xs text-ink-muted">
                  <ShieldCheck className="h-4 w-4 text-success" />
                  Enforced server-side on every order
                </span>
                <Button type="submit" disabled={saving}>
                  {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                  Save changes
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      </main>
    </div>
  );
}
