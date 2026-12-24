import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Plus, Users } from "lucide-react";
import { AppHeader } from "@/components/layout/AppHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { groupsApi } from "@/lib/api/groups";
import { formatInr } from "@/lib/utils";

export function GroupsListPage() {
  const groupsQuery = useQuery({
    queryKey: ["groups"],
    queryFn: groupsApi.list,
  });

  return (
    <div className="min-h-screen bg-cream">
      <AppHeader />
      <main className="mx-auto max-w-5xl px-4 py-8 sm:px-6 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-ink">Group orders</h1>
            <p className="mt-1 text-sm text-ink-muted">
              Order together via shared links with independent dietary and allergen checks per person.
            </p>
          </div>
          <Button asChild>
            <Link to="/groups/create">
              <Plus className="h-4 w-4" />
              Create group order
            </Link>
          </Button>
        </div>

        {groupsQuery.isLoading ? (
          <div className="grid gap-3 sm:grid-cols-2">
            <Skeleton className="h-28 w-full" />
            <Skeleton className="h-28 w-full" />
          </div>
        ) : (groupsQuery.data ?? []).length === 0 ? (
          <div className="rounded-3xl border border-line bg-surface p-10 text-center space-y-3">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-50 text-brand-600">
              <Users className="h-6 w-6" />
            </div>
            <p className="font-semibold text-ink">No group orders yet</p>
            <p className="text-sm text-ink-muted">
              Start a shared order, invite friends with a secure link, and check out in one consolidated order.
            </p>
            <Button asChild>
              <Link to="/groups/create">Start a group order</Link>
            </Button>
          </div>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2">
            {(groupsQuery.data ?? []).map((g) => (
              <Link
                key={g.id}
                to={`/group/${g.public_id}`}
                className="rounded-2xl border border-line bg-surface p-5 shadow-sm hover:border-brand-300 transition-colors space-y-2"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h2 className="font-bold text-ink">{g.title}</h2>
                    <p className="text-xs text-ink-muted">{g.restaurant_name}</p>
                  </div>
                  <Badge variant={g.status === "OPEN" ? "success" : g.status === "CANCELLED" || g.status === "EXPIRED" ? "danger" : "neutral"}>
                    {g.status}
                  </Badge>
                </div>
                <div className="flex items-center justify-between text-xs text-ink-muted pt-1">
                  <span>
                    {g.member_count}/{g.participant_limit} participants · {g.is_host ? "Organizer" : "Member"}
                  </span>
                  <span className="font-semibold text-ink">{formatInr(g.subtotal)}</span>
                </div>
              </Link>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
