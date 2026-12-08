import Link from "next/link";

import { Citation } from "@/components/Citation";
import { EditableText } from "@/components/edits/EditableText";
import { getCaseIndex, getDisorders, getRules } from "@/lib/data";
import { disorderEditKey } from "@/lib/edits";
import { NEEDS_SOURCE, isRuleBlocked } from "@/lib/types";
import styles from "./page.module.css";

export const metadata = { title: "Disorders — EarTwin" };

/**
 * The disorder catalog, with its citation debt on the surface rather than hidden.
 *
 * A disorder whose rule carries NEEDS_SOURCE, or whose anatomical claims are uncited,
 * is shown as blocked. Case counts are the real counts — a disorder with five
 * candidate cases is presented as five cases, not padded (docs/ARCHITECTURE.md).
 */
export default async function DisordersPage() {
  const [disorders, rules, cases] = await Promise.all([
    getDisorders(),
    getRules(),
    getCaseIndex(),
  ]);

  const ruleById = new Map(rules.map((r) => [r.rule_id, r]));

  const caseCount = new Map<string, number>();
  for (const c of cases) {
    for (const id of c.disorder_ids) {
      caseCount.set(id, (caseCount.get(id) ?? 0) + 1);
    }
  }

  return (
    <>
      <h1>Disorders</h1>
      <p className={styles.intro}>
        {disorders.length} disorders in the catalog. Each one is reachable only through
        a rule that fires on a case&rsquo;s own measurements.
      </p>

      <ul className={styles.list}>
        {disorders.map((disorder) => {
          const disorderRules = disorder.derived_by_rules
            .map((id) => ruleById.get(id))
            .filter((r) => r !== undefined);

          const blockedRules = disorderRules.filter(isRuleBlocked);
          const uncitedStructures = disorder.affected_structures.filter(
            (s) => s.source === NEEDS_SOURCE,
          );
          const blocked = blockedRules.length > 0 || uncitedStructures.length > 0;
          const count = caseCount.get(disorder.disorder_id) ?? 0;

          return (
            <li key={disorder.disorder_id} className={styles.card} data-blocked={blocked || undefined}>
              <header className={styles.cardHead}>
                <div>
                  <h2 className={styles.name}>{disorder.name}</h2>
                  <span className={styles.category}>{disorder.category}</span>
                </div>
                <span className={styles.count} data-empty={count === 0 || undefined}>
                  {count} case{count === 1 ? "" : "s"}
                </span>
              </header>

              <div className={styles.description}>
                <EditableText
                  editKey={disorderEditKey(disorder.disorder_id)}
                  original={disorder.description}
                  originalSource={disorder.description_source}
                  subject={`what ${disorder.name.toLowerCase()} is`}
                />
              </div>

              {blocked && (
                <div className={styles.blocked}>
                  <strong>Blocked from shipping.</strong>
                  <ul>
                    {blockedRules.map((rule) => (
                      <li key={rule.rule_id}>
                        Rule <code>{rule.rule_id}</code> has no verified citation.
                      </li>
                    ))}
                    {uncitedStructures.length > 0 && (
                      <li>
                        {uncitedStructures.length} anatomical claim
                        {uncitedStructures.length === 1 ? "" : "s"} uncited:{" "}
                        {uncitedStructures.map((s) => s.structure_id).join(", ")}
                      </li>
                    )}
                  </ul>
                </div>
              )}

              <div className={styles.rules}>
                {disorderRules.map((rule) => (
                  <div key={rule.rule_id} className={styles.rule}>
                    <code className={styles.ruleId}>{rule.rule_id}</code>
                    <span className={styles.logic}>{rule.logic}</span>
                    <span className={styles.ruleCitations}>
                      {rule.citations.map((c) => (
                        <Citation key={c} value={c} />
                      ))}
                    </span>
                  </div>
                ))}
              </div>

              {count > 0 && (
                <Link
                  href={`/?disorder=${disorder.disorder_id}`}
                  className={styles.browse}
                >
                  Browse its cases →
                </Link>
              )}
            </li>
          );
        })}
      </ul>
    </>
  );
}
