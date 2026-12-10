import { createContext, useContext, useLayoutEffect, useState, type ReactNode } from "react";

const storageKey = "cartord.landing.dark-mode";
const ThemeContext = createContext<{ darkMode: boolean; toggleTheme: () => void } | null>(null);

function readTheme() {
  try {
    return localStorage.getItem(storageKey) === "true";
  } catch {
    return false;
  }
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [darkMode, setDarkMode] = useState(readTheme);

  useLayoutEffect(() => {
    document.documentElement.dataset.theme = darkMode ? "dark" : "light";
    try {
      localStorage.setItem(storageKey, String(darkMode));
    } catch {
      // The theme still works for the current session.
    }
  }, [darkMode]);

  return (
    <ThemeContext.Provider value={{ darkMode, toggleTheme: () => setDarkMode((current) => !current) }}>
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme() {
  const theme = useContext(ThemeContext);
  if (!theme) throw new Error("useTheme requires ThemeProvider");
  return theme;
}
