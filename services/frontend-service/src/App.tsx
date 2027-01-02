import { consumeOAuthRedirect } from "./lib/authRedirect";
import About from "./pages/About";
import { ResetPassword } from "./pages/auth/ResetPassword";
import { CurrencyProvider } from "./context/CurrencyContext";
import { Link, Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { useEffect, useRef, useState } from "react";
import { AuthLayout } from "./components/layout/AuthLayout";
import { DashboardLayout, type NavItem } from "./components/layout/DashboardLayout";
import { PublicLayout } from "./components/layout/PublicLayout";
import { useAuth } from "./context/AuthContext";
import { OnboardingProvider } from "./context/OnboardingContext";
import SellerOnboarding from "./pages/seller/Onboarding";
import Onboarding from "./pages/buyer/Onboarding";
import { RequireAuth } from "./routes/RequireAuth";
import { homeFor } from "./lib/routes";
import { extractTokens, tokenStore } from "./api/tokenStore";
import { resolveRole } from "./lib/jwt";

import Landing from "./pages/Landing";
import SignIn from "./pages/auth/SignIn";
import SignUp from "./pages/auth/SignUp";
import { ForgotPassword, MfaPage, VerifyAccount, VerifyEmail } from "./pages/auth/FeatureGap";
import Shop from "./pages/shared/Shop";
import ProductDetail from "./pages/shared/ProductDetail";
import WalletPage from "./pages/shared/WalletPage";
import { GapPage } from "./pages/shared/GapPage";
import ChatPage from "./pages/chat/ChatPage";

import BuyerOverview from "./pages/buyer/Overview";
import BuyerOrders from "./pages/buyer/Orders";
import Cart from "./pages/buyer/Cart";
import Wishlist from "./pages/buyer/Wishlist";
import BuyerProfile from "./pages/buyer/Profile";

import SellerOverview from "./pages/seller/Overview";
import SellerProducts from "./pages/seller/Products";
import ProductForm from "./pages/seller/ProductForm";
import Inventory from "./pages/seller/Inventory";
import SellerProfile from "./pages/seller/Profile";

import AdminOverview from "./pages/admin/Overview";
import AdminUsers from "./pages/admin/Users";
import AdminProducts from "./pages/admin/Products";
import AdminOrders from "./pages/admin/Orders";

const buyerNav: NavItem[] = [
  { to: "/buyer", label: "Overview", icon: "layout", end: true },
  { to: "/buyer/orders", label: "My Orders", icon: "clipboard" },
  { to: "/buyer/cart", label: "My Cart", icon: "cart" },
  { to: "/buyer/wishlist", label: "Wishlist", icon: "heart" },
  { to: "/buyer/profile", label: "Settings", icon: "settings" },
];

const sellerNav: NavItem[] = [
  { to: "/seller", label: "Overview", icon: "layout", end: true },
  { to: "/seller/products", label: "Products", icon: "package" },
  { to: "/seller/profile", label: "Profile", icon: "user" },
];

const adminNav: NavItem[] = [
  { to: "/admin", label: "Overview", icon: "layout", end: true },
  { to: "/admin/users", label: "Users", icon: "users" },
  { to: "/admin/products", label: "Products", icon: "package" },
  { to: "/admin/orders", label: "Orders", icon: "clipboard" },
  { to: "/admin/payments", label: "Payments", icon: "card" },
  { to: "/admin/categories", label: "Categories", icon: "tag" },
  { to: "/admin/reports", label: "Reports", icon: "chart" },
];

const notificationsGap = (
  <GapPage title="Notifications" subtitle="Order and payment updates." gapTitle="in-app notifications">
    The notification service only sends email; it exposes no HTTP routes besides health. An endpoint to list and mark notifications as read is needed before an in-app inbox can be shown.
  </GapPage>
);

function NotFound() {
  const { role } = useAuth();
  return (
    <div className="mx-auto flex min-h-[60vh] max-w-md flex-col items-center justify-center gap-3 px-4 text-center">
      <h1 className="text-3xl font-extrabold">Page not found</h1>
      <p className="text-ink/60">That address doesn't lead anywhere on Cartord.</p>
      <Link to={role ? homeFor(role) : "/"} className="font-semibold text-accent underline">Go back</Link>
    </div>
  );
}

function GoogleOAuthCallback() {
  const messages = [
    "Retrieving your data",
    "Making things look nice for you",
    "Setting up your Cartord experience",
    "Almost ready",
  ];
  const [messageIndex, setMessageIndex] = useState(0);
  const callbackHandled = useRef(false);

  useEffect(() => {
    if (callbackHandled.current) return;
    callbackHandled.current = true;
    const messageTimer = window.setInterval(() => {
      setMessageIndex((index) => (index + 1) % messages.length);
    }, 900);
    const tokens = extractTokens(Object.fromEntries(new URLSearchParams(window.location.hash.slice(1))));
    if (!tokens.access) {
      window.location.replace("/signin");
      return () => window.clearInterval(messageTimer);
    }

    const role = resolveRole(tokens.access, "buyer");
    tokenStore.set({ access: tokens.access, refresh: tokens.refresh, role }, true);
    // Reload so AuthProvider initializes its in-memory state from tokenStore.
    window.location.replace(consumeOAuthRedirect() ?? (role === "buyer" ? "/shop" : homeFor(role)));
    return () => window.clearInterval(messageTimer);
  }, []);

  return (
    <div className="auth-progress flex min-h-[55vh] items-center justify-center px-6 text-center">
      <p key={messageIndex} className="auth-progress-message text-lg font-medium text-ink/75">
        {messages[messageIndex]}<span className="auth-progress-dots" aria-hidden="true">…</span>
      </p>
    </div>
  );
}

export default function App() {
  return (
    <OnboardingProvider><CurrencyProvider><Routes>
      <Route element={<PublicLayout />}>
        <Route index element={<Landing />} />
        <Route path="about" element={<About />} />
        <Route path="shop" element={<Shop />} />
        <Route element={<RequireAuth />}><Route path="product/:sku" element={<ProductDetail />} /></Route>
        <Route path="*" element={<NotFound />} />
      </Route>

      <Route element={<AuthLayout />}>
        <Route path="auth/google/callback" element={<GoogleOAuthCallback />} />
        <Route path="verify-email" element={<VerifyEmail />} />
        <Route path="signin" element={<SignIn />} />
        <Route path="signup" element={<SignUp />} />
        <Route path="forgot-password" element={<ForgotPassword />} />
        <Route path="reset-password" element={<ResetPassword />} />
        <Route path="verify-account" element={<VerifyAccount />} />
        <Route path="mfa" element={<MfaPage />} />
      </Route>

      <Route element={<RequireAuth />}>
        <Route path="chat" element={<ChatPage />} />
        <Route path="dashboard" element={<DashboardRedirect />} />
      </Route>

      <Route element={<RequireAuth roles={["buyer"]} />}>
        <Route path="onboarding" element={<Onboarding />} />
        <Route path="buyer" element={<DashboardLayout variant="buyer" nav={buyerNav} />}>
          <Route index element={<BuyerOverview />} />
          <Route path="orders" element={<BuyerOrders />} />
          <Route path="cart" element={<Cart />} />
          <Route path="wishlist" element={<Wishlist />} />
          <Route path="wallet" element={<Navigate to="/buyer" replace />} />
          <Route path="notifications" element={notificationsGap} />
          <Route path="profile" element={<BuyerProfile />} />
        </Route>
      </Route>

      <Route element={<RequireAuth roles={["seller"]} />}>
        <Route path="seller/onboarding" element={<SellerOnboarding />} />
        <Route path="seller" element={<DashboardLayout variant="seller" nav={sellerNav} />}>
          <Route index element={<SellerOverview />} />
          <Route path="products" element={<SellerProducts />} />
          <Route path="products/new" element={<ProductForm />} />
          <Route path="products/:sku/edit" element={<ProductForm />} />
          <Route path="inventory" element={<Inventory />} />
          <Route
            path="orders"
            element={
              <GapPage title="Orders" subtitle="Incoming orders and fulfilment." gapTitle="seller orders">
                The order service has no endpoint that lists orders for a seller or updates fulfilment status. Add list-by-seller and status-update routes to build this screen.
              </GapPage>
            }
          />
          <Route
            path="analytics"
            element={
              <GapPage title="Sales analytics" subtitle="Revenue and product performance." gapTitle="seller analytics">
                No endpoint returns revenue, sales counts or per-product performance for a seller. The wallet balance is the only figure available today.
              </GapPage>
            }
          />
          <Route path="wallet" element={<WalletPage />} />
          <Route path="notifications" element={notificationsGap} />
          <Route path="profile" element={<SellerProfile />} />
        </Route>
      </Route>

      <Route element={<RequireAuth roles={["admin"]} />}>
        <Route path="admin" element={<DashboardLayout variant="admin" nav={adminNav} />}>
          <Route index element={<AdminOverview />} />
          <Route path="users" element={<AdminUsers />} />
          <Route path="products" element={<AdminProducts />} />
          <Route path="orders" element={<AdminOrders />} />
          <Route
            path="payments"
            element={
              <GapPage title="Payments" subtitle="Platform payment activity." gapTitle="payment monitoring">
                The payment service exposes buyer and seller wallets only. Admin payment lists and statistics need new endpoints.
              </GapPage>
            }
          />
          <Route
            path="categories"
            element={
              <GapPage title="Categories" subtitle="Organise the catalogue." gapTitle="categories">
                Products have no category field and there is no category service. Add the model and CRUD endpoints first.
              </GapPage>
            }
          />
          <Route
            path="reports"
            element={
              <GapPage title="Reports & analytics" subtitle="Platform-wide reporting." gapTitle="reports">
                No reporting endpoints exist. The overview, users and orders pages already show every statistic the backend returns.
              </GapPage>
            }
          />
        </Route>
      </Route>
    </Routes></CurrencyProvider></OnboardingProvider>
  );
}

function DashboardRedirect() {
  const { role } = useAuth();
  return <Navigate to={homeFor(role)} replace />;
}
