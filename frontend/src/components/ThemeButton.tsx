import { Moon, Sun } from "lucide-react";
import { useState } from "react";

type Theme = "light" | "dark";
const KEY = "theme";

const apply = (theme: Theme) => {
  document.documentElement.style.colorScheme = theme;
};

export function applySavedTheme() {
  try {
    const saved = localStorage.getItem(KEY);
    if (saved === "light" || saved === "dark") apply(saved);
  } catch {
    // Storage can be blocked. The page then follows the system setting.
  }
}

const current = (): Theme =>
  (document.documentElement.style.colorScheme as Theme) ||
  (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");

export function ThemeButton() {
  const [theme, setTheme] = useState(current);
  const other = theme === "dark" ? "light" : "dark";
  const change = () => {
    apply(other);
    setTheme(other);
    try {
      localStorage.setItem(KEY, other);
    } catch {
      // It still applies until the page is reloaded.
    }
  };
  return (
    <button type="button" className="theme" onClick={change} aria-label={`Switch to ${other} colours`} title={`Switch to ${other} colours`}>
      {theme === "dark" ? <Sun size={18} aria-hidden="true" /> : <Moon size={18} aria-hidden="true" />}
    </button>
  );
}
