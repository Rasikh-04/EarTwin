import "server-only";

import { readFile, readdir } from "node:fs/promises";
import path from "node:path";

import type {
  AtlasManifest,
  Case,
  CaseSummary,
  Disorder,
  Rule,
  Structure,
  Threshold,
} from "./types";

/**
 * Content loaders. Everything here reads the precomputed JSON that the Python
 * pipeline emitted into /public/data — no derivation happens at request time
 * (golden rule 5, docs/ARCHITECTURE.md).
 *
 * These read the filesystem rather than fetching their own origin, so they work
 * during static generation without the app having to be listening.
 */

const DATA_DIR = path.join(process.cwd(), "public", "data");
const ASSET_DIR = path.join(process.cwd(), "public", "assets", "atlas");

async function readJson<T>(absolutePath: string): Promise<T> {
  const raw = await readFile(absolutePath, "utf8");
  return JSON.parse(raw) as T;
}

/** Case IDs are path segments, so they must not be able to escape the data dir. */
const CASE_ID_PATTERN = /^[a-z0-9][a-z0-9-]{0,63}$/;

export function isValidCaseId(caseId: string): boolean {
  return CASE_ID_PATTERN.test(caseId);
}

export const getStructures = cached(() =>
  readJson<Structure[]>(path.join(DATA_DIR, "structures.json")),
);

export const getDisorders = cached(() =>
  readJson<Disorder[]>(path.join(DATA_DIR, "disorders.json")),
);

export const getRules = cached(() =>
  readJson<Rule[]>(path.join(DATA_DIR, "rules.json")),
);

export const getThresholds = cached(() =>
  readJson<Threshold[]>(path.join(DATA_DIR, "thresholds.json")),
);

export const getCaseIndex = cached(() =>
  readJson<CaseSummary[]>(path.join(DATA_DIR, "cases", "index.json")),
);

export const getAtlasManifest = cached(() =>
  readJson<AtlasManifest>(path.join(ASSET_DIR, "manifest.json")),
);

export async function getCase(caseId: string): Promise<Case | null> {
  if (!isValidCaseId(caseId)) return null;
  try {
    return await readJson<Case>(path.join(DATA_DIR, "cases", `${caseId}.json`));
  } catch (error) {
    if (isNotFound(error)) return null;
    throw error;
  }
}

/** Every case file on disk, for generateStaticParams. */
export async function getAllCaseIds(): Promise<string[]> {
  const entries = await readdir(path.join(DATA_DIR, "cases"));
  return entries
    .filter((name) => name.endsWith(".json") && name !== "index.json")
    .map((name) => name.slice(0, -".json".length))
    .filter(isValidCaseId)
    .sort();
}

// --- lookups -----------------------------------------------------------------

export async function getStructureMap(): Promise<Map<string, Structure>> {
  const structures = await getStructures();
  return new Map(structures.map((s) => [s.structure_id, s]));
}

export async function getDisorderMap(): Promise<Map<string, Disorder>> {
  const disorders = await getDisorders();
  return new Map(disorders.map((d) => [d.disorder_id, d]));
}

export async function getRuleMap(): Promise<Map<string, Rule>> {
  const rules = await getRules();
  return new Map(rules.map((r) => [r.rule_id, r]));
}

// --- helpers -----------------------------------------------------------------

function isNotFound(error: unknown): boolean {
  return (
    typeof error === "object" &&
    error !== null &&
    (error as NodeJS.ErrnoException).code === "ENOENT"
  );
}

/**
 * Memoize a zero-argument loader for the lifetime of the process. The catalogs are
 * small and immutable at runtime, so re-reading them per request is pure waste.
 */
function cached<T>(load: () => Promise<T>): () => Promise<T> {
  let pending: Promise<T> | null = null;
  return () => {
    pending ??= load();
    return pending;
  };
}
