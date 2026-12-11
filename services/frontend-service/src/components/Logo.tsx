import { Link } from "react-router-dom";
import { useTheme } from "../context/ThemeContext";

export function Logo({ to = "/", dark = false }: { to?: string; dark?: boolean }) {
  const { darkMode } = useTheme();
  return (
    <Link
      to={to}
      className="inline-flex shrink-0 items-center gap-1.5 rounded-md"
      aria-label="Cartord home"
    >
      {dark || darkMode ? (
        <img src="/cartord-logo-ii.png" alt="" className="h-8 w-auto" />
      ) : (
        <>
          <img src="/cartord-logo-alone.png" alt="" className="h-7 w-9 object-contain" />
          <span aria-hidden="true" className="text-lg font-extrabold tracking-tight text-ink">cartord</span>
        </>
      )}
    </Link>
  );
}
