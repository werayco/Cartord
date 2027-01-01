import { useEffect, useRef, useState, type FormEvent } from "react";
import { authApi } from "../../api/auth";
import { Button } from "../ui/Button";
import { Input } from "../ui/Input";

export function GroqKeyPrompt() {
  const dialog = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  const [key, setKey] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    let active = true;
    authApi.groqApiKeyStatus().then((status) => {
      if (active && status.configured === false) setOpen(true);
    }).catch(() => undefined);
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (open) dialog.current?.showModal();
    else dialog.current?.close();
  }, [open]);

  useEffect(() => {
    if (!saved) return;
    const timeout = window.setTimeout(() => setSaved(false), 6000);
    return () => window.clearTimeout(timeout);
  }, [saved]);

  const dismiss = () => {
    setOpen(false);
    setKey("");
    setError("");
  };

  const save = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (saving) return;
    if (!key.trim()) {
      setError("Enter your Groq API key, or continue without one.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      await authApi.saveGroqApiKey(key.trim());
      dismiss();
      setSaved(true);
    } catch {
      setError("We couldn't save your API key. Please try again, or continue without one.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      {saved && (
        <div className="card fixed right-4 top-20 z-50 flex max-w-[calc(100%-2rem)] items-center gap-4 p-4 text-ink shadow-lg">
          <p role="status" className="text-sm font-semibold">Groq API key saved successfully.</p>
          <Button variant="ghost" size="sm" onClick={() => setSaved(false)} aria-label="Dismiss success message">Dismiss</Button>
        </div>
      )}
    <dialog
      ref={dialog}
      aria-labelledby="groq-prompt-title"
      aria-describedby="groq-prompt-description"
      className="card m-auto w-[calc(100%-2rem)] max-w-md max-h-[90dvh] overflow-y-auto p-6 text-ink backdrop:bg-fixed-ink/50"
      onCancel={dismiss}
      onClose={dismiss}
    >
      <form name="chat-groq-api-key" autoComplete="off" onSubmit={save} className="space-y-5">
        <div>
          <h2 id="groq-prompt-title" className="text-lg font-bold">Get the full chatbot experience</h2>
          <p id="groq-prompt-description" className="mt-2 text-sm leading-relaxed text-ink/70">
            Add your Groq API key for the full chatbot experience. You can continue without one, but some responses or features may be limited.
          </p>
        </div>
        <Input
          label="Groq API key"
          name="groq-api-key"
          data-lpignore="true"
          data-1p-ignore="true"
          type="password"
          autoComplete="new-password"
          autoFocus
          spellCheck={false}
          placeholder="gsk_..."
          value={key}
          onChange={(event) => setKey(event.target.value)}
          disabled={saving}
        />
        <p className="text-sm text-ink/70">
          Your key is encrypted before storage. Get a key from the{" "}
          <a href="https://console.groq.com/keys" target="_blank" rel="noopener noreferrer" className="font-semibold underline underline-offset-4">Groq Console</a>.
          {" "}You can also add it later in Settings.
        </p>
        {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
        <div className="flex flex-col gap-3 sm:flex-row sm:justify-end">
          <Button variant="outline" onClick={dismiss}>Continue without a key</Button>
          <Button type="submit" loading={saving}>Save API key</Button>
        </div>
      </form>
    </dialog>
    </>
  );
}
