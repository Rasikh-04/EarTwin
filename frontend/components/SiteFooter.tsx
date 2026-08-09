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
  const caseSource = await firstCaseDataset(cases);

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
      {caseSource ? (
        <p className={styles.line}>
          <span className={styles.label}>Cases</span>
          {caseSource} — {cases.length} cases, US National Center for Health
          Statistics, public domain.
        </p>
      ) : null}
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
 * The case index carries no dataset name — it is per case — so the credit comes
 * from a real case file. Every shipped case is NHANES today; if a second source
 * ever ships this needs to list the distinct datasets instead.
 */
async function firstCaseDataset(
  cases: Awaited<ReturnType<typeof getCaseIndex>>,
): Promise<string | null> {
  const first = cases[0];
  if (!first) return null;
  const record = await getCase(first.case_id);
  return record?.source_dataset ?? null;
}
