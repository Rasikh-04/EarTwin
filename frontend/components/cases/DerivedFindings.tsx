"use client";

import { useState } from "react";

import {
  type Case,
  type DerivedFinding,
  type Disorder,
  type Rule,
  isRuleBlocked,
} from "@/lib/types";
import { Citation } from "@/components/Citation";
import { EditableText } from "@/components/edits/EditableText";
import { disorderEditKey } from "@/lib/edits";
import { rawValue, summariseFinding } from "@/lib/findingText";
import styles from "./DerivedFindings.module.css";

/**
 * What the rule engine concluded for this case, and — equally load-bearing — what it
 * could not conclude and why.
 *
 * Golden rule 2: a disorder here exists because a rule fired on this case's own
 * measurements. Each card leads with what the record shows, in words (lib/findingText.ts),
 * and keeps the raw `fired_on` under "Technical details", so the decision is checkable
 * without rerunning the pipeline. `insufficient_input` is rendered with the same
 * weight, because a rule that could not run is not the same as a negative finding.
 */

interface Props {
  case_: Case;
  rules: Record<string, Rule>;
  disorders: Record<string, Disorder>;
  onSelectDisorder?: (disorderId: string | null) => void;
  selectedDisorderId?: string | null;
}

export function DerivedFindings({
  case_,
  rules,
  disorders,
  onSelectDisorder,
  selectedDisorderId,
}: Props) {
  return (
    <div className={styles.wrap}>
      <section>
        <h2 className={styles.heading}>Derived findings</h2>
        {case_.derived.length === 0 ? (
          <p className={styles.noneFired}>
            {hasAudiogram(case_) ? (
              <>
                No rule matched this case&rsquo;s measurements. That is the finding — no
                disorder is offered in place of one.
              </>
            ) : (
              <>
                No pure-tone audiogram was recorded for this case, so most rules could
                not run. Nothing is concluded either way; the rules that could not run
                are listed below.
              </>
            )}
          </p>
        ) : (
          <ul className={styles.findings}>
            {case_.derived.map((finding, i) => (
              <FindingCard
                key={`${finding.rule_id}-${finding.side}-${i}`}
                finding={finding}
                rule={rules[finding.rule_id]}
                disorder={disorders[finding.disorder_id]}
                selected={selectedDisorderId === finding.disorder_id}
                onSelect={onSelectDisorder}
              />
            ))}
          </ul>
        )}
      </section>

      <InsufficientInputs case_={case_} rules={rules} disorders={disorders} />
    </div>
  );
}

