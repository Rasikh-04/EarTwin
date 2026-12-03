"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useMemo, useState } from "react";

import type { CaseSource, CaseSummary, WhoGrade } from "@/lib/types";
import { GradeChip } from "@/components/evidence/GradeChip";
import styles from "./CaseBrowser.module.css";

interface Props {
  cases: CaseSummary[];
  disorderNames: Record<string, string>;
}

/** Cards rendered at once. The clinic export is ~3,100 cases and a card is a link, so
 * rendering them all at once is thousands of DOM nodes nobody scrolls through. */
const PAGE_SIZE = 60;

const ALL = "__all__";
const NONE = "__none__";

const SOURCE_LABELS: Record<CaseSource, string> = { nhanes: "NHANES", clinic: "Clinic" };

/**
 * The filter lives in the URL rather than in component state, because it is
 * linked to from outside: the disorder catalog points here with ?disorder=<id>.
 * Holding it in state would make that link land on an unfiltered list, and would
 * make a filtered view impossible to share.
 */
export function CaseBrowser({ cases, disorderNames }: Props) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const [limit, setLimit] = useState(PAGE_SIZE);
  const disorderFilter = searchParams.get("disorder") ?? ALL;
  // The sources actually published. A clinic-only build has one, and a filter with a
  // single choice is noise, so it is shown only when there is something to choose.
  const sources = useMemo(
    () => [...new Set(cases.map((c) => c.source))].sort() as CaseSource[],
    [cases],
  );
  // A ?source= left over from a link made when there were two sources must not hide
  // every case behind a filter that is no longer on screen.
  const sourceFilter = sources.length > 1 ? (searchParams.get("source") ?? ALL) : ALL;

  const setFilter = useCallback(
    (key: string, value: string) => {
      const next = new URLSearchParams(searchParams.toString());
      if (value === ALL) next.delete(key);
      else next.set(key, value);
      const query = next.toString();
      setLimit(PAGE_SIZE);
      // replace, not push: cycling a dropdown should not fill the back button.
      router.replace(query ? `${pathname}?${query}` : pathname, { scroll: false });
    },
    [pathname, router, searchParams],
  );

  const disorderOptions = useMemo(() => {
    const ids = new Set<string>();
    for (const c of cases) for (const id of c.disorder_ids) ids.add(id);
    return [...ids].sort((a, b) =>
      (disorderNames[a] ?? a).localeCompare(disorderNames[b] ?? b),
    );
  }, [cases, disorderNames]);

  const visible = useMemo(
    () =>
      cases.filter((c) => {
        if (sourceFilter !== ALL && c.source !== sourceFilter) return false;
        if (disorderFilter === ALL) return true;
        if (disorderFilter === NONE) return c.disorder_ids.length === 0;
        return c.disorder_ids.includes(disorderFilter);
      }),
    [cases, disorderFilter, sourceFilter],
  );

  return (
    <>
      <div className={styles.filters}>
        <label className={styles.filter}>
          <span>Disorder</span>
          <select
            value={disorderFilter}
            onChange={(e) => setFilter("disorder", e.target.value)}
          >
            <option value={ALL}>All</option>
            <option value={NONE}>No rule matched</option>
            {/* A disorder in the catalog that no case carries is still linkable
                from /disorders. Showing it, with an empty result below, says that
                honestly; silently resetting to All would not. */}
            {isUnlisted(disorderFilter, disorderOptions) && (
              <option value={disorderFilter}>
                {disorderNames[disorderFilter] ?? disorderFilter} (0)
              </option>
            )}
            {disorderOptions.map((id) => (
              <option key={id} value={id}>
                {disorderNames[id] ?? id}
              </option>
            ))}
          </select>
        </label>
        {sources.length > 1 && (
          <label className={styles.filter}>
            <span>Source</span>
            <select
              value={sourceFilter}
              onChange={(e) => setFilter("source", e.target.value)}
            >
              <option value={ALL}>All</option>
              {sources.map((source) => (
                <option key={source} value={source}>
                  {SOURCE_LABELS[source] ?? source}
                </option>
              ))}
            </select>
          </label>
        )}
        <span className={styles.count}>
          {Math.min(limit, visible.length)} shown &middot; {visible.length} of{" "}
          {cases.length}
        </span>
      </div>

      <div className={styles.grid}>
        {visible.slice(0, limit).map((c) => (
          <Link key={c.case_id} href={`/cases/${c.case_id}`} className={styles.card}>
            <div className={styles.cardHead}>
              <span className={styles.caseId}>{c.case_id}</span>
              <span className={styles.meta}>
                {c.age_band} &middot; {c.sex}
              </span>
            </div>

            <div className={styles.grades}>
              <GradeChip side="right" grade={c.who_grade.right as WhoGrade | null} />
              <GradeChip side="left" grade={c.who_grade.left as WhoGrade | null} />
            </div>

            <div className={styles.disorders}>
              {c.disorder_ids.length === 0 ? (
                <span className={styles.noMatch}>No rule matched</span>
              ) : (
                c.disorder_ids.map((id) => (
                  <span key={id} className={styles.tag}>
                    {disorderNames[id] ?? id}
                  </span>
                ))
              )}
            </div>
          </Link>
        ))}
      </div>

      {visible.length > limit && (
        <button
          type="button"
          className={styles.more}
          onClick={() => setLimit((current) => current + PAGE_SIZE)}
        >
          Show {Math.min(PAGE_SIZE, visible.length - limit)} more
        </button>
      )}

      {visible.length === 0 && (
        <p className={styles.empty}>No case matches this filter.</p>
      )}
    </>
  );
}

/** True for a disorder filter that no shipped case carries, so the select needs
 * an option of its own to display it. */
function isUnlisted(filter: string, options: string[]): boolean {
  return filter !== ALL && filter !== NONE && !options.includes(filter);
}
