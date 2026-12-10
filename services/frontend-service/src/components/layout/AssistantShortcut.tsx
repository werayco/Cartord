import { Link, useLocation } from "react-router-dom";
import { useState } from "react";
import { useAuth } from "../../context/AuthContext";
import { Icon } from "../ui/Icon";
import { ChatSocket, type ChatStatus, type IncomingChat } from "../../api/ai";
import { tokenStore } from "../../api/tokenStore";
import { uid } from "../../lib/uid";
import { useEffect, useRef } from "react";

export function AssistantShortcut() {
  const { status, role } = useAuth();
  const location = useLocation();
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const [messages, setMessages] = useState<Array<{ role: "assistant" | "user"; text: string }>>([
    { role: "assistant", text: "Hi! What can I help you find today?" },
  ]);
  const [aiStatus, setAiStatus] = useState<ChatStatus>("connecting");
  const socket = useRef<ChatSocket | null>(null);
  const pending = useRef<number | null>(null);

  useEffect(() => {
    const token = tokenStore.get().access;
    if (!token) { setAiStatus("closed"); return; }
    const onMessage = (incoming: IncomingChat) => {
      if (!incoming.text) return;
      setMessages((current) => {
        const index = pending.current;
        if (index === null || !current[index] || current[index].role !== "assistant") return [...current, { role: "assistant", text: incoming.text }];
        return current.map((message, i) => i === index ? { ...message, text: message.text + incoming.text } : message);
      });
    };
    const client = new ChatSocket(token, { onStatus: setAiStatus, onMessage });
    socket.current = client;
    client.connect();
    return () => { client.close(); socket.current = null; };
  }, []);

  if (status !== "authed" || role !== "buyer" || location.pathname === "/chat") return null;

  return (
    <>
      {open && (
        <section className="motion-enter fixed bottom-24 right-5 z-40 flex h-[min(32rem,calc(100vh-8rem))] w-[min(24rem,calc(100vw-2.5rem))] flex-col overflow-hidden rounded-2xl border border-ink/10 bg-surface shadow-2xl" aria-label="AI assistant mini chat">
          <div className="flex items-center justify-between border-b border-ink/10 bg-brand-50 px-4 py-3">
            <div>
              <p className="text-sm font-bold">Cartord assistant</p>
              <p className="flex items-center gap-1.5 text-xs text-ink/55"><span className={`h-1.5 w-1.5 rounded-full ${aiStatus === "open" ? "bg-emerald-500" : "bg-amber-500"}`} />{aiStatus === "open" ? "AI active" : aiStatus === "connecting" ? "Connecting…" : "AI unavailable"}</p>
            </div>
            <button type="button" onClick={() => setOpen(false)} className="rounded-full p-1.5 hover:bg-ink/10" aria-label="Close assistant"><Icon name="x" size={16} /></button>
          </div>
          <div className="flex-1 space-y-3 overflow-y-auto p-4">
            {messages.map((message, index) => (
              <p key={`${message.role}-${index}`} className={`max-w-[85%] rounded-2xl px-3 py-2 text-sm ${message.role === "user" ? "ml-auto rounded-tr-sm bg-brand-600 text-white" : "rounded-tl-sm bg-brand-50 text-ink/75"}`}>{message.text}</p>
            ))}
          </div>
          <div className="space-y-3 border-t border-ink/10 p-4">
            <form onSubmit={(event) => { event.preventDefault(); const text = draft.trim(); if (!text || aiStatus !== "open") return; const messageId = uid(); setMessages((current) => { pending.current = current.length + 1; return [...current, { role: "user", text }, { role: "assistant", text: "" }]; }); socket.current?.send(text, messageId); setDraft(""); }} className="flex items-center gap-2 rounded-xl border border-ink/15 bg-surface p-1.5">
              <input value={draft} onChange={(event) => setDraft(event.target.value)} placeholder="Ask anything..." className="min-w-0 flex-1 bg-transparent px-2 text-sm outline-none placeholder:text-ink/40" aria-label="Ask the assistant" />
              <button type="submit" disabled={!draft.trim() || aiStatus !== "open"} className="action-primary grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-brand-600 text-white disabled:opacity-40" aria-label="Send message"><Icon name="arrow" size={15} /></button>
            </form>
            <Link to="/chat" className="block text-center text-xs font-semibold text-accent hover:underline">Open full assistant</Link>
          </div>
        </section>
      )}
      <button
      type="button"
      onClick={() => setOpen((value) => !value)}
      aria-label="Open AI assistant"
      title="AI assistant"
      aria-expanded={open}
      className="assistant-shortcut action-primary fixed bottom-5 right-5 z-40 flex h-14 w-14 items-center justify-center rounded-full text-white shadow-xl transition hover:scale-105 focus:outline-none focus:ring-4 focus:ring-brand-300"
    >
      <Icon name="chat" size={24} />
      </button>
    </>
  );
}
