import { getAtlasManifest, getCaseIndex, getCase } from "@/lib/data";

import styles from "./SiteFooter.module.css";

const CC_BY_SA_URL = "https://creativecommons.org/licenses/by-sa/4.0/";

/**
 * Attribution. Z-Anatomy is CC BY-SA 4.0, so crediting it is a licence
 * obligation on every page that ships its derived meshes, not a nicety
 * (docs/DISCOVERY.md §8.3). NHANES is US-government public domain and needs no
 * permission, but naming the cycle is what lets a reader verify a case against
 * the source.
 *
 * Both strings are read out of the pipeline's own provenance records rather than
 * retyped here, so the credit cannot drift away from what was actually exported.
 */
export async function SiteFooter() {
  const [manifest, cases] = await Promise.all([getAtlasManifest(), getCaseIndex()]);
  const sourceUrl = repositoryUrl(manifest.atlas_source);
  const datasets = await caseDatasets(cases);

  return (
    <footer className={styles.footer}>
      <p className={styles.line}>
        <span className={styles.label}>Anatomy</span>
        {manifest.atlas_source}
        {sourceUrl ? (
          <>
            {" ("}
            <a href={sourceUrl} target="_blank" rel="noopener noreferrer">
              source
            </a>
            {", "}
            <a href={CC_BY_SA_URL} target="_blank" rel="noopener noreferrer">
              licence
            </a>
            {")"}
          </>
        ) : null}
      </p>
      {datasets.map(({ source, dataset, count }) => (
        <p key={source} className={styles.line}>
          <span className={styles.label}>Cases</span>
          {dataset} — {count} {count === 1 ? "case" : "cases"}
          {source === "nhanes"
            ? ", US National Center for Health Statistics, public domain."
            : "."}
        </p>
      ))}
      <p className={styles.fine}>
        The meshes shown here are adaptations of the Z-Anatomy atlas and carry the
        same CC BY-SA 4.0 terms. Findings are computed from each case&rsquo;s own
        measurements, pending expert review, and not for clinical use.
      </p>
    </footer>
  );
}

/**
 * The manifest records provenance as one human-readable line whose last field is
 * a bare repository path ("Z-Anatomy, CC BY-SA 4.0, github.com/..."). Linking it
 * means finding that field, so there is never a second copy of the URL to
 * disagree with the exported record.
 */
function repositoryUrl(atlasSource: string): string | null {
  const host = atlasSource
    .split(",")
    .map((part) => part.trim())
    .find((part) => /^[a-z0-9.-]+\.[a-z]{2,}\/\S+$/i.test(part));
  return host ? `https://${host}` : null;
}

/**
 * One credit line per distinct case source, largest first.
 *
 * The index carries no dataset name — that is a property of the case file — but it
 * does carry the source, and the dataset name is a property of the source. So this
 * reads one case per source rather than all of them, and a mixed build credits each
 * dataset separately instead of attributing every case to whichever one sorts first.
 */
async function caseDatasets(
  cases: Awaited<ReturnType<typeof getCaseIndex>>,
): Promise<{ source: string; dataset: string; count: number }[]> {
  const bySource = new Map<string, { count: number; caseId: string }>();
  for (const entry of cases) {
    const seen = bySource.get(entry.source);
    if (seen) seen.count += 1;
    else bySource.set(entry.source, { count: 1, caseId: entry.case_id });
  }

  const resolved = await Promise.all(
    [...bySource.entries()].map(async ([source, { count, caseId }]) => {
      const record = await getCase(caseId);
      return record ? { source, dataset: record.source_dataset, count } : null;
    }),
  );
  return resolved
    .filter((entry) => entry !== null)
    .sort((a, b) => b.count - a.count);
}
