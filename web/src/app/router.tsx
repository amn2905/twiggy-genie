import { Suspense, lazy, type ReactNode } from "react";
import { createBrowserRouter, Navigate } from "react-router-dom";
import { ProtectedRoute } from "@/components/layout/ProtectedRoute";

const LandingPage = lazy(() =>
  import("@/features/landing/LandingPage").then((m) => ({ default: m.LandingPage })),
);
const LoginPage = lazy(() =>
  import("@/features/auth/LoginPage").then((m) => ({ default: m.LoginPage })),
);
const RegisterPage = lazy(() =>
  import("@/features/auth/RegisterPage").then((m) => ({ default: m.RegisterPage })),
);
const OnboardingPage = lazy(() =>
  import("@/features/onboarding/OnboardingPage").then((m) => ({ default: m.OnboardingPage })),
);
const GeniePage = lazy(() =>
  import("@/features/genie/GeniePage").then((m) => ({ default: m.GeniePage })),
);
const RestaurantsPage = lazy(() =>
  import("@/features/restaurants/RestaurantsPage").then((m) => ({ default: m.RestaurantsPage })),
);
const RestaurantMenuPage = lazy(() =>
  import("@/features/restaurants/RestaurantMenuPage").then((m) => ({ default: m.RestaurantMenuPage })),
);
const OrdersPage = lazy(() =>
  import("@/features/orders/OrdersPage").then((m) => ({ default: m.OrdersPage })),
);
const OrderDetailPage = lazy(() =>
  import("@/features/orders/OrderDetailPage").then((m) => ({ default: m.OrderDetailPage })),
);
const ProfilePage = lazy(() =>
  import("@/features/profile/ProfilePage").then((m) => ({ default: m.ProfilePage })),
);
const SettingsPage = lazy(() =>
  import("@/features/profile/SettingsPage").then((m) => ({ default: m.SettingsPage })),
);
const GroupsListPage = lazy(() =>
  import("@/features/groups/GroupsListPage").then((m) => ({ default: m.GroupsListPage })),
);
const CreateGroupPage = lazy(() =>
  import("@/features/groups/CreateGroupPage").then((m) => ({ default: m.CreateGroupPage })),
);
const GroupRoomPage = lazy(() =>
  import("@/features/groups/GroupRoomPage").then((m) => ({ default: m.GroupRoomPage })),
);
const JoinGroupPage = lazy(() =>
  import("@/features/groups/JoinGroupPage").then((m) => ({ default: m.JoinGroupPage })),
);

function RouteFallback({ children }: { children: ReactNode }) {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-cream text-sm text-ink-muted">
          Loading...
        </div>
      }
    >
      {children}
    </Suspense>
  );
}

const withSuspense = (el: ReactNode) => <RouteFallback>{el}</RouteFallback>;

export const router = createBrowserRouter([
  { path: "/", element: withSuspense(<LandingPage />) },
  { path: "/login", element: withSuspense(<LoginPage />) },
  { path: "/register", element: withSuspense(<RegisterPage />) },
  { path: "/group/:publicId/join", element: withSuspense(<JoinGroupPage />) },
  { path: "/group/:publicId", element: withSuspense(<GroupRoomPage />) },
  {
    element: <ProtectedRoute />,
    children: [
      { path: "/onboarding", element: withSuspense(<OnboardingPage />) },
      { path: "/genie", element: withSuspense(<GeniePage />) },
      { path: "/restaurants", element: withSuspense(<RestaurantsPage />) },
      { path: "/restaurants/:restaurantId", element: withSuspense(<RestaurantMenuPage />) },
      { path: "/groups", element: withSuspense(<GroupsListPage />) },
      { path: "/groups/create", element: withSuspense(<CreateGroupPage />) },
      { path: "/orders", element: withSuspense(<OrdersPage />) },
      { path: "/orders/:orderId", element: withSuspense(<OrderDetailPage />) },
      { path: "/profile", element: withSuspense(<ProfilePage />) },
      { path: "/settings", element: withSuspense(<SettingsPage />) },
    ],
  },
  { path: "*", element: <Navigate to="/" replace /> },
]);
