import type { Metadata } from "next";
import { cookies } from "next/headers";

import { StaffSignIn } from "@/components/StaffSignIn";
import { isValidSessionToken, sessionCookieName } from "@/lib/identity";

/**
 * The only page that reads the session cookie. It is dynamic for that reason, and
 * it is a page of its own rather than a control in the header so that the rest of
 * the app stays statically prerendered — the public tier must not pay for a
 * feature it does not use.
 */
export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Staff — EarTwin",
  robots: { index: false, follow: false },
};

export default async function StaffPage() {
  const cookieStore = await cookies();
  const signedIn = isValidSessionToken(cookieStore.get(sessionCookieName())?.value);

  return (
    <section style={{ maxWidth: "70ch" }}>
      <h1>Clinic staff</h1>
      <p
        style={{
          color: "var(--color-ink-muted)",
          margin: "6px 0 18px",
          lineHeight: 1.6,
        }}
      >
        Signing in reveals nothing new about any case. Every finding, measurement and
        structure mapping is already public; what is behind this passcode is only the
        identity of a clinic case &mdash; the name and contact details that were
        removed to publish it. NHANES cases have no identity at all.
      </p>
      <StaffSignIn
        signedIn={signedIn}
        configured={Boolean(process.env.EARTWIN_STAFF_PASSCODE)}
      />
    </section>
  );
}
