import { useTheme } from "../../context/ThemeContext";
import { Icon } from "./Icon";

export function ThemeToggle({ className = "" }: { className?: string }) {
  const { darkMode, toggleTheme } = useTheme();

  return (
    <button
      type="button"
      onClick={toggleTheme}
      aria-label="Dark mode"
      aria-pressed={darkMode}
      title={darkMode ? "Use light mode" : "Use dark mode"}
      className={`grid h-9 w-9 shrink-0 place-items-center rounded-full border border-current/20 transition-colors hover:bg-current/10 ${className}`}
    >
      <Icon name={darkMode ? "sun" : "moon"} size={17} />
    </button>
  );
}
