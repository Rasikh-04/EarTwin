"use client";

import { useEffect } from "react";

/**
 * The message is deliberately not rendered. Everything here is static data, so an
 * error is either a bad deployment or the identity path failing — and that path
 * must not describe its own failure to the browser.
 */
export default function Error({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    // Server-side only: the digest correlates with the server log entry that has
    // the real message.
    console.error("render failed", error.digest);
  }, [error]);

  return (
    <section style={{ maxWidth: "60ch" }}>
      <h1>Something failed to render</h1>
      <p style={{ color: "var(--color-ink-muted)", margin: "8px 0 16px" }}>
        Nothing was lost — every case is a static file. Reloading usually fixes it.
        {error.digest ? (
          <>
            {" "}
            Reference <code>{error.digest}</code>.
          </>
        ) : null}
      </p>
      <button type="button" onClick={reset}>
        Try again
      </button>
    </section>
  );
}
