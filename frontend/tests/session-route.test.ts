/**
 * The authenticated seam, exercised end to end through the route handlers.
 *
 * Everything in `lib/identity.ts` is written to fail closed, and "fails closed" is a
 * claim that is only true if something checks it. These tests are the check: each one
 * removes a piece of configuration or corrupts a token and asserts nothing is issued
 * and nothing is revealed. The NHANES 404 case is here for the same reason — it is
 * the property the whole two-tier design rests on, and it must hold *with* a valid
 * session, not only without one.
 */

import crypto from "node:crypto";

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { cookieJar } = vi.hoisted(() => ({
  cookieJar: new Map<string, { value: string; options?: Record<string, unknown> }>(),
}));

vi.mock("next/headers", () => ({
  cookies: async () => ({
    get: (name: string) => {
      const entry = cookieJar.get(name);
      return entry ? { name, value: entry.value } : undefined;
    },
    set: (name: string, value: string, options?: Record<string, unknown>) => {
      cookieJar.set(name, { value, options });
    },
    delete: (name: string) => {
      cookieJar.delete(name);
    },
  }),
}));

const { DELETE, POST } = await import("@/app/api/session/route");
const { GET: getIdentity } = await import("@/app/api/identity/[case_id]/route");
const { isValidSessionToken, sessionCookieName } = await import("@/lib/identity");

const PASSCODE = "correct-horse-battery-staple";
const SECRET = "test-session-secret";
const COOKIE = "eartwin_session";

function signIn(passcode: string = PASSCODE): Promise<Response> {
  return POST(
    new Request("http://localhost/api/session", {
      method: "POST",
      body: JSON.stringify({ passcode }),
    }),
  );
}

function issuedToken(): string {
  const entry = cookieJar.get(COOKIE);
  if (!entry) throw new Error("no session cookie was issued");
  return entry.value;
}

function requestIdentity(caseId: string): Promise<Response> {
  return getIdentity(new Request(`http://localhost/api/identity/${caseId}`), {
    params: Promise.resolve({ case_id: caseId }),
  });
}

beforeEach(() => {
  cookieJar.clear();
  process.env.EARTWIN_STAFF_PASSCODE = PASSCODE;
  process.env.EARTWIN_SESSION_SECRET = SECRET;
});

afterEach(() => {
  vi.useRealTimers();
  delete process.env.EARTWIN_STAFF_PASSCODE;
  delete process.env.EARTWIN_SESSION_SECRET;
});

describe("POST /api/session", () => {
  it("issues a session cookie the identity route will accept", async () => {
    const response = await signIn();

    expect(response.status).toBe(200);
    await expect(response.json()).resolves.toEqual({ ok: true });
    expect(isValidSessionToken(issuedToken())).toBe(true);
  });

  it("marks the cookie httpOnly and same-site strict", async () => {
    await signIn();

    const options = cookieJar.get(COOKIE)?.options;
    expect(options).toMatchObject({ httpOnly: true, sameSite: "strict", path: "/" });
    expect(options?.maxAge).toBe(8 * 60 * 60);
  });

  it("rejects the wrong passcode without issuing anything", async () => {
    const response = await signIn("wrong");

    expect(response.status).toBe(401);
    expect(cookieJar.has(COOKIE)).toBe(false);
  });

  it("rejects every passcode when none is configured", async () => {
    delete process.env.EARTWIN_STAFF_PASSCODE;

    for (const attempt of [PASSCODE, "", "undefined", "null"]) {
      const response = await signIn(attempt);
      expect(response.status).toBe(401);
    }
    expect(cookieJar.has(COOKIE)).toBe(false);
  });

  it("rejects a body that is not the expected shape", async () => {
    const notJson = await POST(
      new Request("http://localhost/api/session", { method: "POST", body: "{" }),
    );
    const noPasscode = await POST(
      new Request("http://localhost/api/session", {
        method: "POST",
        body: JSON.stringify({ passcode: 42 }),
      }),
    );

    expect(notJson.status).toBe(401);
    expect(noPasscode.status).toBe(401);
    expect(cookieJar.has(COOKIE)).toBe(false);
  });

  it("refuses to issue a session when the signing secret is missing", async () => {
    delete process.env.EARTWIN_SESSION_SECRET;

    const response = await signIn();

    // 503 not 401: the passcode was right, so telling the operator their deployment
    // is misconfigured is correct. An unsigned session must still never be issued.
    expect(response.status).toBe(503);
    expect(cookieJar.has(COOKIE)).toBe(false);
  });

  it("never lets a failed attempt be cached", async () => {
    const response = await signIn("wrong");
    expect(response.headers.get("Cache-Control")).toBe("no-store");
  });
});

describe("DELETE /api/session", () => {
  it("clears the cookie so the next identity request is unauthenticated", async () => {
    await signIn();
    expect(cookieJar.has(COOKIE)).toBe(true);

    const response = await DELETE();

    expect(response.status).toBe(200);
    expect(cookieJar.has(COOKIE)).toBe(false);
    expect(await requestIdentity("efp-001")).toHaveProperty("status", 401);
  });
});

