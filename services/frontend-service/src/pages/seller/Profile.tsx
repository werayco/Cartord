import { Link } from "react-router-dom";
import { useOnboarding } from "../../context/OnboardingContext";
import { useAuth } from "../../context/AuthContext";
import { Input } from "../../components/ui/Input";
import { Icon } from "../../components/ui/Icon";
import { PageHeader } from "../../components/ui/StatCard";
import { InlineError, InlineSuccess } from "../../components/ui/feedback";
import { ChangePasswordCard } from "../shared/AccountSecurity";
import { initials } from "../../lib/format";
import { authApi } from "../../api/auth";
import { errorMessage } from "../../api/http";
import { useEffect, useState } from "react";
import { Button } from "../../components/ui/Button";

export default function SellerProfile() {
  const { profile: preferences } = useOnboarding();
  const { user, reloadUser } = useAuth();
  const [uploading, setUploading] = useState(false);
  const [uploadResult, setUploadResult] = useState<{ ok?: string; err?: string }>({});
  const [message, setMessage] = useState<string | null>(null);
  const [profile, setProfile] = useState({ name: "", email: "", phone_number: "" });
  const [saving, setSaving] = useState(false);
  const [saveResult, setSaveResult] = useState<{ ok?: string; err?: string }>({});
  useEffect(() => {
    setProfile({ name: user?.name ?? "", email: user?.email ?? "", phone_number: user?.phone_number ?? "" });
  }, [user?.name, user?.email, user?.phone_number]);
  const saveProfile = async (event: React.FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setSaveResult({});
    try {
      const patch: Partial<typeof profile> = {};
      for (const field of ["name", "email", "phone_number"] as const) {
        if (profile[field].trim() !== (user?.[field] ?? "")) patch[field] = profile[field].trim();
      }
      await authApi.updateSeller(patch);
      await reloadUser();
      setSaveResult({ ok: patch.email ? "Profile saved. Verify your new email using the link above." : "Profile saved." });
    } catch (error) { setSaveResult({ err: errorMessage(error) }); }
    finally { setSaving(false); }
  };
  const uploadPicture = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) return setUploadResult({ err: "Use a JPEG, PNG, or WebP image." });
    if (file.size > 5 * 1024 * 1024) return setUploadResult({ err: "Profile pictures must be 5 MB or smaller." });
    setUploading(true);
    setUploadResult({});
    try {
      const intent = await authApi.createSellerProfilePictureUpload(file.type, file.size);
      const uploaded = await fetch(intent.upload_url, { method: "PUT", headers: { "Content-Type": file.type }, body: file });
      if (!uploaded.ok) throw new Error("Image upload failed.");
      await authApi.completeSellerProfilePictureUpload(intent.object_key, file.type, file.size);
      await reloadUser();
      setUploadResult({ ok: "Profile picture updated." });
    } catch (error) { setUploadResult({ err: errorMessage(error) }); }
    finally { setUploading(false); }
  };
  return (
    <>
      <PageHeader title="Profile" subtitle="Your seller account." />
      <section className="profile-preferences mb-6 flex flex-wrap items-center justify-between gap-4 rounded-xl border border-ink/10 p-5">
        <div className="min-w-0"><h2 className="text-sm font-semibold">Seller preferences</h2><p className="mt-2 text-sm text-ink/60">Choose your preferred name, currency, location, and email preferences.</p>
          <div className="mt-2 flex flex-wrap gap-2">{[preferences?.preferred_name, preferences?.currency, preferences?.country].filter(Boolean).map((value, index) => <span key={index} className="rounded-full border border-ink/10 bg-surface/70 px-2.5 py-1 text-xs text-ink/70">{value}</span>)}</div>
        </div>
        <Link to="/seller/onboarding" state={{ returnTo: "/seller/profile" }} className="profile-personalize shrink-0 rounded-lg px-4 py-2.5 text-xs font-semibold">Personalize Cartord</Link>
      </section>
      {!user?.is_verified && <div className="mb-6 rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900"><p className="font-semibold">Your email is not verified.</p><p className="mt-1">Verify your email before uploading inventory. Check your inbox and spam folder.</p><button type="button" className="mt-2 font-semibold underline" onClick={() => authApi.requestVerification("seller").then(() => setMessage("Verification email sent. Check your inbox and spam folder.")).catch((error) => setMessage(errorMessage(error)))}>Send verification email</button>{message && <p className="mt-2">{message}</p>}</div>}
      <div className="grid gap-6 xl:grid-cols-2">
        <form className="card space-y-4 p-6" onSubmit={saveProfile}>
          <div className="flex items-center gap-4">
            <div className="relative shrink-0">
              {user?.profile_picture_url ? <img src={user.profile_picture_url} alt="Profile" className="h-16 w-16 rounded-full object-cover" /> : <span className="flex h-16 w-16 items-center justify-center rounded-full bg-brand-600 text-xl font-bold text-white">{initials(user?.name || "?")}</span>}
              <label className={`absolute -bottom-1 -right-1 grid h-7 w-7 place-items-center rounded-full border-2 border-surface bg-white text-neutral-900 shadow-sm focus-within:ring-2 focus-within:ring-emerald-500 ${uploading ? "cursor-wait opacity-60" : "cursor-pointer hover:bg-neutral-100"}`} title={uploading ? "Uploading photo" : "Change profile picture"} aria-busy={uploading}>
                <Icon name="edit" size={13} />
                <input type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" aria-label="Upload profile picture" disabled={uploading} onChange={uploadPicture} />
              </label>
            </div>
            <div><p className="font-bold">{user?.name} {user?.is_verified && <span className="text-accent" title="Verified">✓</span>}</p><p className="text-sm text-ink/60">@{user?.username}</p></div>
          </div>
          <InlineError message={uploadResult.err} />
          <InlineSuccess message={uploadResult.ok} />
          <Input label="Full name" value={profile.name} onChange={(event) => setProfile({ ...profile, name: event.target.value })} required maxLength={200} disabled={saving} />
          <Input label="Email address" type="email" value={profile.email} onChange={(event) => setProfile({ ...profile, email: event.target.value })} required maxLength={254} disabled={saving} />
          <Input label="Username" value={user?.username ?? ""} readOnly disabled />
          <Input label="Phone number" type="tel" value={profile.phone_number} onChange={(event) => setProfile({ ...profile, phone_number: event.target.value })} maxLength={32} disabled={saving} />
          <InlineError message={saveResult.err} />
          <InlineSuccess message={saveResult.ok} />
          <Button type="submit" loading={saving}>Save changes</Button>
        </form>
        <div className="space-y-6">
          <ChangePasswordCard />

        </div>
      </div>
    </>
  );
}
