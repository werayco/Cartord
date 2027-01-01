import { ThemeToggle } from "../../components/ui/ThemeToggle";
import { RouteContent } from "../../components/layout/RouteContent";
import { SidebarDrawer } from "../../components/layout/SidebarDrawer";
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { Link, useLocation } from "react-router-dom";
import { ChatSocket, submitAIMessageFeedback, type ChatCard, type ChatStatus, type IncomingChat } from "../../api/ai";
import { tokenStore } from "../../api/tokenStore";
import type { Product } from "../../api/types";
import { useAuth } from "../../context/AuthContext";
import { useOnboarding } from "../../context/OnboardingContext";
import { usePersisted } from "../../hooks/usePersisted";
import { useSpeechToText } from "../../hooks/useSpeechToText";
import { ProductCard } from "../../components/ProductCard";
import { Logo } from "../../components/Logo";
import { Icon } from "../../components/ui/Icon";
import { AssistantCards, AssistantMarkdown } from "../../components/chat/AssistantContent";
import { ThoughtTicker } from "../../components/chat/ThoughtTicker";
import { GroqKeyPrompt } from "../../components/chat/GroqKeyPrompt";
import { homeFor } from "../../lib/routes";
import { uid } from "../../lib/uid";

interface Message {
  id: string;
  from: "user" | "assistant";
  text: string;
  products?: Product[];
  cards?: ChatCard[];
  error?: boolean;
  thoughts?: string[];
  isThinking?: boolean;
  thoughtTickerVisible?: boolean;
  serverMessageId?: string;
  feedback?: "good" | "bad";
}
interface Conversation {
  id: string;
  serverId?: string;
  title: string;
  updatedAt: number;
  messages: Message[];
}

interface PendingMessage {
  conversationId: string;
  messageId: string;
}

// Reasoning-enabled models can spend more than a minute before the first
// visible answer token. Keep the client request alive long enough for the
// server-side stream to finish instead of appending a false timeout error.
const WAIT_MS = 180_000;
const INITIAL_THOUGHTS = [
  "Processing your request...",
  "Understanding what you need...",
  "Checking the relevant Cartord information...",
  "Planning the best answer...",
  "Putting the response together...",
];
const historyLabels = ["Today", "Yesterday", "Last 7 days", "Older"] as const;
const welcomeGreetings = [
  "How can I help you shop",
  "How can I help you",
  "What are we shopping for today",
  "What can I help you find",
  "Ready to find something you love",
] as const;
type HistoryLabel = (typeof historyLabels)[number];

function groupHistory(chats: Conversation[]) {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const yesterday = new Date(today);
  yesterday.setDate(today.getDate() - 1);
  const week = new Date(today);
  week.setDate(today.getDate() - 6);
  const groups: Record<HistoryLabel, Conversation[]> = { Today: [], Yesterday: [], "Last 7 days": [], Older: [] };
  for (const chat of chats) {
    const label = chat.updatedAt >= +today ? "Today"
      : chat.updatedAt >= +yesterday ? "Yesterday"
      : chat.updatedAt >= +week ? "Last 7 days" : "Older";
    groups[label].push(chat);
  }
  return groups;
}
const newConversation = (): Conversation => ({ id: uid(), title: "New chat", updatedAt: Date.now(), messages: [] });

