import { createBrowserRouter, Navigate } from "react-router-dom";
import { ProtectedRoute } from "@/components/layout/ProtectedRoute";
import { LandingPage } from "@/features/landing/LandingPage";
import { LoginPage } from "@/features/auth/LoginPage";
import { RegisterPage } from "@/features/auth/RegisterPage";
import { OnboardingPage } from "@/features/onboarding/OnboardingPage";
import { GeniePage } from "@/features/genie/GeniePage";
import { RestaurantsPage } from "@/features/restaurants/RestaurantsPage";
import { RestaurantMenuPage } from "@/features/restaurants/RestaurantMenuPage";
import { OrdersPage } from "@/features/orders/OrdersPage";
import { OrderDetailPage } from "@/features/orders/OrderDetailPage";
import { ProfilePage } from "@/features/profile/ProfilePage";
import { SettingsPage } from "@/features/profile/SettingsPage";
import { GroupsListPage } from "@/features/groups/GroupsListPage";
import { CreateGroupPage } from "@/features/groups/CreateGroupPage";
import { GroupRoomPage } from "@/features/groups/GroupRoomPage";
import { JoinGroupPage } from "@/features/groups/JoinGroupPage";

export const router = createBrowserRouter([
  { path: "/", element: <LandingPage /> },
  { path: "/login", element: <LoginPage /> },
  { path: "/register", element: <RegisterPage /> },
  { path: "/group/:publicId/join", element: <JoinGroupPage /> },
  { path: "/group/:publicId", element: <GroupRoomPage /> },
  {
    element: <ProtectedRoute />,
    children: [
      { path: "/onboarding", element: <OnboardingPage /> },
      { path: "/genie", element: <GeniePage /> },
      { path: "/restaurants", element: <RestaurantsPage /> },
      { path: "/restaurants/:restaurantId", element: <RestaurantMenuPage /> },
      { path: "/groups", element: <GroupsListPage /> },
      { path: "/groups/create", element: <CreateGroupPage /> },
      { path: "/orders", element: <OrdersPage /> },
      { path: "/orders/:orderId", element: <OrderDetailPage /> },
      { path: "/profile", element: <ProfilePage /> },
      { path: "/settings", element: <SettingsPage /> },
    ],
  },
  { path: "*", element: <Navigate to="/" replace /> },
]);
