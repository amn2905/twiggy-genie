import { useEffect, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Copy,
  Lock,
  Minus,
  Plus,
  RefreshCw,
  Trash2,
  UserMinus,
  XCircle,
} from "lucide-react";
import { toast } from "sonner";
import { AppHeader } from "@/components/layout/AppHeader";
import { BrandLogo } from "@/components/common/BrandLogo";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiClientError } from "@/lib/api/client";
import { groupsApi } from "@/lib/api/groups";
import { restaurantsApi } from "@/lib/api/restaurants";
import { useAuthStore } from "@/stores/authStore";
import type { GroupCheckoutPreview } from "@/types/api";
import { dietLabel, formatInr } from "@/lib/utils";

export function GroupRoomPage() {
  const { publicId = "" } = useParams();
  const location = useLocation();
  const qc = useQueryClient();
  const user = useAuthStore((s) => s.user);

  const freshState = (location.state as { freshInviteToken?: string } | null) || null;
  const [inviteToken, setInviteToken] = useState<string | null>(freshState?.freshInviteToken || null);
  const [preview, setPreview] = useState<GroupCheckoutPreview | null>(null);
  const [budgetApproved, setBudgetApproved] = useState(false);
  const [hvApproved, setHvApproved] = useState(false);

  const groupQuery = useQuery({
    queryKey: ["group", publicId],
    queryFn: () => groupsApi.get(publicId),
    enabled: Boolean(publicId),
    refetchInterval: 8_000,
  });

  // Live SSE notifications when any member updates the shared cart.
  useEffect(() => {
    if (!publicId) return;
    const ctrl = new AbortController();
    groupsApi
      .subscribeEvents(
        publicId,
        () => qc.invalidateQueries({ queryKey: ["group", publicId] }),
        ctrl.signal,
      )
      .catch(() => {
        // Polling fallback handles transient disconnects cleanly.
      });
    return () => ctrl.abort();
  }, [publicId, qc]);

  const restaurantId = groupQuery.data?.restaurant.id;
  const menuQuery = useQuery({
    queryKey: ["restaurant-menu", restaurantId],
    queryFn: () => restaurantsApi.getMenu(restaurantId!, { page: 1, page_size: 50 }),
    enabled: Boolean(restaurantId),
  });

  const refreshGroup = () => qc.invalidateQueries({ queryKey: ["group", publicId] });

  const addItemMutation = useMutation({
    mutationFn: (dishId: string) => groupsApi.addItem(publicId, dishId, 1),
    onSuccess: (updated) => {
      qc.setQueryData(["group", publicId], updated);
      toast.success("Added to group cart");
    },
    onError: (err) => toast.error(err instanceof ApiClientError ? err.message : "Could not add dish."),
  });

  const updateItemMutation = useMutation({
    mutationFn: ({ id, qty }: { id: string; qty: number }) => groupsApi.updateItem(publicId, id, qty),
    onSuccess: (updated) => qc.setQueryData(["group", publicId], updated),
    onError: (err) => toast.error(err instanceof ApiClientError ? err.message : "Could not update item."),
  });

  const deleteItemMutation = useMutation({
    mutationFn: (id: string) => groupsApi.deleteItem(publicId, id),
    onSuccess: (updated) => qc.setQueryData(["group", publicId], updated),
    onError: (err) => toast.error(err instanceof ApiClientError ? err.message : "Could not remove item."),
  });

  const rotateInviteMutation = useMutation({
    mutationFn: () => groupsApi.rotateInvite(publicId),
    onSuccess: (res) => {
      setInviteToken(res.invite_token);
      refreshGroup();
      toast.success("New invite link created");
    },
    onError: (err) => toast.error(err instanceof ApiClientError ? err.message : "Could not rotate invite."),
  });

  const revokeInviteMutation = useMutation({
    mutationFn: (inviteId: string) => groupsApi.revokeInvite(publicId, inviteId),
    onSuccess: () => {
      refreshGroup();
      toast.success("Invite link revoked");
    },
    onError: (err) => toast.error(err instanceof ApiClientError ? err.message : "Could not revoke invite."),
  });

  const lockMutation = useMutation({
    mutationFn: () => groupsApi.lock(publicId),
    onSuccess: (updated) => {
      qc.setQueryData(["group", publicId], updated);
      toast.success("Group locked for checkout");
    },
    onError: (err) => toast.error(err instanceof ApiClientError ? err.message : "Could not lock group."),
  });

  const cancelMutation = useMutation({
    mutationFn: () => groupsApi.cancel(publicId),
    onSuccess: (updated) => {
      qc.setQueryData(["group", publicId], updated);
      setPreview(null);
      toast.success("Group order cancelled");
    },
    onError: (err) => toast.error(err instanceof ApiClientError ? err.message : "Could not cancel group."),
  });

  const removeMemberMutation = useMutation({
    mutationFn: (memberId: string) => groupsApi.removeMember(publicId, memberId),
    onSuccess: (updated) => {
      qc.setQueryData(["group", publicId], updated);
      toast.success("Participant removed");
    },
    onError: (err) => toast.error(err instanceof ApiClientError ? err.message : "Could not remove member."),
  });

  const previewMutation = useMutation({
    mutationFn: () => groupsApi.previewCheckout(publicId),
    onSuccess: (res) => {
      setPreview(res);
      setBudgetApproved(false);
      setHvApproved(false);
      refreshGroup();
    },
    onError: (err) => toast.error(err instanceof ApiClientError ? err.message : "Could not preview checkout."),
  });

  const approveBudgetMutation = useMutation({
    mutationFn: () => groupsApi.approveBudget(publicId, preview!.confirmation_id),
    onSuccess: () => {
      setBudgetApproved(true);
      toast.success("Budget override approved");
    },
    onError: (err) => toast.error(err instanceof ApiClientError ? err.message : "Budget approval failed."),
  });

  const approveHvMutation = useMutation({
    mutationFn: () => groupsApi.approveHighValue(publicId, preview!.confirmation_id),
    onSuccess: () => {
      setHvApproved(true);
      toast.success("High-value approval recorded");
    },
    onError: (err) => toast.error(err instanceof ApiClientError ? err.message : "High-value approval failed."),
  });

  const confirmMutation = useMutation({
    mutationFn: () => groupsApi.confirmCheckout(publicId, preview!.confirmation_id),
    onSuccess: (order) => {
      setPreview(null);
      refreshGroup();
      toast.success(`Consolidated order ${order.order_number} placed!`);
    },
    onError: (err) => toast.error(err instanceof ApiClientError ? err.message : "Could not place group order."),
  });

  // Raw invite token travels strictly in URL fragment (#invite=...), never in query string.
  const shareUrl = inviteToken
    ? `${window.location.origin}/group/${publicId}/join#invite=${encodeURIComponent(inviteToken)}`
    : null;

  const group = groupQuery.data;
  const readyToPlace =
    preview &&
    (!preview.requires_budget_override || budgetApproved) &&
    (!preview.requires_high_value_confirm || hvApproved);

  return (
    <div className="min-h-screen bg-cream">
      {user ? (
        <AppHeader />
      ) : (
        <header className="border-b border-line bg-surface px-4 py-3">
          <div className="mx-auto flex max-w-6xl items-center justify-between">
            <BrandLogo size="sm" />
            <Badge variant="neutral">Guest participant</Badge>
          </div>
        </header>
      )}

      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6 space-y-6">
        {groupQuery.isLoading ? (
          <Skeleton className="h-40 w-full" />
        ) : groupQuery.isError || !group ? (
          <div className="rounded-2xl border border-red-200 bg-red-50 p-6 text-sm text-danger">
            {groupQuery.error instanceof ApiClientError
              ? groupQuery.error.message
              : "Could not load this group order."}
          </div>
        ) : (
          <>
            <section className="rounded-3xl border border-line bg-surface p-5 shadow-sm flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h1 className="text-2xl font-bold text-ink">{group.title}</h1>
                  <Badge variant={group.status === "OPEN" ? "success" : group.status === "PLACED" ? "success" : "warning"}>
                    {group.status}
                  </Badge>
                </div>
                <p className="mt-1 text-sm text-ink-muted">
                  {group.restaurant.name} ({group.restaurant.city}) · {group.members.length}/{group.participant_limit} participants
                </p>
                {group.placed_order_number ? (
                  <p className="mt-2 inline-flex items-center gap-1.5 text-sm font-semibold text-success">
                    <CheckCircle2 className="h-4 w-4" />
                    Order placed:{" "}
                    {group.is_host && group.placed_order_id ? (
                      <Link className="underline" to={`/orders/${group.placed_order_id}`}>
                        {group.placed_order_number}
                      </Link>
                    ) : (
                      group.placed_order_number
                    )}
                  </p>
                ) : null}
              </div>

              {group.is_host && group.status !== "PLACED" && group.status !== "CANCELLED" ? (
                <div className="flex flex-wrap gap-2">
                  {group.status === "OPEN" ? (
                    <Button variant="outline" size="sm" onClick={() => lockMutation.mutate()} disabled={lockMutation.isPending}>
                      <Lock className="h-3.5 w-3.5" />
                      Lock group
                    </Button>
                  ) : null}
                  <Button
                    size="sm"
                    onClick={() => previewMutation.mutate()}
                    disabled={previewMutation.isPending || group.pricing.subtotal === 0}
                  >
                    Preview consolidated order
                  </Button>
                  <Button variant="ghost" size="sm" onClick={() => cancelMutation.mutate()} disabled={cancelMutation.isPending}>
                    <XCircle className="h-3.5 w-3.5" />
                    Cancel
                  </Button>
                </div>
              ) : null}
            </section>

            {/* Organizer invite controls */}
            {group.is_host && group.status === "OPEN" ? (
              <section className="rounded-2xl border border-line bg-surface p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-sm font-semibold text-ink">Shareable invite link</h2>
                  <Button size="sm" variant="outline" onClick={() => rotateInviteMutation.mutate()}>
                    <RefreshCw className="h-3.5 w-3.5" />
                    New link
                  </Button>
                </div>
                {shareUrl ? (
                  <div className="flex flex-wrap items-center gap-2 rounded-xl border border-line bg-cream/60 p-2.5">
                    <code className="min-w-0 flex-1 truncate text-xs text-ink">{shareUrl}</code>
                    <Button
                      size="sm"
                      onClick={() => {
                        if (!navigator.clipboard?.writeText) {
                          toast.error("Clipboard unavailable. Copy the invite link manually.");
                          return;
                        }
                        navigator.clipboard
                          .writeText(shareUrl)
                          .then(() => toast.success("Invite link copied!"))
                          .catch(() =>
                            toast.error("Clipboard permission denied. Copy the link manually."),
                          );
                      }}
                    >
                      <Copy className="h-3.5 w-3.5" />
                      Copy
                    </Button>
                  </div>
                ) : (
                  <p className="text-xs text-ink-muted">
                    Raw invite tokens are shown only once when created. Click <strong>New link</strong> to generate a fresh shareable link.
                  </p>
                )}
                {group.invites.length > 0 ? (
                  <div className="space-y-1.5">
                    {group.invites.map((inv) => (
                      <div key={inv.id} className="flex flex-wrap items-center justify-between gap-2 text-xs text-ink-muted border-t border-line pt-2">
                        <span>
                          Used {inv.usage_count}/{inv.usage_limit} · Expires {new Date(inv.expires_at).toLocaleString()}
                          {inv.revoked_at ? " (Revoked)" : ""}
                        </span>
                        {!inv.revoked_at ? (
                          <Button size="sm" variant="ghost" className="h-7 px-2 text-danger" onClick={() => revokeInviteMutation.mutate(inv.id)}>
                            Revoke
                          </Button>
                        ) : null}
                      </div>
                    ))}
                  </div>
                ) : null}
              </section>
            ) : null}

            {/* Host checkout preview + dual independent approvals */}
            {preview ? (
              <section className="rounded-2xl border-2 border-brand-200 bg-surface p-5 space-y-4">
                <h2 className="text-base font-bold text-ink">Consolidated order preview</h2>
                <ul className="divide-y divide-line rounded-xl border border-line bg-cream/40 px-3 py-1 text-sm">
                  {preview.items.map((it, idx) => (
                    <li key={`${it.dish_id}-${idx}`} className="flex justify-between py-2">
                      <span>
                        <strong>{it.quantity}×</strong> {it.dish_name}
                      </span>
                      <span className="font-medium">{formatInr(it.line_total)}</span>
                    </li>
                  ))}
                </ul>
                <div className="text-sm space-y-1">
                  <div className="flex justify-between text-ink-muted">
                    <span>Subtotal</span>
                    <span>{formatInr(preview.subtotal)}</span>
                  </div>
                  <div className="flex justify-between text-ink-muted">
                    <span>Delivery fee</span>
                    <span>{formatInr(preview.delivery_fee)}</span>
                  </div>
                  <div className="flex justify-between text-base font-bold text-ink pt-1">
                    <span>Final payable total</span>
                    <span>{formatInr(preview.final_total)}</span>
                  </div>
                </div>
                {preview.requires_budget_override && !budgetApproved ? (
                  <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 flex flex-wrap items-center justify-between gap-2 text-xs text-amber-900">
                    <span className="flex items-center gap-1.5">
                      <AlertTriangle className="h-4 w-4 text-warning" />
                      Exceeds budget by {formatInr(preview.budget_excess_inr)}.
                    </span>
                    <Button size="sm" onClick={() => approveBudgetMutation.mutate()}>
                      Approve budget override
                    </Button>
                  </div>
                ) : null}
                {(!preview.requires_budget_override || budgetApproved) &&
                preview.requires_high_value_confirm &&
                !hvApproved ? (
                  <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 flex flex-wrap items-center justify-between gap-2 text-xs text-amber-900">
                    <span className="flex items-center gap-1.5">
                      <AlertTriangle className="h-4 w-4 text-warning" />
                      Order exceeds {formatInr(preview.high_value_threshold_inr)} high-value threshold.
                    </span>
                    <Button size="sm" onClick={() => approveHvMutation.mutate()}>
                      Approve high-value order
                    </Button>
                  </div>
                ) : null}
                {readyToPlace ? (
                  <Button variant="success" onClick={() => confirmMutation.mutate()} disabled={confirmMutation.isPending}>
                    Confirm and place consolidated order
                  </Button>
                ) : null}
              </section>
            ) : null}

            <div className="grid gap-6 lg:grid-cols-3">
              {/* Restaurant Menu */}
              <section className="lg:col-span-2 space-y-3">
                <h2 className="text-lg font-bold text-ink">Menu — {group.restaurant.name}</h2>
                {group.status !== "OPEN" ? (
                  <p className="text-xs text-ink-muted">This group order is {group.status.toLowerCase()}; new items cannot be added.</p>
                ) : null}
                <div className="grid gap-3 sm:grid-cols-2">
                  {(menuQuery.data?.items ?? []).map((dish) => (
                    <div key={dish.id} className="rounded-2xl border border-line bg-surface p-4 flex flex-col justify-between gap-3">
                      <div>
                        <div className="flex items-start justify-between gap-2">
                          <p className="font-semibold text-sm text-ink">{dish.name}</p>
                          <span className="text-sm font-bold text-ink">{formatInr(dish.price)}</span>
                        </div>
                        <div className="mt-1 flex flex-wrap gap-1.5">
                          <Badge variant={dish.veg_type === "veg" ? "success" : "neutral"}>
                            {dish.veg_type ?? "unknown diet"}
                          </Badge>
                          {dish.jain_friendly ? <Badge variant="success">Jain</Badge> : null}
                          {dish.allergens === null ? (
                            <Badge variant="warning">Allergens unknown</Badge>
                          ) : dish.allergens.length > 0 ? (
                            <Badge variant="warning">{dish.allergens.join(", ")}</Badge>
                          ) : null}
                        </div>
                      </div>
                      <Button
                        size="sm"
                        disabled={group.status !== "OPEN" || !dish.is_available || addItemMutation.isPending}
                        onClick={() => addItemMutation.mutate(dish.id)}
                      >
                        <Plus className="h-3.5 w-3.5" />
                        Add for me
                      </Button>
                    </div>
                  ))}
                </div>
              </section>

              {/* Shared Group Cart */}
              <aside className="rounded-2xl border border-line bg-surface p-4 space-y-4 h-fit">
                <h2 className="text-base font-bold text-ink">Shared cart</h2>
                <div className="space-y-3">
                  {group.members.map((m) => (
                    <div key={m.id} className="rounded-xl border border-line bg-cream/40 p-3 space-y-2">
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <p className="text-sm font-semibold text-ink">
                            {m.display_name} {m.is_current_actor ? "(You)" : ""}
                          </p>
                          <p className="text-[11px] text-ink-muted">
                            {m.role} · {dietLabel(m.diet)}
                            {m.allergens.length > 0 ? ` · Avoid: ${m.allergens.join(", ")}` : ""}
                          </p>
                        </div>
                        <div className="flex items-center gap-1">
                          <span className="text-xs font-bold text-ink">{formatInr(m.subtotal)}</span>
                          {group.is_host && group.status === "OPEN" && m.role !== "HOST" ? (
                            <button
                              type="button"
                              aria-label={`Remove ${m.display_name}`}
                              className="p-1 text-ink-subtle hover:text-danger"
                              onClick={() => removeMemberMutation.mutate(m.id)}
                            >
                              <UserMinus className="h-3.5 w-3.5" />
                            </button>
                          ) : null}
                        </div>
                      </div>
                      {m.items.length === 0 ? (
                        <p className="text-[11px] text-ink-subtle">No items yet.</p>
                      ) : (
                        <ul className="space-y-1.5">
                          {m.items.map((it) => (
                            <li key={it.id} className="flex items-center justify-between gap-2 text-xs">
                              <span className="truncate">{it.dish_name}</span>
                              {m.is_current_actor && group.status === "OPEN" ? (
                                <div className="flex items-center gap-1">
                                  <button
                                    type="button"
                                    aria-label="Decrease quantity"
                                    className="rounded border border-line p-0.5"
                                    onClick={() =>
                                      it.quantity <= 1
                                        ? deleteItemMutation.mutate(it.id)
                                        : updateItemMutation.mutate({ id: it.id, qty: it.quantity - 1 })
                                    }
                                  >
                                    <Minus className="h-3 w-3" />
                                  </button>
                                  <span className="w-4 text-center">{it.quantity}</span>
                                  <button
                                    type="button"
                                    aria-label="Increase quantity"
                                    className="rounded border border-line p-0.5"
                                    onClick={() => updateItemMutation.mutate({ id: it.id, qty: it.quantity + 1 })}
                                  >
                                    <Plus className="h-3 w-3" />
                                  </button>
                                  <button
                                    type="button"
                                    aria-label={`Remove ${it.dish_name}`}
                                    className="p-0.5 text-ink-subtle hover:text-danger"
                                    onClick={() => deleteItemMutation.mutate(it.id)}
                                  >
                                    <Trash2 className="h-3 w-3" />
                                  </button>
                                </div>
                              ) : (
                                <span className="font-medium">
                                  {it.quantity}× {formatInr(it.unit_price)}
                                </span>
                              )}
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  ))}
                </div>

                <div className="border-t border-line pt-3 text-xs space-y-1">
                  <div className="flex justify-between text-ink-muted">
                    <span>Group subtotal</span>
                    <span>{formatInr(group.pricing.subtotal)}</span>
                  </div>
                  <div className="flex justify-between text-ink-muted">
                    <span>Delivery fee</span>
                    <span>{formatInr(group.pricing.delivery_fee)}</span>
                  </div>
                  <div className="flex justify-between text-sm font-bold text-ink pt-1">
                    <span>Estimated total</span>
                    <span>{formatInr(group.pricing.total_amount)}</span>
                  </div>
                  {group.pricing.budget_exceeded ? (
                    <p className="text-warning pt-1">
                      Exceeds budget by {formatInr(group.pricing.budget_excess_inr)}.
                    </p>
                  ) : null}
                </div>
              </aside>
            </div>
          </>
        )}
      </main>
    </div>
  );
}
