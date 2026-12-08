import "server-only";

import { mkdir, readFile, rename, writeFile } from "node:fs/promises";
import path from "node:path";

import type { EditEvent, EditMap, TextEdit } from "./edits";

/**
 * Where clinician edits live: one JSON file on the machine that runs the app.
 *
 * Not in /public/data, which the Python pipeline regenerates, and not in the contract: an
 * edit is a correction on top of the published catalog, kept with its history until someone
 * folds it into the fixtures through a reviewed change. EARTWIN_EDITS_FILE moves it, for
 * example to share one file between the demo checkout and the clinic copy.
 *
 * The file holds descriptions of ear parts and conditions plus the editor's name. It never
 * holds patient data: an edit key names a part or a condition, never a case.
 */

interface EditsFile {
  version: 1;
  edits: EditMap;
  history: EditEvent[];
}

/** Enough to see who changed what over a long pilot without growing without bound. */
const HISTORY_CAP = 2000;

export function editsFilePath(): string {
  return process.env.EARTWIN_EDITS_FILE || path.join(process.cwd(), "edits", "doctor-edits.json");
}

async function load(): Promise<EditsFile> {
  let raw: string;
  try {
    raw = await readFile(editsFilePath(), "utf8");
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code === "ENOENT") return empty();
    throw error;
  }
  const parsed = JSON.parse(raw) as Partial<EditsFile>;
  return {
    version: 1,
    edits: parsed.edits && typeof parsed.edits === "object" ? parsed.edits : {},
    history: Array.isArray(parsed.history) ? parsed.history : [],
  };
}

function empty(): EditsFile {
  return { version: 1, edits: {}, history: [] };
}

/** Write to a temporary file and rename it over the old one, so a crash mid-write cannot
 *  leave half a file behind. */
async function store(file: EditsFile): Promise<void> {
  const target = editsFilePath();
  await mkdir(path.dirname(target), { recursive: true });
  const temporary = `${target}.${process.pid}.${Date.now()}.tmp`;
  await writeFile(temporary, JSON.stringify(file, null, 2) + "\n", "utf8");
  await rename(temporary, target);
}

// One write at a time. Two doctors saving at once each load, change and store the file;
// without this the second store would drop the first doctor's edit.
let queue: Promise<unknown> = Promise.resolve();
function serialised<T>(task: () => Promise<T>): Promise<T> {
  const run = queue.then(task, task);
  queue = run.catch(() => undefined);
  return run;
}

export async function readEdits(): Promise<EditMap> {
  return (await load()).edits;
}

export function saveEdit(key: string, edit: TextEdit): Promise<EditMap> {
  return serialised(async () => {
    const file = await load();
    const previous = file.edits[key]?.text ?? null;
    file.edits[key] = edit;
    record(file, {
      key,
      action: "edit",
      editor: edit.editor,
      at: edit.edited_at,
      text: edit.text,
      source: edit.source,
      previous_text: previous,
    });
    await store(file);
    return file.edits;
  });
}

/** Drop the edit so the cited original shows again. The history keeps what was removed. */
export function restoreOriginal(key: string, editor: string, at: string): Promise<EditMap> {
  return serialised(async () => {
    const file = await load();
    const previous = file.edits[key]?.text ?? null;
    if (previous === null) return file.edits;
    delete file.edits[key];
    record(file, {
      key,
      action: "restore",
      editor,
      at,
      text: null,
      source: null,
      previous_text: previous,
    });
    await store(file);
    return file.edits;
  });
}

function record(file: EditsFile, event: EditEvent): void {
  file.history.push(event);
  if (file.history.length > HISTORY_CAP) {
    file.history.splice(0, file.history.length - HISTORY_CAP);
  }
}
