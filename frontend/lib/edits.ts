/**
 * Clinician corrections to the text the app shows: what an ear part does, what a condition
 * is, and why a finding highlights a part. Shared by the API route and the browser.
 *
 * An edit never changes a computed value. It replaces displayed prose, and the UI always
 * says who changed it and when, next to the source of the original (golden rule 1 is kept by
 * attribution: the reader can tell a cited sentence from a clinician's correction). See
 * docs/ARCHITECTURE.md, "Clinician edits".
 */

export interface TextEdit {
  text: string;
  /** A citation string (URL:, PMID:, DOI:) or a short free-text reference; null if none given. */
  source: string | null;
  /** The name the clinician typed. The staff passcode is shared, so this is their own label. */
  editor: string;
  /** ISO 8601. */
  edited_at: string;
}

export type EditMap = Record<string, TextEdit>;

export interface EditEvent {
  key: string;
  action: "edit" | "restore";
  editor: string;
  at: string;
  text: string | null;
  source: string | null;
  previous_text: string | null;
}

export const EDIT_LIMITS = { text: 2000, source: 300, editor: 80 } as const;

const ID = "[a-z0-9][a-z0-9-]{0,79}";
export const EDIT_KEY_PATTERN = new RegExp(
  `^(structure:${ID}|disorder:${ID}|link:${ID}:${ID})$`,
);

/**
 * The left and right part share one text: correcting what the right eardrum does corrects
 * the left one too. "ear-r-tympanic-membrane" and "ear-l-tympanic-membrane" both become
 * "ear-tympanic-membrane".
 */
export function partKey(structureId: string): string {
  return structureId.replace(/^(ear|bone)-[lr]-/, "$1-");
}

export function structureEditKey(structureId: string): string {
  return `structure:${partKey(structureId)}`;
}

export function disorderEditKey(disorderId: string): string {
  return `disorder:${disorderId}`;
}

export function linkEditKey(disorderId: string, structureId: string): string {
  return `link:${disorderId}:${partKey(structureId)}`;
}

/** A bare https link is stored as a URL: citation so it renders as a link. */
export function normaliseSource(raw: string | null | undefined): string | null {
  const value = (raw ?? "").trim();
  if (!value) return null;
  if (/^https:\/\/\S+$/.test(value)) return `URL:${value}`;
  return value;
}

/**
 * Line breaks are kept. Every other control character goes, and so do zero-width and
 * text-direction characters, so a pasted document cannot hide text or make a correction
 * display differently from what it says.
 */
export function cleanText(raw: string): string {
  return raw
    .replace(/\r\n?/g, "\n")
    .replace(/[\u0000-\u0009\u000b-\u001f\u007f]/g, "")
    .replace(/[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff]/g, "")
    .trim();
}
