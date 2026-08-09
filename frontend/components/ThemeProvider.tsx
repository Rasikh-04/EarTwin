"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

import { DEFAULT_THEME, applyTheme, getStoredTheme, type Theme } from "@/lib/theme";

/**
 * Theme state for the React tree.
 *
 * BrainTwin mirrors the theme into its zustand store so the 3D lighting rig can
 * branch on it. EarTwin has no store, so this context plays that role: the
 * header toggle writes it, and AtlasViewer reads it to pick a lighting preset.
 * The `data-theme` attribute is still the source of truth for CSS — this only
 * exists because WebGL lights cannot read CSS custom properties.
 *
 * Lives in components/ rather than lib/theme.tsx so it does not collide with
 * lib/theme.ts under module resolution.
 */

interface ThemeContextValue {
  theme: Theme;
  setTheme: (theme: Theme) => void;
  toggleTheme: () => void;
}

const ThemeContext = createContext<ThemeContextValue>({
  theme: DEFAULT_THEME,
  setTheme: () => {},
  toggleTheme: () => {},
});

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  // Starts at the default so server and first client render agree. The pre-paint
  // script in <head> has already put the real theme on <html>, so there is no
  // visible flash; this only catches React up on the next tick.
  const [theme, setThemeState] = useState<Theme>(DEFAULT_THEME);

  useEffect(() => {
    setThemeState(getStoredTheme());
  }, []);

  const setTheme = useCallback((next: Theme) => {
    setThemeState(next);
    applyTheme(next);
  }, []);

  const toggleTheme = useCallback(() => {
    setThemeState((current) => {
      const next: Theme = current === "dark" ? "light" : "dark";
      applyTheme(next);
      return next;
    });
  }, []);

  const value = useMemo(
    () => ({ theme, setTheme, toggleTheme }),
    [theme, setTheme, toggleTheme],
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeContextValue {
  return useContext(ThemeContext);
}
