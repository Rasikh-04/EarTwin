"use client";

import Link from "next/link";
import { useMemo, useState } from "react";

import type { CaseSummary, WhoGrade } from "@/lib/types";
import { GradeChip } from "@/components/evidence/GradeChip";
import styles from "./CaseBrowser.module.css";

interface Props {
  cases: CaseSummary[];
  disorderNames: Record<string, string>;
}

const ALL = "__all__";

export function CaseBrowser({ cases, disorderNames }: Props) {
  const [disorderFilter, setDisorderFilter] = useState(ALL);
  const [sourceFilter, setSourceFilter] = useState(ALL);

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
        if (disorderFilter === "__none__") return c.disorder_ids.length === 0;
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
            onChange={(e) => setDisorderFilter(e.target.value)}
          >
            <option value={ALL}>All</option>
            <option value="__none__">No rule matched</option>
            {disorderOptions.map((id) => (
              <option key={id} value={id}>
                {disorderNames[id] ?? id}
              </option>
            ))}
          </select>
        </label>
        <label className={styles.filter}>
          <span>Source</span>
          <select value={sourceFilter} onChange={(e) => setSourceFilter(e.target.value)}>
            <option value={ALL}>All</option>
            <option value="nhanes">NHANES</option>
            <option value="clinic">Clinic</option>
          </select>
        </label>
        <span className={styles.count}>
          {visible.length} of {cases.length}
        </span>
      </div>

      <div className={styles.grid}>
        {visible.map((c) => (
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

      {visible.length === 0 && (
        <p className={styles.empty}>No case matches this filter.</p>
      )}
    </>
  );
}
