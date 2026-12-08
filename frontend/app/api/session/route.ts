import { cookies } from "next/headers";
import { NextResponse } from "next/server";

import {
  issueSessionToken,
  isValidSessionToken,
  isValidStaffPasscode,
  sessionCookieName,
  sessionTtlSeconds,
} from "@/lib/identity";

/**
 * Issues the session cookie that /api/identity checks.
 *
 * A shared staff passcode is the smallest thing that makes the identity seam real for
 * the POC. It is not the production auth story: a deployment replaces this route with
 * the clinic's own SSO, and nothing else in the app changes, which is the point of
 * keeping the check in one place.
 *
 * Fails closed. With EARTWIN_STAFF_PASSCODE unset, every attempt is rejected.
 */

export const dynamic = "force-dynamic";

/**
 * Whether this browser holds a live staff session, so the UI can show or hide the edit
 * controls. `configured` is false when the server has no passcode or secret set, in which
 * case nobody can sign in and the UI says so instead of offering a form that always fails.
 * Reveals nothing about the passcode itself.
 */
export async function GET() {
  const cookieStore = await cookies();
  const signedIn = isValidSessionToken(cookieStore.get(sessionCookieName())?.value);
  const configured = Boolean(
    process.env.EARTWIN_STAFF_PASSCODE && process.env.EARTWIN_SESSION_SECRET,
  );
  return NextResponse.json(
    { signed_in: signedIn, configured },
    { headers: { "Cache-Control": "no-store" } },
  );
}

export async function POST(request: Request) {
  let passcode = "";
  try {
    const body = (await request.json()) as { passcode?: unknown };
    if (typeof body.passcode === "string") passcode = body.passcode;
  } catch {
    return reject();
  }

  if (!passcode || !isValidStaffPasscode(passcode)) return reject();

  let token: string;
  try {
    token = issueSessionToken();
  } catch {
    // EARTWIN_SESSION_SECRET is unset. Operator error, and no session may be issued.
    return NextResponse.json({ error: "sessions unavailable" }, { status: 503 });
  }

  const cookieStore = await cookies();
  cookieStore.set(sessionCookieName(), token, {
    httpOnly: true,
    sameSite: "strict",
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge: sessionTtlSeconds(),
  });

  return NextResponse.json({ ok: true }, { headers: { "Cache-Control": "no-store" } });
}

export async function DELETE() {
  const cookieStore = await cookies();
  cookieStore.delete(sessionCookieName());
  return NextResponse.json({ ok: true }, { headers: { "Cache-Control": "no-store" } });
}

/** One response for every failure mode, so it cannot be probed for detail. */
function reject() {
  return NextResponse.json(
    { error: "authentication failed" },
    { status: 401, headers: { "Cache-Control": "no-store" } },
  );
}
