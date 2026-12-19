import { useAuth } from "../../context/AuthContext";
import { Input } from "../../components/ui/Input";
import { PageHeader } from "../../components/ui/StatCard";
import { GapNotice } from "../../components/ui/feedback";
import { ChangePasswordCard } from "../shared/AccountSecurity";
import { initials } from "../../lib/format";
import { authApi } from "../../api/auth";
import { errorMessage } from "../../api/http";
import { useState } from "react";

export default function SellerProfile() {
  const { user } = useAuth();
  const [message, setMessage] = useState<string | null>(null);
  return (
    <>
      <PageHeader title="Store & profile" subtitle="Your seller account." />
      {!user?.is_verified && <div className="mb-6 rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900"><p className="font-semibold">Your email is not verified.</p><p className="mt-1">Verify your email before uploading inventory. Check your inbox and spam folder.</p><button type="button" className="mt-2 font-semibold underline" onClick={() => authApi.requestVerification("seller").then(() => setMessage("Verification email sent. Check your inbox and spam folder.")).catch((error) => setMessage(errorMessage(error)))}>Send verification email</button>{message && <p className="mt-2">{message}</p>}</div>}
      <div className="grid gap-6 xl:grid-cols-2">
        <div className="card space-y-4 p-6">
          <div className="flex items-center gap-4">
            <span className="flex h-16 w-16 items-center justify-center rounded-full bg-brand-600 text-xl font-bold text-white">{initials(user?.name || "?")}</span>
            <div><p className="font-bold">{user?.name} {user?.is_verified && <span className="text-accent" title="Verified">✓</span>}</p><p className="text-sm text-ink/60">@{user?.username}</p></div>
          </div>
          <Input label="Full name" value={user?.name ?? ""} readOnly disabled />
          <Input label="Email address" value={user?.email ?? ""} readOnly disabled />
          <Input label="Username" value={user?.username ?? ""} readOnly disabled />
        </div>
        <div className="space-y-6">
          <ChangePasswordCard />
          <GapNotice title="editing seller details and store profile">
            The auth service has no seller update route (buyers have <code>PATCH /buyer/update</code>), so these fields are read-only. Store name, description, logo, business contact and address need a store-profile model and endpoints.
          </GapNotice>
        </div>
      </div>
    </>
  );
}