describe("the session token itself", () => {
  it("rejects a token whose expiry was edited", async () => {
    await signIn();
    const [, signature] = issuedToken().split(".");
    const forged = `${Date.now() + 10 * 365 * 24 * 60 * 60 * 1000}.${signature}`;

    expect(isValidSessionToken(forged)).toBe(false);
  });

  it("rejects a token signed with a different secret", async () => {
    await signIn();
    const token = issuedToken();

    process.env.EARTWIN_SESSION_SECRET = "a-rotated-secret";

    expect(isValidSessionToken(token)).toBe(false);
  });

  it("rejects a correctly signed token once it has expired", async () => {
    vi.useFakeTimers();
    await signIn();
    const token = issuedToken();
    expect(isValidSessionToken(token)).toBe(true);

    vi.advanceTimersByTime(8 * 60 * 60 * 1000 + 1000);

    expect(isValidSessionToken(token)).toBe(false);
  });

  it("rejects a token with no signature at all", () => {
    const payload = `${Date.now() + 60_000}`;
    expect(isValidSessionToken(payload)).toBe(false);
    expect(isValidSessionToken(undefined)).toBe(false);
    expect(isValidSessionToken("")).toBe(false);
  });

  it("rejects any token when the secret is gone, rather than skipping the check", async () => {
    await signIn();
    const token = issuedToken();

    delete process.env.EARTWIN_SESSION_SECRET;

    expect(isValidSessionToken(token)).toBe(false);
  });

  it("names the cookie the route actually sets", () => {
    expect(sessionCookieName()).toBe(COOKIE);
  });
});

/** Encrypts an identity table into the blob shape lib/identity.ts decrypts. */
function configureIdentityStore(table: Record<string, unknown>): Buffer {
  const key = crypto.randomBytes(32);
  const iv = crypto.randomBytes(12);
  const cipher = crypto.createCipheriv("aes-256-gcm", key, iv);
  const ciphertext = Buffer.concat([
    cipher.update(JSON.stringify(table), "utf8"),
    cipher.final(),
  ]);
  process.env.EARTWIN_IDENTITY_KEY = key.toString("base64");
  process.env.EARTWIN_IDENTITY_BLOB = Buffer.concat([
    iv,
    ciphertext,
    cipher.getAuthTag(),
  ]).toString("base64");
  return key;
}

describe("GET /api/identity/[case_id]", () => {
  afterEach(() => {
    delete process.env.EARTWIN_IDENTITY_KEY;
    delete process.env.EARTWIN_IDENTITY_BLOB;
  });

  it("requires a session", async () => {
    configureIdentityStore({ "efp-001": { full_name: "must never appear" } });

    const response = await requestIdentity("efp-001");

    expect(response.status).toBe(401);
    expect(await response.text()).not.toContain("must never appear");
  });

  it("returns the identity for a clinic case to a signed-in caller", async () => {
    // The whole path in one assertion: a case file the pipeline emitted, a session
    // the route issued, and a blob the backend builder's format produced.
    configureIdentityStore({
      "efp-001": { case_id: "efp-001", full_name: "DEMO PATIENT ONE (synthetic)" },
    });
    await signIn();

    const response = await requestIdentity("efp-001");

    expect(response.status).toBe(200);
    await expect(response.json()).resolves.toMatchObject({
      full_name: "DEMO PATIENT ONE (synthetic)",
    });
    expect(response.headers.get("Cache-Control")).toBe("no-store, private");
  });

  it("returns 404 for an NHANES case even with a valid session", async () => {
    // Belt and braces: an identity store that *does* answer for this id, so a 404
    // here can only come from the source check and not from an absent store.
    configureIdentityStore({ "nhanes-109264": { full_name: "must never appear" } });
    await signIn();

    const response = await requestIdentity("nhanes-109264");

    expect(response.status).toBe(404);
    expect(await response.text()).not.toContain("must never appear");
  });

  it("returns 404 for a clinic case that has no identity entry", async () => {
    configureIdentityStore({ "efp-001": { full_name: "one" } });
    await signIn();

    const response = await requestIdentity("efp-002");

    expect(response.status).toBe(404);
  });

  it("rejects a case id that tries to escape the data directory", async () => {
    await signIn();

    const response = await requestIdentity("../../../etc/passwd");

    expect(response.status).toBe(404);
  });

  it("returns 503, not a decrypted value, when the key does not match the blob", async () => {
    configureIdentityStore({ "efp-001": { full_name: "must never appear" } });
    process.env.EARTWIN_IDENTITY_KEY = crypto.randomBytes(32).toString("base64");
    await signIn();

    const response = await requestIdentity("efp-001");

    // A failed auth tag is an operator error. The caller learns only the status.
    expect(response.status).toBe(503);
    expect(await response.text()).not.toContain("must never appear");
  });

  it("returns 503, not a stack trace, when the identity store is unconfigured", async () => {
    await signIn();

    const response = await requestIdentity("efp-001");

    expect(response.status).toBe(503);
  });
});
