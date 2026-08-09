import { cookies } from "next/headers";
import { NextResponse } from "next/server";

import { getCase, isValidCaseId } from "@/lib/data";
import {
  IdentityUnavailableError,
  isValidSessionToken,
  resolveIdentity,
  sessionCookieName,
} from "@/lib/identity";

/**
 * GET /api/identity/<case_id>
 *
 * The single seam where identity enters the app. Rules it enforces, from
 * docs/DATA_CONTRACT.md, "Identity shape":
 *
 *  - One case per request. There is no list form, and adding one would recreate the
 *    mass-return shape this contract exists to replace.
 *  - NHANES cases return 404 regardless of session state.
 *  - Never runs at build time, never caches, never logs a decrypted field.
 */

export const dynamic = "force-dynamic";
export const revalidate = 0;

export async function GET(
  _request: Request,
  { params }: { params: Promise<{ case_id: string }> },
) {
  const { case_id: caseId } = await params;

  if (!isValidCaseId(caseId)) {
    return NextResponse.json({ error: "not found" }, { status: 404 });
  }

  const cookieStore = await cookies();
  if (!isValidSessionToken(cookieStore.get(sessionCookieName())?.value)) {
    return unauthorized();
  }

  // Checked after auth, so an unauthenticated caller cannot use the 404/401 split to
  // learn which case IDs exist.
  const case_ = await getCase(caseId);
  if (!case_ || case_.source !== "clinic") {
    return NextResponse.json({ error: "not found" }, { status: 404 });
  }

  let identity;
  try {
    identity = resolveIdentity(caseId);
  } catch (error) {
    if (error instanceof IdentityUnavailableError) {
      // The operator needs to know; the caller gets nothing but a status.
      console.error("[identity] unavailable:", error.message);
      return NextResponse.json({ error: "identity store unavailable" }, { status: 503 });
    }
    throw error;
  }

  if (!identity) {
    return NextResponse.json({ error: "not found" }, { status: 404 });
  }

  return NextResponse.json(identity, {
    headers: { "Cache-Control": "no-store, private" },
  });
}

function unauthorized() {
  return NextResponse.json(
    { error: "authentication required" },
    { status: 401, headers: { "Cache-Control": "no-store, private" } },
  );
}
