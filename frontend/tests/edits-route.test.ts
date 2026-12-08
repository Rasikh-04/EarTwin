/**
 * Clinician edits, through the route handlers.
 *
 * What has to hold: nobody without a staff session can change what a doctor reads; an edit
 * can only name a part, a condition or a part-condition link that the catalog publishes
 * (never a case, so no patient data can end up in the file); every change keeps a history;
 * and restoring brings the cited original back.
 */

import { mkdtemp, readFile, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { cookieJar } = vi.hoisted(() => ({
  cookieJar: new Map<string, { value: string }>(),
}));

vi.mock("next/headers", () => ({
  cookies: async () => ({
    get: (name: string) => {
      const entry = cookieJar.get(name);
      return entry ? { name, value: entry.value } : undefined;
    },
    set: (name: string, value: string) => {
      cookieJar.set(name, { value });
    },
    delete: (name: string) => {
      cookieJar.delete(name);
    },
  }),
}));

const { GET, PUT, DELETE } = await import("@/app/api/edits/route");
const { GET: getSession, POST: signInRoute } = await import("@/app/api/session/route");
const { cleanText, linkEditKey, normaliseSource, structureEditKey } = await import("@/lib/edits");

const PASSCODE = "correct-horse-battery-staple";
const EARDRUM = "structure:ear-tympanic-membrane";
let directory: string;
let editsFile: string;

async function signIn() {
  const response = await signInRoute(
    new Request("http://localhost/api/session", {
      method: "POST",
      body: JSON.stringify({ passcode: PASSCODE }),
    }),
  );
  expect(response.status).toBe(200);
}

function put(body: unknown) {
  return PUT(new Request("http://localhost/api/edits", { method: "PUT", body: JSON.stringify(body) }));
}

function del(body: unknown) {
  return DELETE(
    new Request("http://localhost/api/edits", { method: "DELETE", body: JSON.stringify(body) }),
  );
}

async function currentEdits() {
  const body = (await (await GET()).json()) as { edits: Record<string, { text: string; source: string | null; editor: string }> };
  return body.edits;
}

async function storedFile() {
  return JSON.parse(await readFile(editsFile, "utf8")) as {
    edits: Record<string, unknown>;
    history: { key: string; action: string; editor: string; previous_text: string | null }[];
  };
}

beforeEach(async () => {
  cookieJar.clear();
  process.env.EARTWIN_STAFF_PASSCODE = PASSCODE;
  process.env.EARTWIN_SESSION_SECRET = "test-session-secret";
  directory = await mkdtemp(path.join(os.tmpdir(), "eartwin-edits-"));
  editsFile = path.join(directory, "doctor-edits.json");
  process.env.EARTWIN_EDITS_FILE = editsFile;
});

afterEach(async () => {
  delete process.env.EARTWIN_STAFF_PASSCODE;
  delete process.env.EARTWIN_SESSION_SECRET;
  delete process.env.EARTWIN_EDITS_FILE;
  await rm(directory, { recursive: true, force: true });
});

describe("GET /api/edits", () => {
  it("is empty before anyone has edited, without creating the file", async () => {
    expect(await currentEdits()).toEqual({});
    await expect(readFile(editsFile, "utf8")).rejects.toThrow();
  });
});

describe("GET /api/session", () => {
  it("reports whether this browser can edit", async () => {
    let body = await (await getSession()).json();
    expect(body).toEqual({ signed_in: false, configured: true });

    await signIn();
    body = await (await getSession()).json();
    expect(body).toEqual({ signed_in: true, configured: true });
  });

  it("says editing is unavailable when the server has no passcode", async () => {
    delete process.env.EARTWIN_STAFF_PASSCODE;
    expect(await (await getSession()).json()).toEqual({ signed_in: false, configured: false });
  });
});

describe("PUT /api/edits", () => {
  it("refuses anyone without a staff session and writes nothing", async () => {
    const response = await put({ key: EARDRUM, text: "Changed.", editor: "Dr Test" });
    expect(response.status).toBe(401);
    await expect(readFile(editsFile, "utf8")).rejects.toThrow();
  });

  it("refuses a forged session cookie", async () => {
    cookieJar.set("eartwin_session", { value: `${Date.now() + 60_000}.forged` });
    expect((await put({ key: EARDRUM, text: "Changed.", editor: "Dr Test" })).status).toBe(401);
  });

  it("saves a correction with the editor's name, and anyone can read it", async () => {
    await signIn();
    const response = await put({
      key: EARDRUM,
      text: "The eardrum.\n\nA second paragraph.",
      source: "https://example.org/eardrum",
      editor: "Dr Test",
    });
    expect(response.status).toBe(200);

    cookieJar.clear();
    const edit = (await currentEdits())[EARDRUM];
    expect(edit.text).toBe("The eardrum.\n\nA second paragraph.");
    expect(edit.source).toBe("URL:https://example.org/eardrum");
    expect(edit.editor).toBe("Dr Test");
  });

  it("accepts a condition and a part-condition link the catalog publishes", async () => {
    await signIn();
    const link = linkEditKey("conductive-hearing-loss", "ear-r-tympanic-membrane");
    expect((await put({ key: "disorder:otitis-media-effusion", text: "Fluid.", editor: "Dr Test" })).status).toBe(200);
    expect((await put({ key: link, text: "Why.", editor: "Dr Test" })).status).toBe(200);
    expect(Object.keys(await currentEdits()).sort()).toEqual([
      "disorder:otitis-media-effusion",
      link,
    ]);
  });

  it("only accepts keys the catalog publishes, and never a case", async () => {
    await signIn();
    for (const key of [
      "structure:ear-not-a-part",
      "disorder:not-a-disorder",
      "link:otitis-media-effusion:ear-cochlea",
      "case:efp-001",
      "structure:../../etc",
      "",
    ]) {
      const response = await put({ key, text: "x y z", editor: "Dr Test" });
      expect(response.status, key).toBe(404);
    }
  });

  it("asks for text and a name, and caps their length", async () => {
    await signIn();
    expect((await put({ key: EARDRUM, text: "   ", editor: "Dr Test" })).status).toBe(400);
    expect((await put({ key: EARDRUM, text: "Fine.", editor: "" })).status).toBe(400);
    expect((await put({ key: EARDRUM, text: "x".repeat(2001), editor: "Dr Test" })).status).toBe(400);
    expect(
      (await PUT(new Request("http://localhost/api/edits", { method: "PUT", body: "not json" }))).status,
    ).toBe(400);
  });

  it("keeps two saves made at the same moment", async () => {
    await signIn();
    const [a, b] = await Promise.all([
      put({ key: EARDRUM, text: "First.", editor: "Dr A" }),
      put({ key: "structure:ear-cochlea", text: "Second.", editor: "Dr B" }),
    ]);
    expect([a.status, b.status]).toEqual([200, 200]);
    expect(Object.keys(await currentEdits()).sort()).toEqual(["structure:ear-cochlea", EARDRUM]);
  });
});

describe("a server that cannot write", () => {
  it("answers with a readable 503 and changes nothing", async () => {
    await signIn();
    // A path under a regular file cannot be created, like a read-only disk.
    await put({ key: EARDRUM, text: "Kept.", editor: "Dr A" });
    process.env.EARTWIN_EDITS_FILE = path.join(editsFile, "nested", "doctor-edits.json");
    const response = await put({ key: EARDRUM, text: "Lost.", editor: "Dr A" });
    expect(response.status).toBe(503);
    expect((await response.json()).error).toMatch(/cannot store corrections/);
    process.env.EARTWIN_EDITS_FILE = editsFile;
    expect((await currentEdits())[EARDRUM].text).toBe("Kept.");
  });
});

describe("DELETE /api/edits", () => {
  it("restores the original and keeps what was removed in the history", async () => {
    await signIn();
    await put({ key: EARDRUM, text: "First wording.", editor: "Dr A" });
    await put({ key: EARDRUM, text: "Second wording.", editor: "Dr B" });

    const response = await del({ key: EARDRUM, editor: "Dr C" });
    expect(response.status).toBe(200);
    expect(await currentEdits()).toEqual({});

    const { history } = await storedFile();
    expect(history.map((e) => [e.action, e.editor, e.previous_text])).toEqual([
      ["edit", "Dr A", null],
      ["edit", "Dr B", "First wording."],
      ["restore", "Dr C", "Second wording."],
    ]);
  });

  it("refuses anyone without a staff session", async () => {
    expect((await del({ key: EARDRUM, editor: "Dr C" })).status).toBe(401);
  });
});

describe("edit helpers", () => {
  it("gives the left and right part one shared text", () => {
    expect(structureEditKey("ear-l-tympanic-membrane")).toBe(structureEditKey("ear-r-tympanic-membrane"));
    expect(structureEditKey("bone-l-temporal")).toBe("structure:bone-temporal");
  });

  it("strips invisible and direction-changing characters but keeps line breaks", () => {
    expect(cleanText("Line one\r\nLine two\u0007\u200b")).toBe("Line one\nLine two");
    expect(cleanText("dose \u202e01\u202c mg")).toBe("dose 01 mg");
    expect(cleanText("a\u0000b\tc")).toBe("abc");
  });

  it("stores a bare link as a citation and drops an empty source", () => {
    expect(normaliseSource("https://medlineplus.gov/x")).toBe("URL:https://medlineplus.gov/x");
    expect(normaliseSource("PMID:123")).toBe("PMID:123");
    expect(normaliseSource("   ")).toBeNull();
  });
});
