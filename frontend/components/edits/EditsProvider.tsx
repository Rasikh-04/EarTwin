"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import type { EditMap } from "@/lib/edits";

/**
 * Clinician edits and the staff session, fetched once per page load and shared by every
 * editable block on the page.
 *
 * Fetched in the browser rather than on the server so the pages stay statically
 * prerendered (see app/staff/page.tsx): a page that read the edits file on the server
 * would have to be dynamic for every reader, including the public tier.
 */

interface Session {
  signedIn: boolean;
  /** False when the server has no staff passcode or session secret, so nobody can edit. */
  configured: boolean;
}

interface EditsContextValue {
  edits: EditMap;
  loaded: boolean;
  session: Session | null;
  editorName: string;
  setEditorName: (name: string) => void;
  /** Each resolves to an error message for the reader, or null on success. */
  save: (key: string, change: { text: string; source: string; editor: string }) => Promise<string | null>;
  restore: (key: string, editor: string) => Promise<string | null>;
  refreshSession: () => Promise<void>;
}

const EditsContext = createContext<EditsContextValue | null>(null);

const EDITOR_NAME_KEY = "eartwin.editorName";

export function EditsProvider({ children }: { children: ReactNode }) {
  const [edits, setEdits] = useState<EditMap>({});
  const [loaded, setLoaded] = useState(false);
  const [session, setSession] = useState<Session | null>(null);
  const [editorName, setEditorNameState] = useState("");

  const refreshSession = useCallback(async () => {
    try {
      const response = await fetch("/api/session", { cache: "no-store" });
      if (!response.ok) return;
      const body = (await response.json()) as { signed_in?: boolean; configured?: boolean };
      setSession({ signedIn: Boolean(body.signed_in), configured: Boolean(body.configured) });
    } catch {
      setSession({ signedIn: false, configured: false });
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const response = await fetch("/api/edits", { cache: "no-store" });
        if (response.ok) {
          const body = (await response.json()) as { edits?: EditMap };
          if (!cancelled && body.edits) setEdits(body.edits);
        }
      } catch {
        // No edits reachable: the cited originals show, which is the safe fallback.
      } finally {
        if (!cancelled) setLoaded(true);
      }
    })();
    void refreshSession();
    try {
      setEditorNameState(window.localStorage.getItem(EDITOR_NAME_KEY) ?? "");
    } catch {
      // Storage blocked: the name is asked for each time instead.
    }
    return () => {
      cancelled = true;
    };
  }, [refreshSession]);

  const setEditorName = useCallback((name: string) => {
    setEditorNameState(name);
    try {
      window.localStorage.setItem(EDITOR_NAME_KEY, name);
    } catch {
      // Not remembered; nothing else depends on it.
    }
  }, []);

  const send = useCallback(
    async (method: "PUT" | "DELETE", payload: Record<string, unknown>) => {
      try {
        const response = await fetch("/api/edits", {
          method,
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const body = (await response.json().catch(() => ({}))) as {
          edits?: EditMap;
          error?: string;
        };
        if (!response.ok) {
          if (response.status === 401) setSession((s) => (s ? { ...s, signedIn: false } : s));
          return body.error ?? "The change was not saved.";
        }
        if (body.edits) setEdits(body.edits);
        return null;
      } catch {
        return "The change was not saved: the server could not be reached.";
      }
    },
    [],
  );

  const save = useCallback(
    (key: string, change: { text: string; source: string; editor: string }) =>
      send("PUT", { key, ...change }),
    [send],
  );

  const restore = useCallback(
    (key: string, editor: string) => send("DELETE", { key, editor }),
    [send],
  );

  const value = useMemo(
    () => ({
      edits,
      loaded,
      session,
      editorName,
      setEditorName,
      save,
      restore,
      refreshSession,
    }),
    [edits, loaded, session, editorName, setEditorName, save, restore, refreshSession],
  );

  return <EditsContext.Provider value={value}>{children}</EditsContext.Provider>;
}

export function useEdits(): EditsContextValue {
  const context = useContext(EditsContext);
  if (!context) throw new Error("useEdits must be used inside <EditsProvider>");
  return context;
}
