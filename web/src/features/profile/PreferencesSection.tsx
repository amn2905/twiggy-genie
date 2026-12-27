import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Brain,
  Check,
  Loader2,
  Pencil,
  RefreshCw,
  ShieldAlert,
  Trash2,
  X,
} from "lucide-react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiClientError } from "@/lib/api/client";
import { preferencesApi } from "@/lib/api/preferences";
import { formatDateTime } from "@/lib/utils";
import type { PreferenceCategory, UserPreferenceItem } from "@/types/api";

const CATEGORY_LABELS: Record<PreferenceCategory, string> = {
  preferred_cuisine: "Preferred cuisine",
  frequent_dish: "Frequently ordered dish",
  preferred_restaurant: "Preferred restaurant",
  typical_spending: "Typical spending",
  preferred_portion: "Preferred portion",
  preferred_spice: "Spice preference",
  preferred_time: "Ordering time",
  explicit_preference: "Food preference",
  disliked_item: "Disliked item",
  avoided_restaurant: "Avoided restaurant",
};

const SOURCE_META: Record<UserPreferenceItem["source"], { label: string; variant: "default" | "success" | "neutral" }> = {
  explicit: { label: "Explicit", variant: "success" },
  order_history: { label: "Order history", variant: "default" },
  inferred: { label: "Inferred", variant: "neutral" },
};

function formatPreferenceValue(pref: UserPreferenceItem): string {
  const v = pref.value;
  if (typeof v.cuisine === "string") return v.cuisine;
  if (typeof v.name === "string") return v.name;
  if (typeof v.item === "string") return v.item;
  if (typeof v.level === "string") return v.level;
  if (typeof v.portion === "string") return v.portion;
  if (typeof v.period === "string") return v.period.replace(/_/g, " ");
  if (typeof v.text === "string") return v.text;
  if (typeof v.max_preferred_inr === "number") return `Up to ₹${v.max_preferred_inr}`;
  if (typeof v.min_inr === "number" && typeof v.max_inr === "number") {
    return `₹${v.min_inr}–₹${v.max_inr}${typeof v.avg_inr === "number" ? ` (avg ₹${v.avg_inr})` : ""}`;
  }
  return Object.values(v)
    .filter((x) => x !== null && x !== undefined)
    .map(String)
    .join(" · ");
}

function buildValueFromInput(category: PreferenceCategory, raw: string): Record<string, unknown> {
  const trimmed = raw.trim();
  if (category === "preferred_cuisine") return { cuisine: trimmed };
  if (category === "preferred_spice") return { level: trimmed.toLowerCase() };
  if (category === "disliked_item") return { item: trimmed };
  if (category === "avoided_restaurant" || category === "preferred_restaurant" || category === "frequent_dish") {
    return { name: trimmed };
  }
  if (category === "typical_spending") {
    const parsed = Number.parseInt(trimmed.replace(/[^\d]/g, ""), 10);
    return Number.isFinite(parsed) && parsed > 0 ? { max_preferred_inr: parsed } : { text: trimmed };
  }
  return { text: trimmed };
}

