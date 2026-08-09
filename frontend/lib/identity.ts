import "server-only";

import crypto from "node:crypto";

import type { Identity } from "./types";

/**
 * The only code in the app that knows identities exist.
 *
 * Everything here fails closed. A missing key, a missing blob, a bad tag or a bad
 * signature returns nothing — never a partial result, never a fallback, and never a
 * decrypted value on a failed auth check. See docs/ARCHITECTURE.md, "Identity
 * resolution": this module plus the route that calls it is the single seam, and
 * swapping it for a database query must not require touching anything else.
 */

const SESSION_COOKIE = "eartwin_session";
const SESSION_TTL_MS = 8 * 60 * 60 * 1000;

/** AES-256-GCM. Blob layout is iv(12) || ciphertext || tag(16), base64 encoded. */
const IV_BYTES = 12;
const TAG_BYTES = 16;

export class IdentityUnavailableError extends Error {}

function requireEnv(name: string): string {
  const value = process.env[name];
  if (!value) {
    // Deliberately not logged with its value, and never surfaced to the client.
    throw new IdentityUnavailableError(`${name} is not set`);
  }
  return value;
}

function identityKey(): Buffer {
  const raw = requireEnv("EARTWIN_IDENTITY_KEY");
  const key = Buffer.from(raw, "base64");
  if (key.length !== 32) {
    throw new IdentityUnavailableError(
      "EARTWIN_IDENTITY_KEY must be 32 bytes, base64 encoded",
    );
  }
  return key;
}

/**
 * Decrypts the whole blob and returns the one requested entry.
 *
 * The blob is decrypted in memory per request and never cached: caching it would put
 * every identity in the process heap for the lifetime of the server, which is exactly
 * the mass-exposure shape the tier design exists to avoid.
 */
export function resolveIdentity(caseId: string): Identity | null {
  const blob = requireEnv("EARTWIN_IDENTITY_BLOB");
  const packed = Buffer.from(blob, "base64");

  if (packed.length <= IV_BYTES + TAG_BYTES) {
    throw new IdentityUnavailableError("EARTWIN_IDENTITY_BLOB is malformed");
  }

  const iv = packed.subarray(0, IV_BYTES);
  const tag = packed.subarray(packed.length - TAG_BYTES);
  const ciphertext = packed.subarray(IV_BYTES, packed.length - TAG_BYTES);

  const decipher = crypto.createDecipheriv("aes-256-gcm", identityKey(), iv);
  decipher.setAuthTag(tag);

  let plaintext: string;
  try {
    plaintext = decipher.update(ciphertext, undefined, "utf8") + decipher.final("utf8");
  } catch {
    // A failed auth tag means the blob was tampered with or the key is wrong. Both
    // are operator errors, and neither may leak anything to the caller.
    throw new IdentityUnavailableError("identity blob failed authentication");
  }

  const table = JSON.parse(plaintext) as Record<string, Identity>;
  const entry = table[caseId];
  return entry ?? null;
}

// --- session -----------------------------------------------------------------

/**
 * A minimal signed-cookie session, so the identity route has something real to check.
 * This is the piece a deployment swaps for the clinic's own SSO; it is intentionally
 * one function so that swap stays small.
 */

export function sessionCookieName(): string {
  return SESSION_COOKIE;
}

export function issueSessionToken(): string {
  const expiresAt = Date.now() + SESSION_TTL_MS;
  const payload = `${expiresAt}`;
  return `${payload}.${sign(payload)}`;
}

export function isValidSessionToken(token: string | undefined): boolean {
  if (!token) return false;

  const separator = token.lastIndexOf(".");
  if (separator <= 0) return false;

  const payload = token.slice(0, separator);
  const signature = token.slice(separator + 1);

  let expected: string;
  try {
    expected = sign(payload);
  } catch {
    return false;
  }

  if (!timingSafeEqual(signature, expected)) return false;

  const expiresAt = Number(payload);
  return Number.isFinite(expiresAt) && Date.now() < expiresAt;
}

/** Constant-time check of the staff passcode used to obtain a session. */
export function isValidStaffPasscode(candidate: string): boolean {
  const expected = process.env.EARTWIN_STAFF_PASSCODE;
  if (!expected) return false;
  return timingSafeEqual(candidate, expected);
}

export function sessionTtlSeconds(): number {
  return SESSION_TTL_MS / 1000;
}

function sign(payload: string): string {
  const secret = requireEnv("EARTWIN_SESSION_SECRET");
  return crypto.createHmac("sha256", secret).update(payload).digest("base64url");
}

function timingSafeEqual(a: string, b: string): boolean {
  const left = Buffer.from(a);
  const right = Buffer.from(b);
  // timingSafeEqual throws on length mismatch, so compare a fixed-size digest of
  // each side instead of returning early on length.
  const leftDigest = crypto.createHash("sha256").update(left).digest();
  const rightDigest = crypto.createHash("sha256").update(right).digest();
  return crypto.timingSafeEqual(leftDigest, rightDigest);
}
