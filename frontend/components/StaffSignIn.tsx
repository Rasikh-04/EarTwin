"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { useEdits } from "./edits/EditsProvider";
import styles from "./StaffSignIn.module.css";

interface Props {
  signedIn: boolean;
  /** False when EARTWIN_STAFF_PASSCODE is unset, i.e. a public-tier-only deployment. */
  configured: boolean;
}

/**
 * The client half of the identity seam. It does nothing but exchange a passcode for
 * the session cookie that /api/identity checks — no identity ever passes through
 * here, and the cookie is httpOnly, so this component cannot read the session it
 * just created. That is why sign-out and status both go back through the server.
 */
export function StaffSignIn({ signedIn, configured }: Props) {
  const router = useRouter();
  const { refreshSession } = useEdits();
  const [passcode, setPasscode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function call(method: "POST" | "DELETE") {
    setBusy(true);
    setError(null);
    try {
      const response = await fetch("/api/session", {
        method,
        headers: method === "POST" ? { "Content-Type": "application/json" } : undefined,
        body: method === "POST" ? JSON.stringify({ passcode }) : undefined,
      });
      if (!response.ok) {
        // The route answers every failure identically so it cannot be probed, and
        // this message must not add detail it withheld.
        setError(
          response.status === 503
            ? "Sessions are not configured on this deployment."
            : "Sign in failed.",
        );
        return;
      }
      setPasscode("");
      // The edit buttons read the session from the shared provider, not from this page.
      await refreshSession();
      router.refresh();
    } catch {
      setError("Sign in failed.");
    } finally {
      setBusy(false);
    }
  }

  if (!configured) {
    return (
      <p className={styles.note}>
        This deployment serves the public tier only. Clinic identities require{" "}
        <code>EARTWIN_STAFF_PASSCODE</code> and an encrypted identity blob; without
        them every case is de-identified and nothing is hidden.
      </p>
    );
  }

  if (signedIn) {
    return (
      <div className={styles.panel}>
        <p className={styles.status}>
          Signed in. Clinic cases will resolve their identity; NHANES cases have no
          identity to resolve and stay 404 regardless. You can also correct the text
          about ear parts and conditions: press Edit under any description.
        </p>
        <button type="button" onClick={() => call("DELETE")} disabled={busy}>
          {busy ? "Signing out…" : "Sign out"}
        </button>
      </div>
    );
  }

  return (
    <form
      className={styles.panel}
      onSubmit={(event) => {
        event.preventDefault();
        void call("POST");
      }}
    >
      <label className={styles.field}>
        <span>Staff passcode</span>
        <input
          type="password"
          value={passcode}
          autoComplete="current-password"
          onChange={(event) => setPasscode(event.target.value)}
          disabled={busy}
        />
      </label>
      <button type="submit" disabled={busy || !passcode}>
        {busy ? "Signing in…" : "Sign in"}
      </button>
      {error ? (
        <p className={styles.error} role="alert">
          {error}
        </p>
      ) : null}
    </form>
  );
}