function FindingCard({
  finding,
  rule,
  disorder,
  selected,
  onSelect,
}: {
  finding: DerivedFinding;
  rule: Rule | undefined;
  disorder: Disorder | undefined;
  selected: boolean;
  onSelect?: (disorderId: string | null) => void;
}) {
  const [open, setOpen] = useState(false);
  const blocked = rule ? isRuleBlocked(rule) : false;
  const summary = summariseFinding(finding, rule);

  return (
    <li
      className={styles.finding}
      data-side={finding.side}
      data-selected={selected || undefined}
    >
      <div className={styles.findingHead}>
        <button
          type="button"
          className={styles.name}
          onClick={() => onSelect?.(selected ? null : finding.disorder_id)}
          aria-pressed={selected}
          title="Highlight only this condition's parts on the 3D ear"
        >
          {disorder?.name ?? finding.disorder_id}
        </button>
        <span className={styles.sideTag}>{finding.side}</span>
        <span className={styles.confidence} data-level={finding.confidence}>
          {finding.confidence} confidence
        </span>
      </div>

      <p className={styles.headline}>{summary.headline}</p>

      {summary.standIn && (
        <p className={styles.approximation}>
          <strong>Stand-in.</strong> {summary.standIn}
        </p>
      )}

      {blocked && (
        <p className={styles.blocked}>
          This rule carries <code>NEEDS_SOURCE</code> and does not ship until a citation
          is supplied or the rule is dropped.
        </p>
      )}

      <button
        type="button"
        className={styles.disclosure}
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
      >
        {open ? "Hide details" : "Show details"}
      </button>

      {open && (
        <div className={styles.detail}>
          {summary.facts.length > 0 && (
            <div className={styles.detailBlock}>
              <span className={styles.detailLabel}>What the record shows</span>
              <dl className={styles.facts}>
                {summary.facts.map((fact) => (
                  <div key={fact.label} className={styles.fact}>
                    <dt>{fact.label}</dt>
                    <dd>{fact.value}</dd>
                  </div>
                ))}
              </dl>
            </div>
          )}

          {disorder && (
            <div className={styles.detailBlock}>
              <span className={styles.detailLabel}>What this condition is</span>
              <EditableText
                editKey={disorderEditKey(disorder.disorder_id)}
                original={disorder.description}
                originalSource={disorder.description_source}
                subject={`what ${disorder.name.toLowerCase()} is`}
              />
            </div>
          )}

          {rule?.caveat && (
            <div className={styles.detailBlock}>
              <span className={styles.detailLabel}>Limits of this finding</span>
              <p className={styles.caveat}>{rule.caveat}</p>
            </div>
          )}

          {rule && (
            <div className={styles.detailBlock}>
              <span className={styles.detailLabel}>Sources for the rule</span>
              <p className={styles.citations}>
                {rule.citations.map((c) => (
                  <Citation key={c} value={c} />
                ))}
              </p>
            </div>
          )}

          <details className={styles.technical}>
            <summary>Technical details</summary>
            {rule && (
              <p className={styles.logic}>
                <span className={styles.detailLabel}>Rule {rule.rule_id}</span>
                <code>{rule.logic}</code>
              </p>
            )}

            {finding.thresholds_used && finding.thresholds_used.length > 0 && (
              <div className={styles.thresholds}>
                <span className={styles.detailLabel}>Thresholds compared against</span>
                <ul>
                  {finding.thresholds_used.map((t) => (
                    <li key={t.threshold}>
                      <code>{t.threshold}</code>{" "}
                      {t.value == null ? (
                        <em className={styles.absent}>no value derived</em>
                      ) : (
                        <>
                          = {t.value} {t.units}
                        </>
                      )}{" "}
                      <span className={styles.basis} data-basis={t.basis}>
                        {t.basis}
                      </span>{" "}
                      <Citation value={t.source} />
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <span className={styles.detailLabel}>Values as stored</span>
            <dl className={styles.firedOn}>
              {Object.entries(finding.fired_on).map(([key, value]) => (
                <div key={key} className={styles.firedRow}>
                  <dt>{key.replaceAll("_", " ")}</dt>
                  <dd className="mono">{rawValue(value)}</dd>
                </div>
              ))}
            </dl>

            <p className={styles.provenance}>{finding.provenance}</p>
          </details>
        </div>
      )}
    </li>
  );
}

function InsufficientInputs({
  case_,
  rules,
  disorders,
}: {
  case_: Case;
  rules: Record<string, Rule>;
  disorders: Record<string, Disorder>;
}) {
  const [open, setOpen] = useState(false);
  if (case_.insufficient_input.length === 0) return null;

  // Same rule on both ears is one line with two sides, not two near-identical lines.
  const grouped = new Map<string, { missing: string[]; sides: string[] }>();
  for (const entry of case_.insufficient_input) {
    const key = `${entry.rule_id}|${entry.missing.join(",")}`;
    const existing = grouped.get(key);
    if (existing) {
      if (entry.side) existing.sides.push(entry.side);
    } else {
      grouped.set(key, { missing: entry.missing, sides: entry.side ? [entry.side] : [] });
    }
  }

  return (
    <section>
      <button
        type="button"
        className={styles.insufficientToggle}
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
      >
        <h2 className={styles.heading}>
          Rules that could not run ({grouped.size})
        </h2>
        <span className={styles.chevron} data-open={open || undefined} aria-hidden="true">
          ▸
        </span>
      </button>

      <p className={styles.insufficientNote}>
        These rules were considered and lacked an input on this tier. A disorder missing
        from the list above may be missing because it was never testable here, not
        because it was ruled out.
      </p>

      {open && (
        <ul className={styles.insufficientList}>
          {[...grouped.entries()].map(([key, { missing, sides }]) => {
            const ruleId = key.split("|")[0];
            const rule = rules[ruleId];
            const disorder = rule ? disorders[rule.disorder_id] : undefined;
            return (
              <li key={key} className={styles.insufficientItem}>
                <span className={styles.insufficientName}>
                  {disorder?.name ?? rule?.disorder_id ?? ruleId}
                </span>
                {sides.length > 0 && sides.length < 2 && (
                  <span className={styles.sideTag}>{sides[0]}</span>
                )}
                <span className={styles.missing}>
                  needs{" "}
                  {missing.map((m) => (
                    <code key={m}>{m}</code>
                  ))}
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

/** A case with no air-conduction thresholds on either ear, such as an infant tested
 * only by OAE or ABR, has not been tested out of a disorder. "No rule matched" would
 * read as a clean result there, so the empty state says what is actually true. */
function hasAudiogram(case_: Case): boolean {
  return (["right", "left"] as const).some(
    (side) => case_.measurements[side].air_conduction_db != null,
  );
}
