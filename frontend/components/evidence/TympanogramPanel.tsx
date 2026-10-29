import type { EarMeasurements, Side, Tympanogram } from "@/lib/types";
import { Provenance } from "./Provenance";
import styles from "./TympanogramPanel.module.css";

/**
 * Tympanometry, as values rather than as a curve.
 *
 * The case files carry the classified type plus the four summary numbers, which is
 * what the source exam reports. They do not carry the pressure/admittance sweep, so
 * no trace is drawn — reconstructing a plausible-looking curve from a peak and a
 * compliance would be inventing data (golden rule 1, docs/ARCHITECTURE.md).
 */

const TYPE_MEANING: Record<string, string> = {
  A: "normal middle ear pressure and mobility",
  As: "shallow peak: reduced mobility, stiff system",
  Ad: "deep peak: hypermobile system",
  B: "flat, no identifiable peak",
  C: "peak at significantly negative pressure",
};

export function TympanogramPanel({
  measurements,
}: {
  measurements: Record<Side, EarMeasurements>;
}) {
  return (
    <div className={styles.pair}>
      {(["right", "left"] as Side[]).map((side) => (
        <EarTympanogram key={side} side={side} tympanogram={measurements[side].tympanogram} />
      ))}
    </div>
  );
}

function EarTympanogram({
  side,
  tympanogram,
}: {
  side: Side;
  tympanogram: Tympanogram | null;
}) {
  if (!tympanogram) {
    // A null block means tympanometry was never run on this ear. That is not a
    // type that could not be classified, and it must not read as a normal result.
    return (
      <section className={styles.ear} data-side={side}>
        <header className={styles.head}>
          <span className={styles.side}>{side === "right" ? "Right" : "Left"}</span>
          <span className={styles.type}>not tested</span>
        </header>
      </section>
    );
  }
  const meaning = tympanogram.type ? TYPE_MEANING[tympanogram.type] : null;

  return (
    <section className={styles.ear} data-side={side}>
      <header className={styles.head}>
        <span className={styles.side}>{side === "right" ? "Right" : "Left"}</span>
        <span className={styles.type}>
          {tympanogram.type ? `Type ${tympanogram.type}` : "not classified"}
        </span>
      </header>

      {meaning && <p className={styles.meaning}>{meaning}</p>}

      <dl className={styles.values}>
        <Value label="Peak pressure" value={tympanogram.peak_pressure_dapa} units="daPa" />
        <Value label="Canal volume" value={tympanogram.canal_volume_cm3} units="cm³" />
        <Value label="Static compliance" value={tympanogram.compliance_mmho} units="mmho" />
        <Value label="Width" value={tympanogram.width_dapa} units="daPa" />
      </dl>

      <Provenance text={tympanogram.provenance} />
    </section>
  );
}

/** Null renders as "not measured". It never renders as a zero or an em dash alone. */
function Value({
  label,
  value,
  units,
}: {
  label: string;
  value: number | null;
  units: string;
}) {
  return (
    <div className={styles.value}>
      <dt>{label}</dt>
      <dd>
        {value == null ? (
          <span className={styles.absent}>not measured</span>
        ) : (
          <>
            <span className={styles.number}>{value}</span>
            <span className={styles.units}>{units}</span>
          </>
        )}
      </dd>
    </div>
  );
}