export function PreferencesSection() {
  const qc = useQueryClient();
  const [newCategory, setNewCategory] = useState<PreferenceCategory>("preferred_cuisine");
  const [newValue, setNewValue] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editValue, setEditValue] = useState("");
  const [clearScope, setClearScope] = useState<"learned" | "all" | null>(null);

  const prefsQuery = useQuery({
    queryKey: ["user-preferences"],
    queryFn: () => preferencesApi.list(false),
  });

  const refresh = () => qc.invalidateQueries({ queryKey: ["user-preferences"] });

  const createMutation = useMutation({
    mutationFn: () =>
      preferencesApi.create({
        category: newCategory,
        value: buildValueFromInput(newCategory, newValue),
      }),
    onSuccess: () => {
      setNewValue("");
      refresh();
      toast.success("Preference saved");
    },
    onError: (err) => toast.error(err instanceof ApiClientError ? err.message : "Could not save preference."),
  });

  const updateMutation = useMutation({
    mutationFn: ({ pref, text }: { pref: UserPreferenceItem; text: string }) =>
      preferencesApi.update(pref.id, { value: buildValueFromInput(pref.category, text) }),
    onSuccess: () => {
      setEditingId(null);
      setEditValue("");
      refresh();
      toast.success("Preference updated");
    },
    onError: (err) => toast.error(err instanceof ApiClientError ? err.message : "Could not update preference."),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => preferencesApi.remove(id),
    onSuccess: () => {
      refresh();
      toast.success("Preference removed");
    },
    onError: (err) => toast.error(err instanceof ApiClientError ? err.message : "Could not remove preference."),
  });

  const clearMutation = useMutation({
    mutationFn: (scope: "learned" | "all") => preferencesApi.clear(scope),
    onSuccess: (res) => {
      setClearScope(null);
      refresh();
      toast.success(`Cleared ${res.deleted_count} preference(s)`);
    },
    onError: (err) => toast.error(err instanceof ApiClientError ? err.message : "Could not clear preferences."),
  });

  const syncMutation = useMutation({
    mutationFn: preferencesApi.sync,
    onSuccess: (res) => {
      refresh();
      toast.success(
        res.learning_enabled
          ? `Analyzed ${res.analyzed_completed_orders} completed order(s); updated ${res.created_or_updated}.`
          : "Preference learning is turned off.",
      );
    },
    onError: (err) => toast.error(err instanceof ApiClientError ? err.message : "Could not sync order history."),
  });

  const toggleMutation = useMutation({
    mutationFn: (enabled: boolean) => preferencesApi.updateSettings(enabled),
    onSuccess: (res) => {
      refresh();
      toast.success(res.learning_enabled ? "Order-history learning enabled" : "Order-history learning paused");
    },
    onError: (err) => toast.error(err instanceof ApiClientError ? err.message : "Could not update setting."),
  });

  const learningEnabled = prefsQuery.data?.learning_enabled ?? true;
  const items = prefsQuery.data?.preferences ?? [];

  return (
    <Card className="border-line">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Brain className="h-5 w-5 text-brand-600" />
          Genie preference memory
        </CardTitle>
        <CardDescription>
          Manage explicit food preferences and recurring patterns learned from your completed (delivered) orders. Cancelled orders are never used.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50/70 p-3 text-xs text-amber-900">
          <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5 text-amber-700" />
          <p>
            Dietary and allergen safety checks always override saved preferences. Preferences never approve budget overrides or place orders automatically.
          </p>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-cream/60 p-3">
          <label className="flex cursor-pointer items-center gap-2.5 text-sm font-medium text-ink">
            <input
              type="checkbox"
              checked={learningEnabled}
              disabled={toggleMutation.isPending || prefsQuery.isLoading}
              onChange={(e) => toggleMutation.mutate(e.target.checked)}
              className="h-4 w-4 accent-brand-600"
            />
            Learn preferences from completed orders
          </label>
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => syncMutation.mutate()}
              disabled={!learningEnabled || syncMutation.isPending}
            >
              {syncMutation.isPending ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <RefreshCw className="h-3.5 w-3.5" />
              )}
              Sync from orders
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setClearScope("learned")}
              disabled={items.every((p) => p.source === "explicit")}
            >
              Clear learned
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="border-red-200 text-danger hover:bg-red-50"
              onClick={() => setClearScope("all")}
              disabled={items.length === 0}
            >
              Clear all
            </Button>
          </div>
        </div>

        <form
          className="grid gap-2 sm:grid-cols-[200px_1fr_auto]"
          onSubmit={(e) => {
            e.preventDefault();
            if (newValue.trim()) createMutation.mutate();
          }}
        >
          <div>
            <Label htmlFor="pref-category" className="sr-only">
              Preference category
            </Label>
            <select
              id="pref-category"
              value={newCategory}
              onChange={(e) => setNewCategory(e.target.value as PreferenceCategory)}
              className="h-10 w-full rounded-xl border border-line bg-surface px-3 text-sm text-ink focus:outline-none focus:ring-2 focus:ring-brand-500/30"
            >
              <option value="preferred_cuisine">Preferred cuisine</option>
              <option value="preferred_spice">Spice preference</option>
              <option value="typical_spending">Preferred spend (₹)</option>
              <option value="explicit_preference">Other preference</option>
              <option value="disliked_item">Disliked item</option>
              <option value="avoided_restaurant">Avoided restaurant</option>
            </select>
          </div>
          <div>
            <Label htmlFor="pref-value" className="sr-only">
              Preference value
            </Label>
            <Input
              id="pref-value"
              value={newValue}
              onChange={(e) => setNewValue(e.target.value)}
              placeholder="e.g., South Indian, medium, 300"
              maxLength={120}
            />
          </div>
          <Button type="submit" disabled={!newValue.trim() || createMutation.isPending}>
            {createMutation.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
            Save
          </Button>
        </form>

        {prefsQuery.isLoading ? (
          <Skeleton className="h-24 w-full rounded-xl" />
        ) : prefsQuery.isError ? (
          <p className="text-xs text-danger">Could not load preferences right now.</p>
        ) : items.length === 0 ? (
          <p className="rounded-xl border border-dashed border-line p-4 text-center text-xs text-ink-muted">
            No saved preferences yet. Add one above or complete a few orders for Genie to learn recurring patterns.
          </p>
        ) : (
          <ul className="divide-y divide-line rounded-xl border border-line">
            {items.map((pref) => {
              const srcMeta = SOURCE_META[pref.source];
              const isEditing = editingId === pref.id;
              return (
                <li
                  key={pref.id}
                  className="flex flex-wrap items-start justify-between gap-3 px-4 py-3 text-xs"
                >
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-ink">
                        {CATEGORY_LABELS[pref.category]}
                      </span>
                      <Badge variant={srcMeta.variant}>{srcMeta.label}</Badge>
                      <span className="text-[11px] text-ink-subtle">
                        {Math.round(pref.confidence * 100)}% confidence · {pref.evidence_count} signal
                        {pref.evidence_count === 1 ? "" : "s"}
                      </span>
                    </div>

                    {isEditing ? (
                      <div className="flex items-center gap-2 pt-1">
                        <Input
                          value={editValue}
                          onChange={(e) => setEditValue(e.target.value)}
                          className="h-8 text-xs"
                          aria-label="Edit preference value"
                        />
                        <Button
                          type="button"
                          size="sm"
                          className="h-8"
                          disabled={!editValue.trim() || updateMutation.isPending}
                          onClick={() => updateMutation.mutate({ pref, text: editValue })}
                        >
                          <Check className="h-3.5 w-3.5" />
                          Save
                        </Button>
                        <Button
                          type="button"
                          size="sm"
                          variant="ghost"
                          className="h-8"
                          onClick={() => {
                            setEditingId(null);
                            setEditValue("");
                          }}
                        >
                          <X className="h-3.5 w-3.5" />
                        </Button>
                      </div>
                    ) : (
                      <p className="text-sm font-medium text-ink">{formatPreferenceValue(pref)}</p>
                    )}

                    {pref.evidence_summary ? (
                      <p className="text-[11px] text-ink-muted">{pref.evidence_summary}</p>
                    ) : null}
                    {pref.expires_at ? (
                      <p className="text-[10px] text-ink-subtle">
                        Auto-expires {formatDateTime(pref.expires_at)} unless reinforced
                      </p>
                    ) : null}
                  </div>

                  {!isEditing ? (
                    <div className="flex shrink-0 items-center gap-1.5">
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        aria-label={`Edit ${CATEGORY_LABELS[pref.category]}`}
                        onClick={() => {
                          setEditingId(pref.id);
                          setEditValue(formatPreferenceValue(pref));
                        }}
                      >
                        <Pencil className="h-3.5 w-3.5" />
                      </Button>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        className="text-danger hover:bg-red-50"
                        aria-label={`Delete ${CATEGORY_LABELS[pref.category]}`}
                        disabled={deleteMutation.isPending}
                        onClick={() => deleteMutation.mutate(pref.id)}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    </div>
                  ) : null}
                </li>
              );
            })}
          </ul>
        )}
      </CardContent>

      <Dialog open={clearScope !== null} onOpenChange={(open) => !open && setClearScope(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              {clearScope === "all" ? "Clear all preferences?" : "Clear learned preferences?"}
            </DialogTitle>
            <DialogDescription>
              {clearScope === "all"
                ? "This removes every explicit and learned food preference for your account. Your diet and allergen safety settings will remain unchanged."
                : "This removes preferences inferred from past orders while keeping the ones you explicitly saved."}
            </DialogDescription>
          </DialogHeader>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setClearScope(null)}>
              Cancel
            </Button>
            <Button
              variant="destructive"
              disabled={clearMutation.isPending}
              onClick={() => clearScope && clearMutation.mutate(clearScope)}
            >
              {clearMutation.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
              Confirm clear
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </Card>
  );
}