export default function ChatPage() {
  const location = useLocation();
  const openFresh = (location.state as { newConversation?: boolean } | null)?.newConversation === true;
  const { user, role, logout, status: authStatus } = useAuth();
  const { profile } = useOnboarding();
  const currency = authStatus === "authed" && profile?.currency === "USD" ? "USD" : "NGN";
  const displayName = profile?.preferred_name.trim() || user?.name || user?.username;
  const [welcomeGreeting] = useState(() => welcomeGreetings[Math.floor(Math.random() * welcomeGreetings.length)]);
  const [chats, setChats] = usePersisted<Conversation[]>(user ? `cartord.${user.username}.chats` : null, []);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [status, setStatus] = useState<ChatStatus>("connecting");
  const [waiting, setWaiting] = useState(false);
  const [switchingChat, setSwitchingChat] = useState(false);
  const [sidebar, setSidebar] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [accountMenu, setAccountMenu] = useState(false);
  const [historySearch, setHistorySearch] = useState("");
  const [searchingHistory, setSearchingHistory] = useState(false);
  const [copyStatus, setCopyStatus] = useState<{ id: string; label: string } | null>(null);
  const socket = useRef<ChatSocket | null>(null);
  const activeRef = useRef<string | null>(null);
  const pendingRef = useRef<PendingMessage | null>(null);
  const stoppedMessageIds = useRef<Set<string>>(new Set());
  const speechBaseDraftRef = useRef("");
  const timer = useRef<number | undefined>(undefined);
  const bottom = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const prompt = (location.state as { transferPrompt?: string } | null)?.transferPrompt;
    if (prompt) {
      setDraft(prompt);
      window.history.replaceState({}, document.title, window.location.pathname);
    }
  }, [location.state]);

  const speech = useSpeechToText({
    onTranscript: useCallback((transcript: string) => {
      const base = speechBaseDraftRef.current;
      setDraft(base ? `${base} ${transcript}` : transcript);
    }, []),
  });

  const toggleMic = () => {
    if (!speech.listening) {
      speechBaseDraftRef.current = draft.trim();
    }
    speech.toggle();
  };

  const active = useMemo(() => chats.find((c) => c.id === activeId) ?? null, [chats, activeId]);
  const lastMessageId = active?.messages[active.messages.length - 1]?.id;
  const activePending = pendingRef.current;
  const pendingAssistantMessage =
    active && activePending?.conversationId === active.id
      ? active.messages.find((message) => message.id === `assistant-${activePending.messageId}`)
      : undefined;
  const latestThought =
    pendingAssistantMessage?.thoughts?.[pendingAssistantMessage.thoughts.length - 1] ?? "";
  activeRef.current = activeId;

  const append = useCallback(
    (id: string, msg: Message) =>
      setChats((all) =>
        all
          .map((c) => (c.id === id ? { ...c, updatedAt: Date.now(), messages: [...c.messages, msg] } : c))
          .sort((a, b) => b.updatedAt - a.updatedAt),
      ),
    [setChats],
  );

  const updateAssistantMessage = useCallback(
    (conversationId: string, messageId: string, update: (message: Message) => Message) =>
      setChats((all) =>
        all
          .map((chat) => {
            if (chat.id !== conversationId) return chat;
            const assistantId = `assistant-${messageId}`;
            const existing = chat.messages.find((message) => message.id === assistantId);
            const current = existing ?? {
              id: assistantId,
              from: "assistant" as const,
              text: "",
              thoughts: [],
            };
            const updated = update(current);
            return {
              ...chat,
              updatedAt: Date.now(),
              messages: existing
                ? chat.messages.map((message) => (message.id === assistantId ? updated : message))
                : [...chat.messages, updated],
            };
          })
          .sort((a, b) => b.updatedAt - a.updatedAt),
      ),
    [setChats],
  );

  const appendCard = useCallback(
    (conversationId: string, messageId: string, card: ChatCard) =>
      updateAssistantMessage(conversationId, messageId, (message) => ({
        ...message,
        cards: [...(message.cards ?? []), card],
        isThinking: false,
      })),
    [updateAssistantMessage],
  );

  const appendToken = useCallback(
    (conversationId: string, messageId: string, delta: string) =>
      updateAssistantMessage(conversationId, messageId, (message) => ({
        ...message,
        text: message.text + delta,
        isThinking: false,
      })),
    [updateAssistantMessage],
  );

  const appendThought = useCallback(
    (conversationId: string, messageId: string, thought: string) =>
      updateAssistantMessage(conversationId, messageId, (message) => ({
        ...message,
        thoughts:
          message.text || message.isThinking === false
            ? message.thoughts ?? []
            : [...(message.thoughts ?? []), thought],
        isThinking: !message.text && message.isThinking !== false,
        thoughtTickerVisible: !message.text && message.isThinking !== false,
      })),
    [updateAssistantMessage],
  );

  const finishAssistantMessage = useCallback(
    (
      conversationId: string,
      messageId: string,
      response?: { text?: string; products?: Product[]; card?: ChatCard; cards?: ChatCard[]; error?: boolean },
    ) =>
      updateAssistantMessage(conversationId, messageId, (message) => ({
        ...message,
        text:
          response?.text && message.text
            ? `${message.text}\n\n${response.text}`
            : response?.text || message.text,
        products: response?.products ?? message.products,
        cards: response?.cards?.length
          ? [...(message.cards ?? []), ...response.cards]
          : response?.card
            ? [...(message.cards ?? []), response.card]
            : message.cards,
        error: response?.error ?? message.error,
        isThinking: false,
      })),
    [updateAssistantMessage],
  );

  const clearThoughtTicker = useCallback(
    (conversationId: string, messageId: string) =>
      setChats((all) =>
        all.map((chat) =>
          chat.id !== conversationId
            ? chat
            : {
                ...chat,
                messages: chat.messages.map((message) =>
                  message.id === `assistant-${messageId}`
                    ? { ...message, thoughts: [], thoughtTickerVisible: false }
                    : message,
                ),
              },
        ),
      ),
    [setChats],
  );

  const onMessage = useCallback(
    (m: IncomingChat) => {
      const pending = pendingRef.current;
      if (m.messageId && stoppedMessageIds.current.has(m.messageId)) return;
      const id = pending?.conversationId ?? activeRef.current;

      if (m.type === "title") {
        if (m.title) {
          const title = m.title;
          setChats((all) =>
            all.map((chat) =>
              (m.conversationId && chat.serverId === m.conversationId) ||
              chat.id === pending?.conversationId
                ? { ...chat, title }
                : chat,
            ),
          );
        }
        return;
      }

      if (m.type === "ack") {
        if (id && m.conversationId) {
          setChats((all) =>
            all.map((chat) => (chat.id === id ? { ...chat, serverId: m.conversationId } : chat)),
          );
        }
        return;
      }

      if (m.type === "thought") {
        if (id && m.text) {
          appendThought(id, m.messageId ?? pending?.messageId ?? uid(), m.text);
        }
        return;
      }

      if (m.type === "token") {
        if (id && m.text) appendToken(id, m.messageId ?? pending?.messageId ?? uid(), m.text);
        return;
      }

      if (m.type === "card") {
        if (id && m.card) appendCard(id, m.messageId ?? pending?.messageId ?? uid(), m.card);
        return;
      }

      window.clearTimeout(timer.current);
      setWaiting(false);
      if (m.type === "done") {
        if (id && pending?.messageId) {
          finishAssistantMessage(id, pending.messageId);
          if (m.assistantMessageId) {
            setChats((all) => all.map((chat) => chat.id !== id ? chat : {
              ...chat,
              messages: chat.messages.map((message) => message.id === `assistant-${pending.messageId}`
                ? { ...message, serverMessageId: m.assistantMessageId }
                : message),
            }));
          }
        }
        pendingRef.current = null;
        return;
      }

      const incomingCards = m.cards?.length ? m.cards : m.card ? [m.card] : [];
      if (id && (m.text || m.products.length > 0 || incomingCards.length > 0)) {
        const assistantMessageId = m.messageId ?? pending?.messageId;
        if (assistantMessageId) {
          finishAssistantMessage(id, assistantMessageId, {
            text: m.text,
            products: m.products,
            cards: incomingCards,
            error: m.type === "error",
          });
        } else {
          append(id, {
            id: uid(),
            from: "assistant",
            text: m.text,
            products: m.products,
            cards: incomingCards,
            error: m.type === "error",
          });
        }
      }
      pendingRef.current = null;
    },
    [append, appendCard, appendThought, appendToken, finishAssistantMessage, setChats],
  );

  useEffect(() => {
    const token = tokenStore.get().access;
    if (!token) return;
    const s = new ChatSocket(token, { onStatus: setStatus, onMessage });
    socket.current = s;
    s.connect();
    return () => {
      window.clearTimeout(timer.current);
      s.close();
    };
  }, [onMessage]);

  useEffect(() => {
    if (!openFresh && !activeId && chats.length > 0) setActiveId(chats[0].id);
  }, [chats, activeId, openFresh]);

  useEffect(() => {
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    bottom.current?.scrollIntoView({ behavior: reduceMotion ? "instant" : "smooth", block: "end" });
  }, [activeId, active?.messages.length, latestThought, pendingAssistantMessage?.text, waiting]);

  const startNew = () => {
    setSwitchingChat(true);
    const c = newConversation();
    setChats((all) => [c, ...all]);
    setActiveId(c.id);
    setSidebar(false);
    window.setTimeout(() => setSwitchingChat(false), 220);
  };

  const deliver = (text: string) => {
    if (!text || waiting) return;
    let id = activeId;
    if (!id) {
      const c = newConversation();
      setChats((all) => [c, ...all]);
      setActiveId(c.id);
      activeRef.current = c.id;
      id = c.id;
    }
    const convId = id;
    setChats((all) => all.map((c) => (c.id === convId && c.messages.length === 0 ? { ...c, title: text.slice(0, 40) } : c)));
    const messageId = uid();
    append(convId, { id: messageId, from: "user", text });
    const serverId = chats.find((chat) => chat.id === convId)?.serverId;
    pendingRef.current = { conversationId: convId, messageId };
    if (socket.current?.send(text, messageId, serverId)) {
      updateAssistantMessage(convId, messageId, (message) => ({
        ...message,
        thoughts: INITIAL_THOUGHTS,
        isThinking: true,
        thoughtTickerVisible: true,
      }));
      setWaiting(true);
      timer.current = window.setTimeout(() => {
        setWaiting(false);
        pendingRef.current = null;
        finishAssistantMessage(convId, messageId, {
          text: "The assistant took too long to reply. Try sending your message again.",
          error: true,
        });
      }, WAIT_MS);
    } else {
      pendingRef.current = null;
      append(convId, { id: uid(), from: "assistant", text: "You're not connected to the assistant right now. Reconnecting; send your message again in a moment.", error: true });
    }
  };

  const stopResponse = () => {
    const messageId = pendingRef.current?.messageId;
    const conversationId = pendingRef.current?.conversationId;
    if (messageId) stoppedMessageIds.current.add(messageId);
    window.clearTimeout(timer.current);
    if (conversationId && messageId) {
      updateAssistantMessage(conversationId, messageId, (message) => ({
        ...message,
        thoughts: ["Stopped"],
        isThinking: false,
        thoughtTickerVisible: true,
      }));
    }
    setWaiting(false);
    pendingRef.current = null;
    if (messageId) socket.current?.stop(messageId);
  };

  const send = (e?: FormEvent) => {
    e?.preventDefault();
    if (speech.listening) speech.stop();
    speech.clearError();
    const text = draft.trim();
    if (!text || waiting) return;
    setDraft("");
    speechBaseDraftRef.current = "";
    deliver(text);
  };

  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  };

  const renameChat = (id: string, currentTitle: string) => {
    const title = window.prompt("Rename chat", currentTitle)?.trim();
    if (title) setChats((all) => all.map((chat) => chat.id === id ? { ...chat, title: title.slice(0, 100) } : chat));
  };

  const deleteChat = (id: string) => {
    setChats((all) => all.filter((c) => c.id !== id));
    if (activeId === id) setActiveId(null);
  };

  const statusLabel = status === "open" ? "Online" : status === "connecting" ? "Connecting..." : "Reconnecting...";

  const history = groupHistory(chats.filter((chat) => chat.title.toLowerCase().includes(historySearch.toLowerCase())));

  const copyReply = async (message: Message) => {
    try {
      await navigator.clipboard.writeText(message.text);
      setCopyStatus({ id: message.id, label: "Copied" });
    } catch {
      setCopyStatus({ id: message.id, label: "Could not copy" });
    }
  };

  const rateReply = async (message: Message, feedback: "good" | "bad") => {
    const conversationId = active?.serverId;
    if (!conversationId || !message.serverMessageId) return;
    try {
      await submitAIMessageFeedback(conversationId, message.serverMessageId, feedback);
      setChats((all) => all.map((chat) => chat.id !== activeId ? chat : {
        ...chat,
        messages: chat.messages.map((item) => item.id === message.id ? { ...item, feedback } : item),
      }));
    } catch {
      // Keep the controls usable if the request fails; the server remains the source of truth.
    }
  };

  const list = (
    <div className="chat-sidebar-panel flex h-full min-h-0 flex-col bg-surface p-4">
      <div className="flex items-center justify-between gap-2 px-1 py-2">
        <Logo to={homeFor(role)} />
        <div className="ml-auto flex items-center">
          <button type="button" onClick={() => { setSearchingHistory((value) => !value); setHistorySearch(""); }} className="rounded-full p-2 text-ink/60 hover:bg-ink/5" aria-label="Search chats" aria-expanded={searchingHistory}><Icon name="search" size={20} /></button>
          <button type="button" onClick={() => setCollapsed(true)} className="hidden rounded-full p-2 text-ink/60 hover:bg-ink/5 lg:inline-flex" aria-label="Collapse chat sidebar"><Icon name="panelLeft" size={20} /></button>
        </div>
        <button type="button" onClick={() => setSidebar(false)} className="rounded-md p-2 hover:bg-ink/5 lg:hidden" aria-label="Close chats">
          <Icon name="x" size={16} />
        </button>
      </div>
      {searchingHistory && <input autoFocus value={historySearch} onChange={(event) => setHistorySearch(event.target.value)} aria-label="Search conversation history" placeholder="Search chats" className="mt-3 w-full rounded-full border border-ink/10 bg-transparent px-4 py-2 text-sm" />}
      <nav aria-label="Chat actions" className="mt-4 space-y-1">
        <button type="button" onClick={startNew} className="chat-new-action flex w-full items-center gap-3 rounded-full px-4 py-3 text-sm">
          <Icon name="edit" size={20} /> New chat
        </button>
        <Link to={homeFor(role)} className="flex items-center gap-2 rounded-lg px-2 py-2 text-sm hover:bg-ink/5">
          <Icon name="arrow" size={15} className="rotate-180" /> Back
        </Link>
      </nav>
      <nav aria-label="Conversation history" className="chat-history mt-6 flex-1 space-y-7 overflow-y-auto px-1 pb-2">
        {!chats.length && <p className="px-1 text-xs text-ink/60">Your conversations will appear here.</p>}
        {historyLabels.map((label) => history[label].length > 0 && (
          <div key={label}>
            <h2 className="mb-1 px-1 text-xs font-medium text-ink/55">{label}</h2>
            <ul className="space-y-0.5">
              {history[label].map((chat) => (
                <li key={chat.id} className={`chat-history-item group flex items-center rounded-lg hover:bg-ink/5 ${chat.id === activeId ? "chat-history-active" : ""}`}>
                  <button type="button" onClick={() => { setActiveId(chat.id); setSidebar(false); }} aria-current={chat.id === activeId ? "true" : undefined} title={chat.title} className="min-w-0 flex-1 truncate rounded-lg px-2 py-2 text-left text-sm">
                    {chat.title}
                  </button>
                  <details className="chat-history-actions" onKeyDown={(event) => { if (event.key === "Escape") event.currentTarget.open = false; }}>
                    <summary aria-label={`Actions for ${chat.title}`} title="Chat actions">•••</summary>
                    <div className="chat-history-menu">
                      <button type="button" onClick={(event) => { event.currentTarget.closest("details")?.removeAttribute("open"); renameChat(chat.id, chat.title); }}><Icon name="edit" size={13} /> Rename</button>
                      <button type="button" onClick={() => deleteChat(chat.id)}><Icon name="trash" size={13} /> Delete</button>
                    </div>
                  </details>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>
      <div className="chat-sidebar-account relative mt-3 py-3">
        {accountMenu && (
          <div className="absolute bottom-[calc(100%+0.5rem)] left-0 right-0 z-20 rounded-xl border border-ink/10 bg-surface p-1.5 shadow-xl" role="menu">
            <Link to={role === "seller" ? "/seller/profile" : "/buyer/profile"} onClick={() => setAccountMenu(false)} className="flex items-center gap-2 rounded-lg px-3 py-2 text-sm hover:bg-ink/5" role="menuitem">
              <Icon name="user" size={16} /> Profile
            </Link>
            <Link to={homeFor(role)} onClick={() => setAccountMenu(false)} className="flex items-center gap-2 rounded-lg px-3 py-2 text-sm hover:bg-ink/5" role="menuitem">
              <Icon name="home" size={16} /> Home
            </Link>
            <button type="button" onClick={logout} className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm text-red-700 hover:bg-red-50" role="menuitem">
              <Icon name="logout" size={16} /> Log out
            </button>
          </div>
        )}
        <div className="flex items-center gap-2 px-1">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center overflow-hidden rounded-full bg-brand-600 text-xs font-bold text-white">
            {user?.profile_picture_url ? <img src={user.profile_picture_url} alt="" className="h-full w-full object-cover" /> : (user?.name || user?.username || "?").slice(0, 1).toUpperCase()}
          </div>
          <span className="min-w-0 flex-1 truncate text-sm font-semibold">{user?.name || user?.username || "Account"}</span>
          <button type="button" onClick={() => setAccountMenu((open) => !open)} className="rounded-lg p-2 text-ink/70 hover:bg-ink/5 hover:text-ink" aria-label="Account settings" aria-expanded={accountMenu}>
            <Icon name="settings" size={18} />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <RouteContent className="chat-reference fluid-backdrop flex h-dvh w-full overflow-hidden bg-canvas">
      {authStatus === "authed" && role === "buyer" && user && <GroqKeyPrompt key={user.username} />}
      <aside id="chat-sidebar" aria-label="Chat sidebar" data-collapsed={collapsed} className="chat-sidebar sidebar-clip hidden shrink-0 lg:block">
        {collapsed ? (
          <div className="chat-sidebar-rail flex h-full flex-col items-center gap-3 py-4">
            <button type="button" onClick={() => setCollapsed(false)} className="chat-rail-logo relative grid h-12 w-12 place-items-center rounded-full hover:bg-ink/10" aria-label="Open sidebar" title="Open sidebar" aria-expanded={false} aria-controls="chat-sidebar">
              <img src="/cartord-icon.svg" alt="" className="chat-rail-mark w-8" />
              <Icon name="panelLeft" size={22} className="chat-rail-expand absolute" />
            </button>
            <button type="button" onClick={startNew} className="grid h-11 w-11 place-items-center rounded-full bg-ink/5 hover:bg-ink/10" aria-label="New chat" title="New chat"><Icon name="edit" size={22} /></button>
            <button type="button" onClick={() => { setCollapsed(false); setSearchingHistory(true); }} className="grid h-11 w-11 place-items-center rounded-full hover:bg-ink/10" aria-label="Search chats" title="Search chats"><Icon name="search" size={22} /></button>
            <Link to={homeFor(role)} className="grid h-11 w-11 place-items-center rounded-full hover:bg-ink/10" aria-label="Back to dashboard" title="Back to dashboard"><Icon name="home" size={22} /></Link>
            <div className="mt-auto flex flex-col items-center gap-4">
              <button type="button" onClick={() => { setCollapsed(false); setAccountMenu(true); }} className="grid h-11 w-11 place-items-center rounded-full hover:bg-ink/10" aria-label="Account settings" title="Account settings"><Icon name="settings" size={22} /></button>
              <Link to={role === "seller" ? "/seller/profile" : "/buyer/profile"} aria-label="Profile" title={user?.name || user?.username || "Profile"} className="flex h-9 w-9 items-center justify-center overflow-hidden rounded-full bg-brand-600 text-sm font-semibold text-white">
                {user?.profile_picture_url ? <img src={user.profile_picture_url} alt="" className="h-full w-full object-cover" /> : (user?.name || user?.username || "?").slice(0, 1).toUpperCase()}
              </Link>
            </div>
          </div>
        ) : <div className="chat-sidebar-content h-full">{list}</div>}
      </aside>
      <SidebarDrawer open={sidebar} label="Chats" onClose={() => setSidebar(false)}>{list}</SidebarDrawer>

      <section className={`chat-reference-main relative flex min-w-0 flex-1 flex-col bg-[radial-gradient(ellipse_at_45%_85%,var(--chat-glow),transparent_75%)] ${!active || active.messages.length === 0 ? "chat-is-empty" : ""} ${switchingChat ? "chat-switching" : ""}`}>
        <header className="flex items-center gap-2 px-2 py-3 sm:px-4">
          <button type="button" className="rounded-lg p-2 hover:bg-ink/5 lg:hidden" onClick={() => setSidebar(true)} aria-label="Open chats" aria-expanded={sidebar}>
            <Icon name="menu" size={20} />
          </button>
          <p role="status" className="ml-auto flex items-center gap-1.5 rounded-full bg-surface px-2.5 py-1.5 text-xs text-ink/70">
            <span className={`h-1.5 w-1.5 rounded-full ${status === "open" ? "chat-online-dot bg-emerald-500" : "bg-amber-500"}`} />
            {statusLabel}
          </p>
          <button
            type="button"
            onClick={startNew}
            className="rounded-lg p-2 hover:bg-ink/5"
            aria-label="New chat"
            title="New chat"
          >
            <Icon name="edit" size={18} />
          </button>
          <ThemeToggle />
        </header>

        <div className="min-h-0 flex-1 overflow-y-auto px-3 sm:px-5" aria-live="polite">
          <div className="mx-auto max-w-[38rem] space-y-5 pb-4 pt-6 sm:pt-10">
            {(!active || active.messages.length === 0) && (
              <div className="mx-auto mt-8 max-w-md text-center">
                
                <h2 className="chat-welcome-title mt-5 text-xl font-semibold">{welcomeGreeting}{displayName ? `, ${displayName}` : ""}?</h2>
                <p className="chat-welcome-subtitle mt-2 text-sm text-ink/60">Ask about products, compare options, or get answers about orders and returns.</p>
              </div>
            )}
            {active?.messages.map((m) => (
              <div key={m.id} className={`motion-enter flex ${m.from === "user" ? "justify-end" : "justify-start"}`}>
                <div className={`min-w-0 space-y-2 break-words ${m.from === "user" ? "max-w-[90%] sm:max-w-[78%]" : "w-full"}`}>
                  {m.thoughtTickerVisible && active && (
                    <ThoughtTicker
                      active={Boolean(m.isThinking)}
                      thoughts={m.thoughts ?? []}
                      onExited={() => clearThoughtTicker(active.id, m.id.slice("assistant-".length))}
                    />
                  )}
                  {m.text && m.from === "assistant" && !m.error ? (
                    <>
                      <AssistantMarkdown text={m.text} />
                      {!m.isThinking && (!waiting || pendingAssistantMessage?.id !== m.id) && (
                        <div className="flex items-center gap-2">
                          <button type="button" onClick={() => void copyReply(m)} title="Copy reply" aria-label="Copy reply" className="rounded-md bg-surface/75 p-1.5 text-ink/70 hover:bg-surface hover:text-ink">
                            <Icon name="clipboard" size={14} />
                          </button>
                          {m.serverMessageId && active?.serverId && (
                            <>
                              <button type="button" onClick={() => void rateReply(m, "good")} title="Good response" aria-label="Good response" className={`rounded-md p-1.5 hover:bg-surface ${m.feedback === "good" ? "bg-green-100 text-green-700" : "bg-surface/75 text-ink/70"}`}>
                                <Icon name="thumbUp" size={14} />
                              </button>
                              <button type="button" onClick={() => void rateReply(m, "bad")} title="Bad response" aria-label="Bad response" className={`rounded-md p-1.5 hover:bg-surface ${m.feedback === "bad" ? "bg-red-100 text-red-700" : "bg-surface/75 text-ink/70"}`}>
                                <Icon name="thumbDown" size={14} />
                              </button>
                            </>
                          )}
                          {copyStatus?.id === m.id && <span role="status" className="text-xs text-ink/65">{copyStatus.label}</span>}
                        </div>
                      )}
                    </>
                  ) : m.text ? (
                    <p className={`whitespace-pre-wrap rounded-2xl px-4 py-2.5 text-sm ${m.from === "user" ? "rounded-br-sm bg-surface text-ink" : "rounded-bl-sm bg-red-50 text-red-700"}`}>
                      {m.text}
                    </p>
                  ) : null}
                  {m.cards && m.cards.length > 0 && (
                    <AssistantCards
                      cards={m.cards}
                      onChoose={
                        m.id === lastMessageId && !waiting && status === "open"
                          ? deliver
                          : undefined
                      }
                    />
                  )}
                  {m.products && m.products.length > 0 && (
                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                      {m.products.map((p) => <ProductCard key={p.sku || p.name} product={p} compact />)}
                    </div>
                  )}
                </div>
              </div>
            ))}
            <div ref={bottom} />
          </div>
        </div>

        <div className={`px-2 pb-2 pt-2 sm:px-5 ${!active || active.messages.length === 0 ? "chat-composer-empty" : ""}`}>
          <form onSubmit={send} className="chat-composer mx-auto max-w-3xl rounded-2xl border border-ink/10 bg-surface p-2.5">
            <textarea
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={onKey}
              rows={2}
              aria-label="Message"
              placeholder={speech.listening ? "Listening" : "How can I help you?"}
              className="block w-full resize-y rounded-lg bg-transparent px-1.5 py-1 text-sm placeholder:text-ink/55"
              style={{ maxHeight: "8rem" }}
            />
            {speech.error && (
              <p role="alert" className="px-1.5 pb-1 text-xs text-red-500">
                {speech.error}
              </p>
            )}
            <div className="mt-1 flex items-center justify-between gap-3">
              <span className="flex items-center gap-1.5 pl-1.5 text-xs font-medium text-ink/70">
                <Icon name="shield" size={14} /> Shopping & account help
                {speech.listening && (
                  <span className="ml-1 inline-flex items-center gap-1 text-red-500">
                    <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-red-500" />
                    Listening
                  </span>
                )}
              </span>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={toggleMic}
                  disabled={!speech.supported || waiting}
                  aria-pressed={speech.listening}
                  aria-label={speech.listening ? "Stop voice input" : "Start voice input"}
                  title={
                    !speech.supported
                      ? "Speech recognition is not supported in this browser"
                      : speech.listening
                        ? "Stop voice input"
                        : "Start voice input"
                  }
                  className={`grid h-8 w-8 shrink-0 place-items-center rounded-lg transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${
                    speech.listening
                      ? "bg-red-500/15 text-red-500 ring-1 ring-red-500/40"
                      : "text-ink/70 hover:bg-ink/5 hover:text-ink"
                  }`}
                >
                  <Icon name="mic" size={17} />
                </button>
                {waiting ? (
                  <button type="button" onClick={stopResponse} className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-emerald-500 text-white shadow-sm hover:bg-emerald-600" aria-label="Stop response" title="Stop response">
                    <span className="h-3.5 w-3.5 rounded-sm bg-current" />
                  </button>
                ) : (
                  <button type="submit" disabled={!draft.trim() || status !== "open"} className="chat-send-button grid h-8 w-8 shrink-0 place-items-center rounded-lg text-white disabled:cursor-not-allowed" aria-label="Send message">
                    <Icon name="arrow" size={17} className="-rotate-90" />
                  </button>
                )}
              </div>
            </div>
          </form>
          {(!active || active.messages.length === 0) && (
            <div className="chat-starters mx-auto mt-4 grid max-w-3xl grid-cols-1 gap-2 sm:grid-cols-2">
              {[
                { title: "Find products", prompt: `Show me product under ${currency} xxxx`, icon: "search" as const },
                { title: "Track an order", prompt: "what is the status of my order?", icon: "package" as const },
                { title: "Wallet & transfers", prompt: "I want to make a transfer", icon: "wallet" as const },
                { title: "Returns & help", prompt: "How do I return an item?", icon: "chat" as const },
              ].map(({title, prompt, icon}) => (
                <button type="button" key={title} onClick={() => { setDraft(prompt); document.querySelector<HTMLTextAreaElement>('textarea[aria-label="Message"]')?.focus(); }} className="chat-starter-card">
                  <span className="chat-starter-icon"><Icon name={icon} size={17} /></span>
                  <span><strong>{title}</strong><small>{prompt}</small></span>
                  <Icon name="arrow" size={14} className="chat-starter-arrow" />
                </button>
              ))}
            </div>
          )}
        </div>
      </section>
    </RouteContent>
  );
}
