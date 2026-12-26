import { Link, NavLink, useNavigate } from "react-router-dom";
import {
  Compass,
  LogOut,
  Package,
  Settings,
  ShoppingBag,
  Sparkles,
  User,
  Users,
} from "lucide-react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { BrandLogo } from "@/components/common/BrandLogo";
import { Button } from "@/components/ui/button";
import { useAuthStore } from "@/stores/authStore";
import { useGenieStore } from "@/stores/genieStore";
import { authApi } from "@/lib/api/auth";
import { cartApi } from "@/lib/api/restaurants";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  { to: "/genie", label: "Genie", icon: Sparkles },
  { to: "/restaurants", label: "Restaurants", icon: Compass },
  { to: "/groups", label: "Groups", icon: Users },
  { to: "/orders", label: "Orders", icon: Package },
  { to: "/profile", label: "Profile", icon: User },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function AppHeader() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const user = useAuthStore((s) => s.user);
  const clearSession = useAuthStore((s) => s.clearSession);
  const resetForNewChat = useGenieStore((s) => s.resetForNewChat);

  const cartQuery = useQuery({
    queryKey: ["cart"],
    queryFn: cartApi.get,
    enabled: Boolean(user),
  });
  const cartCount = (cartQuery.data?.items ?? []).reduce((sum, item) => sum + item.quantity, 0);

  async function handleLogout() {
    try {
      await authApi.logout();
    } catch {
      // Clear local session regardless if token was already expired/revoked.
    }
    clearSession();
    resetForNewChat();
    qc.clear();
    toast.success("Signed out");
    navigate("/login", { replace: true });
  }

  return (
    <header className="sticky top-0 z-30 border-b border-line bg-surface/95 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6">
        <Link to="/genie" className="shrink-0">
          <BrandLogo size="sm" />
        </Link>

        <nav className="hidden items-center gap-1 lg:flex" aria-label="Primary navigation">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                cn(
                  "inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-sm font-medium transition-colors",
                  isActive
                    ? "bg-brand-50 text-brand-700"
                    : "text-ink-muted hover:bg-cream hover:text-ink",
                )
              }
            >
              <Icon className="h-4 w-4" />
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="flex items-center gap-2">
          <Button
            variant="secondary"
            size="sm"
            onClick={() => navigate("/genie")}
            aria-label={`Cart items: ${cartCount}`}
          >
            <ShoppingBag className="h-4 w-4" />
            <span className="hidden sm:inline">Cart</span>
            <span className="rounded-full bg-brand-500 px-1.5 py-0.5 text-[11px] font-bold leading-none text-white">
              {cartCount}
            </span>
          </Button>
          <Button
            variant="ghost"
            size="icon"
            onClick={handleLogout}
            title="Sign out"
            aria-label="Sign out"
          >
            <LogOut className="h-4 w-4" />
          </Button>
        </div>
      </div>

      {/* Mobile bottom-style sub-nav */}
      <nav
        className="flex items-center justify-around border-t border-line bg-surface px-2 py-1.5 lg:hidden"
        aria-label="Mobile navigation"
      >
        {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) =>
              cn(
                "flex flex-col items-center gap-0.5 rounded-lg px-2.5 py-1 text-[11px] font-medium",
                isActive ? "text-brand-600" : "text-ink-muted",
              )
            }
          >
            <Icon className="h-4 w-4" />
            {label}
          </NavLink>
        ))}
      </nav>
    </header>
  );
}
