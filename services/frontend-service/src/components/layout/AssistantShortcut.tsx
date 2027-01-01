import { Link, useLocation } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { Icon } from "../ui/Icon";

export function AssistantShortcut() {
  const { status, role } = useAuth();
  const location = useLocation();

  if (status !== "authed" || role !== "buyer" || location.pathname === "/chat") return null;

  return (
    <Link
      to="/chat"
      state={{ newConversation: true }}
      aria-label="Open AI assistant"
      title="Cartord AI"
      className="assistant-shortcut action-primary fixed bottom-5 right-5 z-40 flex h-14 w-14 items-center justify-center rounded-full text-white shadow-xl transition hover:scale-105 focus:outline-none focus:ring-4 focus:ring-brand-300"
    >
      <Icon name="chat" size={24} />
    </Link>
  );
}
