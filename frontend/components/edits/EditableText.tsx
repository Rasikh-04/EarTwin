"use client";

import Link from "next/link";
import { useId, useState } from "react";

import { Citation } from "@/components/Citation";
import { EDIT_LIMITS } from "@/lib/edits";
import { isPending, type SourcedText } from "@/lib/types";
import { useEdits } from "./EditsProvider";
import styles from "./EditableText.module.css";

/**
 * A block of cited prose that a signed-in clinician can correct in place.
 *
 * The reader can always tell which kind of text they are reading: the cited original
 * carries its source and a "pending ENT review" tag; a correction carries the name of
 * the clinician who made it, the date, and the source they gave, with the original one
 * click away. A part with no checked source says so instead of showing anything.
 */

interface Props {
  /** structure:…, disorder:… or link:… (lib/edits.ts). */
  editKey: string;
  /** The cited text from the catalog, or NEEDS_SOURCE. */
  original: SourcedText;
  originalSource: string | null;
  /** What the block is about, for the edit form's label, e.g. "what this part does". */
  subject: string;
  /** Shown instead of the text when there is no cited original and no correction. */
  gapMessage?: string;
}

export function EditableText({ editKey, original, originalSource, subject, gapMessage }: Props) {
  const { edits, session, editorName, setEditorName, save, restore } = useEdits();
  const edit = edits[editKey];
  const gap = isPending(original);

  const [mode, setMode] = useState<"read" | "edit" | "signin">("read");
  const [showOriginal, setShowOriginal] = useState(false);
  const [draft, setDraft] = useState({ text: "", source: "", editor: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const formId = useId();

  function startEditing() {
    if (!session?.signedIn) {
      setMode("signin");
      return;
    }
    setDraft({
      text: edit?.text ?? (gap ? "" : original),
      source: edit?.source ? edit.source.replace(/^URL:/, "") : "",
      editor: editorName,
    });
    setError(null);
    setMode("edit");
  }

  async function submit() {
    setBusy(true);
    const problem = await save(editKey, draft);
    setBusy(false);
    if (problem) {
      setError(problem);
      return;
    }
    setEditorName(draft.editor.trim());
    setMode("read");
    setShowOriginal(false);
  }

  async function restoreOriginal() {
    setBusy(true);
    const problem = await restore(editKey, draft.editor);
    setBusy(false);
    if (problem) {
      setError(problem);
      return;
    }
    setEditorName(draft.editor.trim());
    setMode("read");
  }

  if (mode === "edit") {
    return (
      <form
        className={styles.form}
        onSubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
      >
        <label className={styles.field} htmlFor={`${formId}-text`}>
          Corrected text: {subject}
        </label>
        <textarea
          id={`${formId}-text`}
          className={styles.textarea}
          value={draft.text}
          maxLength={EDIT_LIMITS.text}
          rows={5}
          autoFocus
          onChange={(event) => setDraft({ ...draft, text: event.target.value })}
        />
        <span className={styles.counter}>
          {draft.text.length} / {EDIT_LIMITS.text}
        </span>

        <label className={styles.field} htmlFor={`${formId}-source`}>
          Source <span className={styles.optional}>(a link, PMID:… or DOI:…, optional)</span>
        </label>
        <input
          id={`${formId}-source`}
          className={styles.input}
          value={draft.source}
          maxLength={EDIT_LIMITS.source}
          placeholder="https://…"
          onChange={(event) => setDraft({ ...draft, source: event.target.value })}
        />

        <label className={styles.field} htmlFor={`${formId}-editor`}>
          Your name <span className={styles.optional}>(shown with the correction)</span>
        </label>
        <input
          id={`${formId}-editor`}
          className={styles.input}
          value={draft.editor}
          maxLength={EDIT_LIMITS.editor}
          autoComplete="name"
          onChange={(event) => setDraft({ ...draft, editor: event.target.value })}
        />

        {error && (
          <p className={styles.error} role="alert">
            {error}
          </p>
        )}

        <div className={styles.actions}>
          <button
            type="submit"
            className={styles.primary}
            disabled={busy || !draft.text.trim() || draft.editor.trim().length < 2}
          >
            {busy ? "Saving…" : "Save correction"}
          </button>
          <button type="button" onClick={() => setMode("read")} disabled={busy}>
            Cancel
          </button>
          {edit && (
            <button
              type="button"
              className={styles.restore}
              onClick={() => void restoreOriginal()}
              disabled={busy || draft.editor.trim().length < 2}
              title="Remove the correction and show the cited original again"
            >
              Restore original
            </button>
          )}
        </div>
      </form>
    );
  }

  return (
    <div className={styles.block} data-edited={edit ? "" : undefined}>
      {edit ? (
        <>
          <Paragraphs text={edit.text} />
          <p className={styles.meta}>
            <span className={styles.editedTag}>Corrected</span> by {edit.editor} on {formatDate(edit.edited_at)}
            {edit.source ? (
              <>
                {" · "}
                <Citation value={edit.source} />
              </>
            ) : (
              <span className={styles.noSource}> · no source given</span>
            )}
          </p>
          <button
            type="button"
            className={styles.link}
            onClick={() => setShowOriginal((v) => !v)}
            aria-expanded={showOriginal}
          >
            {showOriginal ? "Hide original" : "Show original"}
          </button>
          {showOriginal && (
            <div className={styles.original}>
              {gap ? (
                <p className={styles.gap}>There was no cited text here before the correction.</p>
              ) : (
                <>
                  <Paragraphs text={original} />
                  {originalSource && <Citation value={originalSource} />}
                </>
              )}
            </div>
          )}
        </>
      ) : gap ? (
        <p className={styles.gap}>
          {gapMessage ?? "No checked source yet, so nothing is shown here."}{" "}
          <Citation value="NEEDS_SOURCE" />
        </p>
      ) : (
        <>
          <Paragraphs text={original} />
          <p className={styles.meta}>
            {originalSource && (
              <>
                <span className={styles.metaLabel}>Source</span>
                <Citation value={originalSource} />
              </>
            )}
            <span className={styles.reviewTag} title="Not yet checked by an ENT specialist or audiologist">
              Pending ENT review
            </span>
          </p>
        </>
      )}

      <div className={styles.editRow}>
        <button type="button" className={styles.editButton} onClick={startEditing}>
          {gap && !edit ? "Add text" : "Edit"}
        </button>
      </div>

      {mode === "signin" && (
        <p className={styles.hint} role="status">
          {session && !session.configured ? (
            <>Editing is switched off here: the server has no staff passcode set.</>
          ) : (
            <>
              Only clinic staff can correct this text.{" "}
              <Link href="/staff">Sign in on the Staff page</Link>, then come back and press Edit.
            </>
          )}{" "}
          <button type="button" className={styles.link} onClick={() => setMode("read")}>
            Dismiss
          </button>
        </p>
      )}
    </div>
  );
}

/** Blank lines in a correction become paragraph breaks; single line breaks are kept. */
function Paragraphs({ text }: { text: string }) {
  return (
    <>
      {text.split(/\n{2,}/).map((paragraph, i) => (
        <p key={i} className={styles.text}>
          {paragraph}
        </p>
      ))}
    </>
  );
}

function formatDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}
