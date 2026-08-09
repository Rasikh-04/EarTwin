"use client";

import { useTheme } from "./ThemeProvider";
import styles from "./ThemeToggle.module.css";

/**
 * Light/dark switch for the header. Clinical light is the default and the theme
 * the palette was tuned against; dark exists for a dim reading room.
 */
export function ThemeToggle() {
  const { theme, toggleTheme } = useTheme();
  const isDark = theme === "dark";

  return (
    <button
      type="button"
      className={styles.toggle}
      onClick={toggleTheme}
      aria-pressed={isDark}
      title={isDark ? "Switch to clinical light" : "Switch to clinical dark"}
    >
      <span aria-hidden>{isDark ? "◑" : "◐"}</span>
      <span className={styles.label}>{isDark ? "Dark" : "Light"}</span>
    </button>
  );
}
