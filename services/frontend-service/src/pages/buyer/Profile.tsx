import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { authApi } from "../../api/auth";
import { errorMessage } from "../../api/http";
import { useAuth } from "../../context/AuthContext";
import { Button } from "../../components/ui/Button";
import { Input } from "../../components/ui/Input";
import { PageHeader } from "../../components/ui/StatCard";
import { GapNotice, InlineError, InlineSuccess } from "../../components/ui/feedback";
import { ChangePasswordCard } from "../shared/AccountSecurity";
import { email as isEmail, hasErrors, required, type Errors } from "../../lib/validate";
import { initials } from "../../lib/format";
import { Icon } from "../../components/ui/Icon";

export default function BuyerProfile() {
  const { user, reloadUser } = useAuth();
  const [form, setForm] = useState({ name: "", email: "", shipping_address: "", phone_number: "", profile_picture_url: "" });
  const [errors, setErrors] = useState<Errors>({});
  const [msg, setMsg] = useState<{ ok?: string; err?: string }>({});
  const [busy, setBusy] = useState(false);
  const [groqKey, setGroqKey] = useState("");
  const [keyConfigured, setKeyConfigured] = useState(false);

  useEffect(() => {
    if (user) {
      setForm({ name: user.name, email: user.email, shipping_address: user.shipping_address ?? "", phone_number: user.phone_number ?? "", profile_picture_url: user.profile_picture_url ?? "" });
      authApi.groqApiKeyStatus().then((status) => setKeyConfigured(Boolean(status.configured))).catch(() => undefined);
    }
  }, [user]);

  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const uploadProfilePicture = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!file.type.startsWith("image/")) return setMsg({ err: "Please select an image file." });
    if (file.size > 5 * 1024 * 1024) return setMsg({ err: "Profile pictures must be 5 MB or smaller." });
    setBusy(true);
    setMsg({});
    try {
      const intent = await authApi.createBuyerProfilePictureUpload(file.type, file.size);
      const uploaded = await fetch(intent.upload_url, {
        method: "PUT",
        headers: { "Content-Type": file.type, "Content-Length": String(file.size) },
        body: file,
      });
      if (!uploaded.ok) throw new Error("Image upload failed.");
      const user = await authApi.completeBuyerProfilePictureUpload(
        intent.object_key, file.type, file.size
      );
      setForm((current) => ({ ...current, profile_picture_url: user.profile_picture_url ?? "" }));
      await reloadUser();
      setMsg({ ok: "Profile picture updated." });
    } catch (err) {
      setMsg({ err: errorMessage(err) });
    } finally {
      setBusy(false);
    }
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const next: Errors = { name: required(form.name, "Full name"), email: required(form.email, "Email") ?? isEmail(form.email), shipping_address: required(form.shipping_address, "Shipping address") };
    setErrors(next);
    if (hasErrors(next) || !user) return;
    const patch: Record<string, string> = {};
    if (form.name !== user.name) patch.name = form.name.trim();
    if (form.email !== user.email) patch.email = form.email.trim();
    if (form.shipping_address !== (user.shipping_address ?? "")) patch.shipping_address = form.shipping_address.trim();
    if (form.phone_number !== (user.phone_number ?? "")) patch.phone_number = form.phone_number.trim();
    if (Object.keys(patch).length === 0) return setMsg({ ok: "Nothing to update." });
    setBusy(true);
    setMsg({});
    try {
      await authApi.updateBuyer(patch);
      await reloadUser();
      setMsg({ ok: "Profile updated." });
    } catch (err) {
      setMsg({ err: errorMessage(err) });
    } finally {
      setBusy(false);
    }
  };

  const saveGroqKey = async () => {
    if (!groqKey.trim()) return setMsg({ err: "Enter a Groq API key." });
    setBusy(true); setMsg({});
    try { await authApi.saveGroqApiKey(groqKey.trim()); setGroqKey(""); setKeyConfigured(true); setMsg({ ok: "Groq API key saved securely." }); }
    catch (err) { setMsg({ err: errorMessage(err) }); } finally { setBusy(false); }
  };

  const removeGroqKey = async () => {
    setBusy(true); setMsg({});
    try { await authApi.deleteGroqApiKey(); setKeyConfigured(false); setMsg({ ok: "Groq API key removed." }); }
    catch (err) { setMsg({ err: errorMessage(err) }); } finally { setBusy(false); }
  };

  return (
    <>
      <PageHeader title="My profile" subtitle="Manage your account information." />
      <section className="card flex flex-wrap items-center justify-between gap-4 p-6">
        <div><h2 className="font-semibold">Your shopping preferences</h2><p className="mt-1 text-sm text-ink/65">Update your interests, budget, and the recommendations you want to see.</p></div>
        <Link to="/onboarding" state={{ returnTo: "/buyer/profile" }} className="rounded-full bg-fixed-ink px-5 py-3 text-sm font-semibold text-white">Personalize Cartord</Link>
      </section>
      {!user?.is_verified && <div className="mb-6 rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900"><p className="font-semibold">Your email is not verified.</p><p className="mt-1">Request a verification email, then check your inbox and spam folder.</p><button type="button" className="mt-2 font-semibold underline" onClick={() => authApi.requestVerification("buyer").then(() => setMsg({ ok: "Verification email sent. Check your inbox and spam folder." })).catch((error) => setMsg({ err: errorMessage(error) }))}>Send verification email</button></div>}
      <div className="grid gap-6 xl:grid-cols-2">
        <form onSubmit={submit} className="card space-y-4 p-6" noValidate>
          <div className="flex items-center gap-4">
            <div className="relative">
              {form.profile_picture_url ? <img src={form.profile_picture_url} alt="Profile" className="h-16 w-16 rounded-full object-cover" /> : <span className="flex h-16 w-16 items-center justify-center rounded-full bg-brand-600 text-xl font-bold text-white">{initials(user?.name || "?")}</span>}
              <label className="absolute -bottom-1 -right-1 flex h-7 w-7 cursor-pointer items-center justify-center rounded-full border-2 border-surface bg-white text-slate-900 shadow-md transition hover:scale-105 hover:bg-brand-50 dark:border-surface dark:bg-white dark:text-slate-900" title="Upload profile picture">
                <Icon name="edit" size={13} />
                <input type="file" accept="image/*" className="sr-only" onChange={uploadProfilePicture} />
              </label>
            </div>
            <div>
              <p className="font-bold">{user?.name} {user?.is_verified && <span className="text-accent" title="Verified">✓</span>}</p>
              <p className="text-sm text-ink/60">@{user?.username}</p>
            </div>
          </div>
          <Input label="Full name" value={form.name} onChange={set("name")} error={errors.name} />
          <Input label="Email address" type="email" value={form.email} onChange={set("email")} error={errors.email} />
          <Input label="Username" value={user?.username ?? ""} disabled hint="Your username is your sign-in name and can't be changed here." readOnly />
          <Input label="Shipping address" value={form.shipping_address} onChange={set("shipping_address")} error={errors.shipping_address} />
          <Input label="Phone number" type="tel" value={form.phone_number} onChange={set("phone_number")} />
          <InlineError message={msg.err} />
          <InlineSuccess message={msg.ok} />
          <Button type="submit" loading={busy}>Save changes</Button>
        </form>
        <div className="space-y-6">
          <div className="card space-y-4 p-6">
            <div><h2 className="font-bold">AI provider key</h2><p className="mt-1 text-sm text-ink/60">Use your own Groq API key for AI chats. It is encrypted before storage and never shown again.</p></div>
            <Input label="Groq API key" type="password" value={groqKey} onChange={(e) => setGroqKey(e.target.value)} placeholder={keyConfigured ? "Key saved — enter a new key to replace it" : "gsk_..."} />
            <div className="flex gap-3"><Button type="button" loading={busy} onClick={saveGroqKey}>Save key</Button>{keyConfigured && <Button type="button" variant="outline" loading={busy} onClick={removeGroqKey}>Remove key</Button>}</div>
          </div>
          <ChangePasswordCard />
        </div>
      </div>
    </>
  );
}
