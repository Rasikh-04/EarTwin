"use client";

import { EditableText } from "@/components/edits/EditableText";
import { disorderEditKey, linkEditKey, structureEditKey } from "@/lib/edits";
import {
  ROLE_LABEL,
  rawValue,
  structureContext,
  summariseFinding,
  undrawnPartName,
} from "@/lib/findingText";
import {
  NEEDS_SOURCE,
  type DerivedFinding,
  type Disorder,
  type Rule,
  type Structure,
  type StructureMapping,
} from "@/lib/types";
import styles from "./StructurePanel.module.css";

/**
 * The side panel for a picked part, laid out in the order a doctor asks the questions:
 * what is this part, is it involved in this patient, and if so, on what evidence and why
 * this part. Rule ids and provenance stay available under "Technical details" for review.
 *
 * Every block of prose is cited and can be corrected in place by signed-in staff
 * (components/edits). A part with no checked source shows a visible gap, never text this
 * app made up (golden rule 1).
 */

/** What the case page knows that the atlas page does not. */
export interface CaseContext {
  findings: DerivedFinding[];
  rules: Record<string, Rule>;
  disorders: Record<string, Disorder>;
}

interface Props {
  structure: Structure;
  parent?: Structure;
  mappings: StructureMapping[];
  caseContext?: CaseContext;
  onClose: () => void;
}

export function StructurePanel({ structure, parent, mappings, caseContext, onClose }: Props) {
  return (
    <aside className={styles.panel}>
      <header className={styles.head}>
        <div>
          <h2 className={styles.name}>{structure.name}</h2>
          <p className={styles.context}>{structureContext(structure)}</p>
        </div>
        <button type="button" onClick={onClose} className={styles.close} aria-label="Close">
          ×
        </button>
      </header>

      <section className={styles.section}>
        <h3 className={styles.label}>About this part</h3>
        <EditableText
          editKey={structureEditKey(structure.structure_id)}
          original={structure.normal_function_description}
          originalSource={structure.description_source}
          subject={`what the ${structure.name.toLowerCase()} is and does`}
          gapMessage="No checked source has been found for this part yet, so no description is shown."
        />
        {parent && (
          <p className={styles.partOf}>
            Part of the <strong>{parent.name.toLowerCase()}</strong>.
          </p>
        )}
      </section>

      {caseContext && (
        <section className={styles.section}>
          <h3 className={styles.label}>In this patient</h3>
          {mappings.length === 0 ? (
            <p className={styles.notInvolved}>
              No finding in this record involves this part.
            </p>
          ) : (
            <ul className={styles.cards}>
              {mappings.map((mapping, i) => (
                <MappingCard
                  key={`${mapping.rule_id}-${i}`}
                  mapping={mapping}
                  structure={structure}
                  context={caseContext}
                />
              ))}
            </ul>
          )}
        </section>
      )}

      <footer className={styles.footer}>
        <span className={styles.ident}>{structure.structure_id}</span>
        <span>{structure.atlas_source}</span>
        <span className={styles.meshStatus} data-status={structure.mesh_status}>
          mesh {structure.mesh_status}
        </span>
      </footer>
    </aside>
  );
}

function MappingCard({
  mapping,
  structure,
  context,
}: {
  mapping: StructureMapping;
  structure: Structure;
  context: CaseContext;
}) {
  const finding = context.findings.find(
    (f) => f.rule_id === mapping.rule_id && f.side === structure.side,
  );
  const rule = context.rules[mapping.rule_id];
  const disorderId = finding?.disorder_id ?? rule?.disorder_id;
  const disorder = disorderId ? context.disorders[disorderId] : undefined;
  const summary = finding ? summariseFinding(finding, rule) : null;
  // The catalog's anatomical claim for this part, for its source.
  const claim = disorder?.affected_structures.find(
    (entry) => entry.structure_id === mapping.structure_id && entry.role === mapping.role,
  );

  return (
    <li className={styles.card} data-role={mapping.role}>
      <div className={styles.cardHead}>
        <strong className={styles.disorder}>{disorder?.name ?? mapping.rule_id}</strong>
        <span className={styles.roleBadge} data-role={mapping.role}>
          {ROLE_LABEL[mapping.role]}
        </span>
      </div>
      {finding && <p className={styles.confidence}>{finding.confidence} confidence</p>}

      {summary && (
        <div className={styles.block}>
          <h4 className={styles.subLabel}>What the record shows</h4>
          <p className={styles.headline}>{summary.headline}</p>
          {summary.facts.length > 0 && (
            <dl className={styles.facts}>
              {summary.facts.map((fact) => (
                <div key={fact.label} className={styles.fact}>
                  <dt>{fact.label}</dt>
                  <dd>{fact.value}</dd>
                </div>
              ))}
            </dl>
          )}
          {summary.standIn && (
            <p className={styles.standIn}>
              <strong>Stand-in.</strong> {summary.standIn}
            </p>
          )}
        </div>
      )}

      {disorderId && (
        <div className={styles.block}>
          <h4 className={styles.subLabel}>Why this part</h4>
          {mapping.substituted_for && (
            <p className={styles.substituted}>
              Shown here in place of {undrawnPartName(mapping.substituted_for)}
            </p>
          )}
          <EditableText
            editKey={linkEditKey(disorderId, structure.structure_id)}
            original={mapping.notes || NEEDS_SOURCE}
            originalSource={claim?.source ?? null}
            subject={`why ${disorder?.name.toLowerCase() ?? "this condition"} involves the ${structure.name.toLowerCase()}`}
          />
        </div>
      )}

      {disorder && (
        <details className={styles.more}>
          <summary>What this condition is</summary>
          <EditableText
            editKey={disorderEditKey(disorder.disorder_id)}
            original={disorder.description}
            originalSource={disorder.description_source}
            subject={`what ${disorder.name.toLowerCase()} is`}
          />
        </details>
      )}

      <details className={styles.more}>
        <summary>Technical details</summary>
        <dl className={styles.technical}>
          <div>
            <dt>Rule</dt>
            <dd>{mapping.rule_id}</dd>
          </div>
          {finding?.fired_on.path != null && (
            <div>
              <dt>Path</dt>
              <dd>{rawValue(finding.fired_on.path)}</dd>
            </div>
          )}
          <div>
            <dt>Evidence</dt>
            <dd>{mapping.evidence_type.replaceAll("_", " ")}</dd>
          </div>
          <div>
            <dt>Provenance</dt>
            <dd>{mapping.provenance}</dd>
          </div>
        </dl>
      </details>
    </li>
  );
}
