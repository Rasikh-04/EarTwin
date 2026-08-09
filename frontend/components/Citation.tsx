import { NEEDS_SOURCE } from "@/lib/types";
import styles from "./Citation.module.css";

/**
 * Renders one citation string. Three cases, and the distinction between them is the
 * whole point:
 *
 *  - "PMID:26832942" / "DOI:10.1177/..." — a real reference, linked out.
 *  - "NEEDS_SOURCE" — no citation exists. Shown as a visible pending marker.
 *  - "TODO(ent-review)" — a value awaiting expert sign-off.
 *
 * A missing citation is never rendered as blank, and never as prose that implies a
 * source exists (golden rule 1, docs/ARCHITECTURE.md).
 */
export function Citation({ value }: { value: string }) {
  if (value === NEEDS_SOURCE) {
    return (
      <span className={styles.pending} title="No citation yet. This does not ship.">
        NEEDS_SOURCE
      </span>
    );
  }

  if (value.startsWith("TODO(")) {
    return (
      <span className={styles.pending} title="Awaiting expert review.">
        {value}
      </span>
    );
  }

  const href = citationUrl(value);
  if (!href) return <span className={styles.plain}>{value}</span>;

  return (
    <a className={styles.link} href={href} target="_blank" rel="noreferrer noopener">
      {value}
    </a>
  );
}

function citationUrl(value: string): string | null {
  if (value.startsWith("PMID:")) {
    const id = value.slice("PMID:".length).trim();
    return /^\d+$/.test(id) ? `https://pubmed.ncbi.nlm.nih.gov/${id}/` : null;
  }
  if (value.startsWith("DOI:")) {
    const doi = value.slice("DOI:".length).trim();
    return doi ? `https://doi.org/${encodeURI(doi)}` : null;
  }
  return null;
}
