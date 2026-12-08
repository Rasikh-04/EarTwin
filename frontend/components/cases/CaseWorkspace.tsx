"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useMemo, useState } from "react";

import type {
  Case,
  Disorder,
  FrequencyKey,
  Rule,
  Side,
  Structure,
} from "@/lib/types";
import { Audiogram } from "@/components/evidence/Audiogram";
import { GradeChip } from "@/components/evidence/GradeChip";
import { OtoscopyPanel } from "@/components/evidence/OtoscopyPanel";
import { TympanogramPanel } from "@/components/evidence/TympanogramPanel";
import { IdentityPanel } from "./IdentityPanel";
import { DerivedFindings } from "./DerivedFindings";
import styles from "./CaseWorkspace.module.css";

/**
 * Explorer and evidence, side by side rather than as two steps.
 *
 * The atlas canvas is the app's only WebGL context and it stays mounted while the
 * reader works through the evidence, so inspecting a frequency or a rule can drive
 * the highlight live. That interaction is available precisely because the ear's
 * evidence is 2D (docs/ARCHITECTURE.md, "One WebGL context").
 */

// The viewer pulls in three.js; keep it out of the initial bundle and off the server.
const AtlasViewer = dynamic(
  () => import("@/components/atlas/AtlasViewer").then((m) => m.AtlasViewer),
  { ssr: false, loading: () => <div className={styles.viewerLoading}>Loading atlas…</div> },
);

interface Props {
  case_: Case;
  structures: Structure[];
  rules: Record<string, Rule>;
  disorders: Record<string, Disorder>;
}

export function CaseWorkspace({ case_, structures, rules, disorders }: Props) {
  const [inspection, setInspection] = useState<{
    side: Side;
    frequency: FrequencyKey;
  } | null>(null);
  const [selectedDisorderId, setSelectedDisorderId] = useState<string | null>(null);

  // When a disorder is selected, only its structures highlight. Otherwise everything
  // this case implicates does.
  const visibleMappings = useMemo(() => {
    if (!selectedDisorderId) return case_.structure_mappings;
    const ruleIds = new Set(
      case_.derived
        .filter((d) => d.disorder_id === selectedDisorderId)
        .map((d) => d.rule_id),
    );
    return case_.structure_mappings.filter((m) => ruleIds.has(m.rule_id));
  }, [case_, selectedDisorderId]);

  const caseContext = useMemo(
    () => ({ findings: case_.derived, rules, disorders }),
    [case_.derived, rules, disorders],
  );

  return (
    <div className={styles.workspace}>
      <header className={styles.header}>
        <div>
          <Link href="/" className={styles.back}>
            ← All cases
          </Link>
          <h1 className={styles.title}>{case_.case_id}</h1>
          <p className={styles.meta}>
            {case_.anonymized_meta.age_band} &middot; {case_.anonymized_meta.sex}{" "}
            &middot; {case_.source_dataset}
          </p>
        </div>
        <div className={styles.grades}>
          <GradeChip side="right" grade={case_.measurements.right.who_grade} />
          <GradeChip side="left" grade={case_.measurements.left.who_grade} />
        </div>
      </header>

      {case_.evaluation_mode === "recorded" && (
        <p className={styles.demoMode} role="note">
          <strong>Clinic-recorded mode.</strong> Where the clinic form lacks a measurement
          (canal volume, middle ear pressure, a complete bone conduction audiogram), a finding
          may rest on an answer the clinic itself recorded instead: the tympanogram type or
          the audiologist&apos;s loss type. Each one says what it stood in for. Guesses that
          rest on nothing the clinic recorded are left out. None has been reviewed by an
          audiologist.
        </p>
      )}

      {case_.evaluation_mode === "approximate" && (
        <p className={styles.demoMode} role="note">
          <strong>Demonstration mode.</strong> Some findings on this case stand in for
          measurements the clinic form does not record (canal volume, middle ear pressure,
          3&nbsp;kHz, discharge duration). Each one says what it approximated. None has been
          reviewed by an audiologist.
        </p>
      )}

      {case_.source === "clinic" && <IdentityPanel caseId={case_.case_id} />}

      <div className={styles.columns}>
        <section className={styles.explorer}>
          <AtlasViewer
            structures={structures}
            mappings={visibleMappings}
            inspectedSide={inspection?.side ?? null}
            caseContext={caseContext}
          />
          <p className={styles.hint}>
            Pick a side to open the cutaway, then click a part to read what it does and
            what this record shows about it. Highlighted parts are the ones this
            case&rsquo;s findings involve.
          </p>
        </section>

        {/* What was derived comes before what it was derived from: the findings
            are the claim, the evidence below is the audit trail behind it. */}
        <section className={styles.findings}>
          <DerivedFindings
            case_={case_}
            rules={rules}
            disorders={disorders}
            selectedDisorderId={selectedDisorderId}
            onSelectDisorder={setSelectedDisorderId}
          />
        </section>

        <section className={styles.evidence}>
          <div className={styles.block}>
            <h2 className={styles.blockHeading}>Audiogram</h2>
            <Audiogram
              measurements={case_.measurements}
              source={case_.source}
              onInspect={setInspection}
            />
            <SummaryRow case_={case_} />
          </div>

          <div className={styles.block}>
            <h2 className={styles.blockHeading}>Tympanometry</h2>
            <TympanogramPanel measurements={case_.measurements} />
          </div>

          <div className={styles.block}>
            <h2 className={styles.blockHeading}>Otoscopy and acoustic reflex</h2>
            <OtoscopyPanel measurements={case_.measurements} />
          </div>
        </section>
      </div>
    </div>
  );
}

function SummaryRow({ case_ }: { case_: Case }) {
  return (
    <dl className={styles.summary}>
      {(["right", "left"] as Side[]).map((side) => {
        const ear = case_.measurements[side];
        return (
          <div key={side} className={styles.summaryEar} data-side={side}>
            <dt>{side === "right" ? "Right" : "Left"}</dt>
            <dd>
              <span>
                PTA4 <b>{ear.pta4_db ?? "—"}</b> dB
              </span>
              <span>
                HFA <b>{ear.high_frequency_average_db ?? "—"}</b> dB
              </span>
              <span className={styles.config}>{ear.configuration ?? "—"}</span>
              {ear.notch && <span className={styles.notch}>notch</span>}
            </dd>
          </div>
        );
      })}
    </dl>
  );
}
