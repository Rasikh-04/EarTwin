import type { EarMeasurements, Side } from "@/lib/types";
import { Provenance } from "./Provenance";
import styles from "./OtoscopyPanel.module.css";

/**
 * Otoscopy and acoustic reflex for both ears.
 *
 * NHANES otoscopy is a screening exam. It records cerumen, a collapsing canal, a
 * possible perforation and an unspecified "other abnormality" — and nothing about
 * bulging, retraction, dullness, inflammation, fungi or discharge. Findings absent
 * from the exam are shown as "not assessed", distinct from a recorded negative,
 * because that difference is what drives INSUFFICIENT_INPUT on several rules.
 */

const SCREENED: { key: keyof EarMeasurements["otoscopy"]; label: string }[] = [
  { key: "impacted_cerumen", label: "Impacted cerumen" },
  { key: "excessive_cerumen", label: "Excessive cerumen" },
  { key: "possible_perforation", label: "Possible perforation" },
  { key: "collapsing_canal", label: "Collapsing canal" },
  { key: "other_abnormality", label: "Other abnormality" },
];

/** Clinic-tier only. Listed so their absence is visible rather than implied. */
const NOT_IN_SCREENING = ["Bulging", "Retraction", "Inflammation", "Fungi", "Discharge"];

/**
 * The clinic form records the drum state as one choice (normal, dullness, red or
 * bulging, perforation, not seen) plus canal inflammation and otorrhoea ticks. It
 * has no cerumen, retraction or fungal field, so those are named as not recorded
 * rather than shown as negatives.
 */
const CLINIC: { key: keyof EarMeasurements["otoscopy"]; label: string }[] = [
  { key: "normal", label: "Normal drum" },
  { key: "possible_perforation", label: "Perforation" },
  { key: "bulging", label: "Red / bulging" },
  { key: "other_abnormality", label: "Other drum finding" },
  { key: "inflammation", label: "Canal inflammation" },
  { key: "discharge", label: "Discharge" },
];
const NOT_ON_CLINIC_FORM = ["Cerumen", "Retraction", "Fungi"];

export function OtoscopyPanel({
  measurements,
}: {
  measurements: Record<Side, EarMeasurements>;
}) {
  return (
    <div className={styles.pair}>
      {(["right", "left"] as Side[]).map((side) => {
        const { otoscopy, acoustic_reflex: reflex } = measurements[side];
        const isClinicForm = "bulging" in otoscopy;
        const findings = isClinicForm ? CLINIC : SCREENED;
        const notRecorded = isClinicForm ? NOT_ON_CLINIC_FORM : NOT_IN_SCREENING;
        return (
          <section key={side} className={styles.ear} data-side={side}>
            <header className={styles.head}>
              <span className={styles.side}>{side === "right" ? "Right" : "Left"}</span>
              {!otoscopy.performed && (
                <span className={styles.absent}>
                  {isClinicForm ? "drum not seen" : "exam not performed"}
                </span>
              )}
            </header>

            {otoscopy.performed && (
              <ul className={styles.findings}>
                {findings.map(({ key, label }) => {
                  const value = otoscopy[key] as boolean | null;
                  return (
                    <li key={key} className={styles.finding} data-state={stateOf(value)}>
                      <span className={styles.mark} aria-hidden="true">
                        {value === true ? "●" : value === false ? "○" : "?"}
                      </span>
                      <span>{label}</span>
                      {isClinicForm &&
                        key === "other_abnormality" &&
                        value === true &&
                        typeof otoscopy.abnormality_code === "string" && (
                          <em className={styles.tail}>{otoscopy.abnormality_code}</em>
                        )}
                      {value == null && <em className={styles.tail}>not assessed</em>}
                    </li>
                  );
                })}
              </ul>
            )}

            <div className={styles.reflex}>
              <span className={styles.reflexLabel}>Acoustic reflex</span>
              {/* A null block means the test was never run on this ear. That is not
                  the same as a tested-and-absent reflex, and the two must not
                  collapse into one label — an absent reflex is a finding. */}
              <span
                className={styles.reflexValue}
                data-state={reflex ? stateOf(reflex.detected) : "unknown"}
              >
                {!reflex
                  ? "not tested"
                  : reflex.detected == null
                    ? "not measured"
                    : reflex.detected
                      ? "detected"
                      : "absent"}
                {reflex &&
                  typeof reflex.levels_detected === "number" &&
                  typeof reflex.levels_tested === "number" && (
                    <span className={styles.levels}>
                      {reflex.levels_detected}/{reflex.levels_tested} levels
                    </span>
                  )}
              </span>
            </div>

            <p className={styles.notScreened}>
              {isClinicForm ? "Not on the clinic form" : "Not in this exam"}:{" "}
              {notRecorded.join(", ").toLowerCase()}.
            </p>

            <Provenance text={otoscopy.provenance} />
            <Provenance text={reflex?.provenance} />
          </section>
        );
      })}
    </div>
  );
}

function stateOf(value: boolean | null | undefined): "positive" | "negative" | "unknown" {
  if (value === true) return "positive";
  if (value === false) return "negative";
  return "unknown";
}
