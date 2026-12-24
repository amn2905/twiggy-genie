import { useEffect, useState } from "react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ShieldCheck, Users } from "lucide-react";
import { toast } from "sonner";
import { BrandLogo } from "@/components/common/BrandLogo";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiClientError } from "@/lib/api/client";
import {
  extractInviteTokenFromHash,
  groupsApi,
  saveGroupMemberToken,
} from "@/lib/api/groups";
import { useAuthStore } from "@/stores/authStore";
import type { DietType } from "@/types/api";

const COMMON_ALLERGENS = ["peanut", "tree_nut", "dairy", "gluten", "soy", "shellfish", "egg"];

export function JoinGroupPage() {
  const { publicId = "" } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  const user = useAuthStore((s) => s.user);

  const inviteToken = extractInviteTokenFromHash(location.hash) || "";
  const [displayName, setDisplayName] = useState(user?.name || "");
  const [diet, setDiet] = useState<DietType>(user?.profile.diet || "veg");
  const [allergens, setAllergens] = useState<string[]>(user?.profile.allergens || []);

  useEffect(() => {
    if (user) {
      setDisplayName((prev) => prev || user.name);
      setDiet(user.profile.diet);
      setAllergens(user.profile.allergens);
    }
  }, [user]);

  const previewQuery = useQuery({
    queryKey: ["group-invite-preview", publicId, Boolean(inviteToken)],
    queryFn: () => groupsApi.previewInvite(publicId, inviteToken),
    enabled: Boolean(publicId && inviteToken),
    retry: 0,
  });

  const joinMutation = useMutation({
    mutationFn: () =>
      groupsApi.join(publicId, {
        invite_token: inviteToken,
        display_name: displayName.trim(),
        diet,
        allergens,
      }),
    onSuccess: (res) => {
      if (res.member_token) {
        saveGroupMemberToken(publicId, res.member_token);
      }
      toast.success("Joined group order!");
      navigate(`/group/${publicId}`, { replace: true });
    },
    onError: (err) => {
      toast.error(err instanceof ApiClientError ? err.message : "Could not join group.");
    },
  });

  const toggleAllergen = (a: string) =>
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]));

  return (
    <div className="min-h-screen bg-cream px-4 py-10">
      <div className="mx-auto max-w-md space-y-6">
        <div className="flex justify-center">
          <BrandLogo size="md" />
        </div>
        <div className="rounded-3xl border border-line bg-surface p-6 shadow-card space-y-5">
          {!inviteToken ? (
            <p className="text-sm text-danger">
              Invitation token missing from link. Ask the organizer to share the full invite URL.
            </p>
          ) : previewQuery.isLoading ? (
            <p className="text-sm text-ink-muted">Validating invitation link...</p>
          ) : previewQuery.isError ? (
            <p className="text-sm text-danger">
              {previewQuery.error instanceof ApiClientError
                ? previewQuery.error.message
                : "This invitation link is invalid, expired, or revoked."}
            </p>
          ) : previewQuery.data ? (
            <>
              <div className="space-y-1">
                <div className="flex items-center gap-2 text-brand-600 text-xs font-semibold">
                  <Users className="h-4 w-4" />
                  Group Order Invite
                </div>
                <h1 className="text-xl font-bold text-ink">{previewQuery.data.title}</h1>
                <p className="text-sm text-ink-muted">
                  {previewQuery.data.restaurant.name} · {previewQuery.data.restaurant.city} ·{" "}
                  {previewQuery.data.participant_count}/{previewQuery.data.participant_limit} joined
                </p>
              </div>

              <div className="flex items-start gap-2 rounded-xl border border-green-200 bg-green-50 p-3 text-xs text-green-900">
                <ShieldCheck className="h-4 w-4 shrink-0 mt-0.5" />
                <span>
                  Your dietary and allergen settings apply independently to every dish you add. You only receive scoped access to this group cart.
                </span>
              </div>

              <form
                className="space-y-4"
                onSubmit={(e) => {
                  e.preventDefault();
                  joinMutation.mutate();
                }}
              >
                <div className="space-y-1.5">
                  <Label htmlFor="join-name">Display name</Label>
                  <Input
                    id="join-name"
                    required
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                    placeholder="Priya"
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="join-diet">Your diet</Label>
                  <select
                    id="join-diet"
                    value={diet}
                    onChange={(e) => setDiet(e.target.value as DietType)}
                    className="h-10 w-full rounded-xl border border-line bg-surface px-3 text-sm text-ink"
                  >
                    <option value="veg">Vegetarian</option>
                    <option value="jain">Jain</option>
                    <option value="eggetarian">Eggetarian</option>
                    <option value="nonveg">Non-vegetarian</option>
                  </select>
                </div>
                <div className="space-y-1.5">
                  <Label>Your allergens</Label>
                  <div className="flex flex-wrap gap-1.5">
                    {COMMON_ALLERGENS.map((a) => {
                      const active = allergens.includes(a);
                      return (
                        <button
                          key={a}
                          type="button"
                          onClick={() => toggleAllergen(a)}
                          className={
                            active
                              ? "rounded-full border border-danger bg-red-50 px-3 py-1 text-xs font-medium text-danger"
                              : "rounded-full border border-line bg-surface px-3 py-1 text-xs text-ink-muted hover:border-brand-300"
                          }
                        >
                          {a.replace("_", " ")}
                        </button>
                      );
                    })}
                  </div>
                </div>
                <Button type="submit" className="w-full" disabled={joinMutation.isPending}>
                  {joinMutation.isPending ? "Joining..." : user ? "Join group order" : "Join as guest"}
                </Button>
              </form>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
