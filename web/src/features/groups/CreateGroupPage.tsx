import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { toast } from "sonner";
import { AppHeader } from "@/components/layout/AppHeader";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiClientError } from "@/lib/api/client";
import { groupsApi } from "@/lib/api/groups";
import { restaurantsApi } from "@/lib/api/restaurants";

export function CreateGroupPage() {
  const navigate = useNavigate();
  const [title, setTitle] = useState("");
  const [restaurantId, setRestaurantId] = useState("");
  const [budget, setBudget] = useState("");
  const [participantLimit, setParticipantLimit] = useState("8");
  const [deadlineMinutes, setDeadlineMinutes] = useState("60");
  const [inviteMinutes, setInviteMinutes] = useState("120");

  const restaurantsQuery = useQuery({
    queryKey: ["restaurants", "open-group-picker"],
    queryFn: () => restaurantsApi.list({ is_open: true, page: 1, page_size: 50 }),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      groupsApi.create({
        restaurant_id: restaurantId,
        title: title.trim(),
        group_budget_limit: budget.trim() ? Number(budget) : null,
        participant_limit: Number(participantLimit) || 8,
        ordering_deadline_minutes: deadlineMinutes.trim() ? Number(deadlineMinutes) : null,
        invite_expires_minutes: Number(inviteMinutes) || 120,
        invite_usage_limit: Number(participantLimit) || 8,
      }),
    onSuccess: (res) => {
      toast.success("Group order created!");
      // Pass raw invite token via URL fragment / in-memory navigation state only (never query string).
      navigate(`/group/${res.group.public_id}`, {
        state: { freshInviteToken: res.invite_token },
      });
    },
    onError: (err) => {
      toast.error(err instanceof ApiClientError ? err.message : "Could not create group order.");
    },
  });

  return (
    <div className="min-h-screen bg-cream">
      <AppHeader />
      <main className="mx-auto max-w-xl px-4 py-8 sm:px-6">
        <div className="rounded-3xl border border-line bg-surface p-6 shadow-card space-y-5">
          <div>
            <h1 className="text-2xl font-bold text-ink">Create group order</h1>
            <p className="mt-1 text-sm text-ink-muted">
              Choose one open restaurant. Everyone joins with a secure link and adds items checked against their own diet and allergens.
            </p>
          </div>

          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              createMutation.mutate();
            }}
          >
            <div className="space-y-1.5">
              <Label htmlFor="group-title">Group title</Label>
              <Input
                id="group-title"
                required
                placeholder="Friday Team Lunch"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="group-restaurant">Open restaurant</Label>
              <select
                id="group-restaurant"
                required
                value={restaurantId}
                onChange={(e) => setRestaurantId(e.target.value)}
                className="h-10 w-full rounded-xl border border-line bg-surface px-3 text-sm text-ink"
              >
                <option value="">Select a restaurant...</option>
                {(restaurantsQuery.data?.items ?? []).map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name} — {r.city} ({r.cuisine}, {r.id})
                  </option>
                ))}
              </select>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="group-budget">Optional group budget (₹)</Label>
                <Input
                  id="group-budget"
                  type="number"
                  min={1}
                  placeholder="1500"
                  value={budget}
                  onChange={(e) => setBudget(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="group-limit">Participant limit</Label>
                <Input
                  id="group-limit"
                  type="number"
                  min={2}
                  max={50}
                  value={participantLimit}
                  onChange={(e) => setParticipantLimit(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="group-deadline">Order deadline (minutes)</Label>
                <Input
                  id="group-deadline"
                  type="number"
                  min={5}
                  max={1440}
                  value={deadlineMinutes}
                  onChange={(e) => setDeadlineMinutes(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="group-invite-exp">Invite expires in (minutes)</Label>
                <Input
                  id="group-invite-exp"
                  type="number"
                  min={5}
                  max={10080}
                  value={inviteMinutes}
                  onChange={(e) => setInviteMinutes(e.target.value)}
                />
              </div>
            </div>

            <Button type="submit" className="w-full" disabled={createMutation.isPending}>
              {createMutation.isPending ? "Creating..." : "Create group & generate invite link"}
            </Button>
          </form>
        </div>
      </main>
    </div>
  );
}
