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
import styles from "./DerivedFindings.module.css";

/**
 * What the rule engine concluded for this case, and — equally load-bearing — what it
 * could not conclude and why.
 *
 * Golden rule 2: a disorder here exists because a rule fired on this case's own
 * measurements. `fired_on` shows the values it matched, so the decision is checkable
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
        >
          {disorder?.name ?? finding.disorder_id}
        </button>
        <span className={styles.sideTag}>{finding.side}</span>
        <span className={styles.confidence} data-level={finding.confidence}>
          {finding.confidence} confidence
        </span>
      </div>

      {rule && <p className={styles.uiLabel}>{rule.ui_label}</p>}

      {typeof finding.fired_on.approximation === "string" && (
        <p className={styles.approximation}>
          <strong>Approximation:</strong> {finding.fired_on.approximation}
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
        {open ? "Hide" : "Show"} what it fired on
      </button>

      {open && (
        <div className={styles.detail}>
          <dl className={styles.firedOn}>
            {Object.entries(finding.fired_on).map(([key, value]) => (
              <div key={key} className={styles.firedRow}>
                <dt>{key.replaceAll("_", " ")}</dt>
                <dd className="mono">{formatValue(value)}</dd>
              </div>
            ))}
          </dl>

          {rule && (
            <>
              <p className={styles.logic}>
                <span className={styles.detailLabel}>Logic</span>
                <code>{rule.logic}</code>
              </p>
              {rule.caveat && (
                <p className={styles.caveat}>
                  <span className={styles.detailLabel}>Caveat</span>
                  {rule.caveat}
                </p>
              )}
              <p className={styles.citations}>
                <span className={styles.detailLabel}>Citations</span>
                {rule.citations.map((c) => (
                  <Citation key={c} value={c} />
                ))}
              </p>
            </>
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

          <p className={styles.provenance}>{finding.provenance}</p>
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

function formatValue(value: unknown): string {
  if (value == null) return "not measured";
  if (Array.isArray(value)) return `[${value.map(formatValue).join(", ")}]`;
  if (typeof value === "boolean") return value ? "true" : "false";
  return String(value);
}

/** A case with no air-conduction thresholds on either ear, such as an infant tested
 * only by OAE or ABR, has not been tested out of a disorder. "No rule matched" would
 * read as a clean result there, so the empty state says what is actually true. */
function hasAudiogram(case_: Case): boolean {
  return (["right", "left"] as const).some(
    (side) => case_.measurements[side].air_conduction_db != null,
  );
}
