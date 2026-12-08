import { cookies } from "next/headers";
import { NextResponse } from "next/server";

import { getDisorders, getStructures } from "@/lib/data";
import {
  EDIT_KEY_PATTERN,
  EDIT_LIMITS,
  cleanText,
  disorderEditKey,
  linkEditKey,
  normaliseSource,
  structureEditKey,
} from "@/lib/edits";
import { readEdits, restoreOriginal, saveEdit } from "@/lib/editsStore";
import { isValidSessionToken, sessionCookieName } from "@/lib/identity";

/**
 * Clinician corrections to displayed text.
 *
 *   GET     every current edit. Public: a correction is meant to be read by everyone.
 *   PUT     { key, text, source?, editor } saves one. Signed-in staff only.
 *   DELETE  { key, editor } restores the cited original. Signed-in staff only.
 *
 * Writes use the same staff session as the identity route, so there is one way in. The
 * session cookie is SameSite=Strict, so another site cannot submit an edit on a doctor's
 * behalf. A key must name a part, a condition or a part-condition link that exists in the
 * published catalog, so the file cannot fill up with keys nothing reads.
 */

export const dynamic = "force-dynamic";
export const revalidate = 0;

const NO_STORE = { "Cache-Control": "no-store" };
/** A full-length edit is well under this; anything bigger is not an edit. */
const MAX_BODY_BYTES = 16_000;

export async function GET() {
  return NextResponse.json({ edits: await readEdits() }, { headers: NO_STORE });
}

export async function PUT(request: Request) {
  if (!(await signedIn())) return unauthorized();

  const body = await readBody(request);
  if (!body) return invalid("The request was not valid JSON.");

  const key = typeof body.key === "string" ? body.key : "";
  if (!(await isKnownKey(key))) {
    return NextResponse.json({ error: "Nothing to edit at that key." }, { status: 404, headers: NO_STORE });
  }

  const text = typeof body.text === "string" ? cleanText(body.text) : "";
  if (!text) return invalid("Write the corrected text before saving.");
  if (text.length > EDIT_LIMITS.text) {
    return invalid(`Keep the text under ${EDIT_LIMITS.text} characters.`);
  }

  const editor = typeof body.editor === "string" ? cleanText(body.editor).replace(/\n/g, " ") : "";
  if (editor.length < 2) return invalid("Add your name so readers know who made the change.");
  if (editor.length > EDIT_LIMITS.editor) return invalid("That name is too long.");

  const source = normaliseSource(
    typeof body.source === "string" ? cleanText(body.source).replace(/\n/g, " ") : null,
  );
  if (source && source.length > EDIT_LIMITS.source) return invalid("That source is too long.");

  try {
    const edits = await saveEdit(key, {
      text,
      source,
      editor,
      edited_at: new Date().toISOString(),
    });
    return NextResponse.json({ edits }, { headers: NO_STORE });
  } catch {
    return storageUnavailable();
  }
}

export async function DELETE(request: Request) {
  if (!(await signedIn())) return unauthorized();

  const body = await readBody(request);
  if (!body) return invalid("The request was not valid JSON.");
  const key = typeof body.key === "string" ? body.key : "";
  if (!(await isKnownKey(key))) {
    return NextResponse.json({ error: "Nothing to restore at that key." }, { status: 404, headers: NO_STORE });
  }
  const editor = typeof body.editor === "string" ? cleanText(body.editor).replace(/\n/g, " ") : "";
  if (editor.length < 2 || editor.length > EDIT_LIMITS.editor) {
    return invalid("Add your name so the history shows who restored it.");
  }

  try {
    const edits = await restoreOriginal(key, editor, new Date().toISOString());
    return NextResponse.json({ edits }, { headers: NO_STORE });
  } catch {
    return storageUnavailable();
  }
}

async function signedIn(): Promise<boolean> {
  const cookieStore = await cookies();
  return isValidSessionToken(cookieStore.get(sessionCookieName())?.value);
}

async function readBody(request: Request): Promise<Record<string, unknown> | null> {
  const raw = await request.text();
  if (raw.length > MAX_BODY_BYTES) return null;
  try {
    const parsed: unknown = JSON.parse(raw);
    return parsed && typeof parsed === "object" && !Array.isArray(parsed)
      ? (parsed as Record<string, unknown>)
      : null;
  } catch {
    return null;
  }
}

async function isKnownKey(key: string): Promise<boolean> {
  if (!EDIT_KEY_PATTERN.test(key)) return false;
  const [structures, disorders] = await Promise.all([getStructures(), getDisorders()]);
  const known = new Set<string>();
  for (const structure of structures) known.add(structureEditKey(structure.structure_id));
  for (const disorder of disorders) {
    known.add(disorderEditKey(disorder.disorder_id));
    for (const entry of disorder.affected_structures) {
      known.add(linkEditKey(disorder.disorder_id, entry.structure_id));
    }
  }
  return known.has(key);
}

function unauthorized() {
  return NextResponse.json(
    { error: "Only signed-in clinic staff can edit. Sign in on the Staff page." },
    { status: 401, headers: NO_STORE },
  );
}

/** A read-only or temporary disk, as on a serverless host. The cited originals keep
 *  showing; the message says why the correction did not stick. */
function storageUnavailable() {
  return NextResponse.json(
    { error: "This server cannot store corrections (its disk is read-only). Nothing was changed." },
    { status: 503, headers: NO_STORE },
  );
}

function invalid(message: string) {
  return NextResponse.json({ error: message }, { status: 400, headers: NO_STORE });
}
