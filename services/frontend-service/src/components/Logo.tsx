import { Link } from "react-router-dom";
import { useTheme } from "../context/ThemeContext";

export function Logo({ to = "/", dark = false }: { to?: string; dark?: boolean }) {
  const { darkMode } = useTheme();
  const onDark = dark || darkMode;
  return (
    <Link
      to={to}
      className="inline-grid shrink-0 rounded-md"
      aria-label="Cartord home"
    >
      <img src="/cartord-logo-light.svg" width={520.56} height={120} alt="" className={`col-start-1 row-start-1 h-8 w-auto transition-opacity duration-300 motion-reduce:transition-none ${onDark ? "opacity-0" : "opacity-100"}`} />
      <img src="/cartord-logo-dark.svg" width={520.56} height={120} alt="" className={`col-start-1 row-start-1 h-8 w-auto transition-opacity duration-300 motion-reduce:transition-none ${onDark ? "opacity-100" : "opacity-0"}`} />
    </Link>
  );
}
