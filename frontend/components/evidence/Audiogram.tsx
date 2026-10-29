"use client";

import { useId, useState } from "react";

import {
  AUDIOGRAM_FREQUENCIES,
  type EarMeasurements,
  type CaseSource,
  type FrequencyKey,
  type Side,
} from "@/lib/types";
import styles from "./Audiogram.module.css";

/**
 * Pure-SVG audiogram. Both ears on one grid, which is how an audiologist reads it.
 *
 * Conventions this follows and must not drift from:
 *  - dB HL increases downward, so a worse threshold plots lower.
 *  - Frequency is log-spaced on the x axis.
 *  - Right ear is a red circle, left ear a blue cross.
 *  - Bone conduction (clinic cases) is a red "<" for the right ear and a blue ">"
 *    for the left, joined by a dashed line. It is null on every NHANES case. Null is
 *    drawn as nothing and stated as "not measured" in the legend; it is never
 *    plotted as 0 dB. A negative threshold is a real measurement and is plotted.
 */

const DB_MIN = -10;
const DB_MAX = 120;
const DB_STEP = 10;

const PAD = { top: 26, right: 16, bottom: 34, left: 44 };
const PLOT_W = 300;
const PLOT_H = 260;
const W = PAD.left + PLOT_W + PAD.right;
const H = PAD.top + PLOT_H + PAD.bottom;

const LOG_MIN = Math.log2(500);
const LOG_MAX = Math.log2(8000);

function xFor(frequency: FrequencyKey): number {
  const t = (Math.log2(Number(frequency)) - LOG_MIN) / (LOG_MAX - LOG_MIN);
  return PAD.left + t * PLOT_W;
}

function yFor(db: number): number {
  const t = (db - DB_MIN) / (DB_MAX - DB_MIN);
  return PAD.top + t * PLOT_H;
}

interface Props {
  measurements: Record<Side, EarMeasurements>;
  /** Decides which "bone conduction not measured" reason is true. */
  source: CaseSource;
  /** Fires as the reader moves across the plot, for live structure highlighting. */
  onInspect?: (inspection: { side: Side; frequency: FrequencyKey } | null) => void;
}

export function Audiogram({ measurements, source, onInspect }: Props) {
  const titleId = useId();
  const [hover, setHover] = useState<{ side: Side; frequency: FrequencyKey } | null>(
    null,
  );

  const setInspection = (next: { side: Side; frequency: FrequencyKey } | null) => {
    setHover(next);
    onInspect?.(next);
  };

  const dbTicks: number[] = [];
  for (let db = 0; db <= DB_MAX; db += DB_STEP) dbTicks.push(db);

  const hasAir = (["right", "left"] as Side[]).some(
    (side) => measurements[side].air_conduction_db != null,
  );
  const hasBone = (["right", "left"] as Side[]).some(
    (side) => measurements[side].bone_conduction_db != null,
  );

  return (
    <figure className={styles.figure}>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className={styles.svg}
        role="img"
        aria-labelledby={titleId}
        onMouseLeave={() => setInspection(null)}
      >
        <title id={titleId}>
          Pure tone audiogram, air conduction, both ears, 500 Hz to 8 kHz
        </title>

        {/* Normal hearing band: 0 to 25 dB HL. Drawn behind everything. */}
        <rect
          x={PAD.left}
          y={yFor(0)}
          width={PLOT_W}
          height={yFor(25) - yFor(0)}
          className={styles.normalBand}
        />

        {dbTicks.map((db) => (
          <g key={db}>
            <line
              x1={PAD.left}
              x2={PAD.left + PLOT_W}
              y1={yFor(db)}
              y2={yFor(db)}
              className={db === 0 ? styles.axisLine : styles.gridLine}
            />
            <text x={PAD.left - 7} y={yFor(db) + 3.5} className={styles.tickLabel}>
              {db}
            </text>
          </g>
        ))}

        {AUDIOGRAM_FREQUENCIES.map((f) => (
          <g key={f}>
            <line
              x1={xFor(f)}
              x2={xFor(f)}
              y1={PAD.top}
              y2={PAD.top + PLOT_H}
              className={styles.gridLine}
            />
            <text
              x={xFor(f)}
              y={PAD.top + PLOT_H + 15}
              className={styles.tickLabel}
              textAnchor="middle"
            >
              {Number(f) >= 1000 ? `${Number(f) / 1000}k` : f}
            </text>
          </g>
        ))}

        <text x={PAD.left} y={14} className={styles.axisTitle}>
          dB HL
        </text>
        <text
          x={PAD.left + PLOT_W}
          y={H - 4}
          className={styles.axisTitle}
          textAnchor="end"
        >
          Frequency (Hz)
        </text>

        {(["right", "left"] as Side[]).map((side) => (
          <EarTrace
            key={side}
            side={side}
            thresholds={measurements[side].air_conduction_db}
            hover={hover}
            onInspect={setInspection}
          />
        ))}

        {(["right", "left"] as Side[]).map((side) => (
          <BoneTrace key={side} side={side} thresholds={measurements[side].bone_conduction_db} />
        ))}
      </svg>

      <figcaption className={styles.legend}>
        <span className={styles.legendItem} data-side="right">
          <svg width="14" height="14" aria-hidden="true">
            <circle cx="7" cy="7" r="4.5" className={styles.markerRight} />
          </svg>
          Right, air
        </span>
        <span className={styles.legendItem} data-side="left">
          <svg width="14" height="14" aria-hidden="true">
            <path d="M3.5 3.5 L10.5 10.5 M10.5 3.5 L3.5 10.5" className={styles.markerLeft} />
          </svg>
          Left, air
        </span>
        {hasBone && (
          <>
            <span className={styles.legendItem} data-side="right">
              <svg width="14" height="14" aria-hidden="true">
                <path d="M9.5 3 L4.5 7 L9.5 11" className={styles.markerRight} />
              </svg>
              Right, bone
            </span>
            <span className={styles.legendItem} data-side="left">
              <svg width="14" height="14" aria-hidden="true">
                <path d="M4.5 3 L9.5 7 L4.5 11" className={styles.markerLeft} />
              </svg>
              Left, bone
            </span>
          </>
        )}
        {!hasBone && (
          <span className={styles.notMeasured}>
            {!hasAir
              ? "No pure-tone audiogram was recorded for this case."
              : source === "nhanes"
                ? "Bone conduction not measured — NHANES has no bone conduction in any cycle, so the air–bone gap cannot be computed on this tier."
                : "Bone conduction was not recorded for this case, so the air–bone gap cannot be computed."}
          </span>
        )}
      </figcaption>
    </figure>
  );
}

function EarTrace({
  side,
  thresholds,
  hover,
  onInspect,
}: {
  side: Side;
  thresholds: EarMeasurements["air_conduction_db"];
  hover: { side: Side; frequency: FrequencyKey } | null;
  onInspect: (next: { side: Side; frequency: FrequencyKey } | null) => void;
}) {
  if (!thresholds) return null;

  // Only frequencies actually present are plotted; a gap in the exam stays a gap.
  const points = AUDIOGRAM_FREQUENCIES.filter(
    (f) => typeof thresholds[f] === "number",
  ).map((f) => ({ frequency: f, db: thresholds[f] as number }));

  if (points.length === 0) return null;

  const path = points
    .map((p, i) => `${i === 0 ? "M" : "L"}${xFor(p.frequency)} ${yFor(p.db)}`)
    .join(" ");

  return (
    <g className={styles.trace} data-side={side}>
      <path d={path} className={styles.traceLine} />
      {points.map((p) => {
        const x = xFor(p.frequency);
        const y = yFor(p.db);
        const active = hover?.side === side && hover.frequency === p.frequency;
        return (
          <g
            key={p.frequency}
            onMouseEnter={() => onInspect({ side, frequency: p.frequency })}
            className={styles.point}
            data-active={active || undefined}
          >
            {/* Generous invisible hit area: the markers themselves are ~9px. */}
            <circle cx={x} cy={y} r={11} className={styles.hitArea} />
            {side === "right" ? (
              <circle cx={x} cy={y} r={4.5} className={styles.markerRight} />
            ) : (
              <path
                d={`M${x - 4} ${y - 4} L${x + 4} ${y + 4} M${x + 4} ${y - 4} L${x - 4} ${y + 4}`}
                className={styles.markerLeft}
              />
            )}
            {active && (
              <text x={x} y={y - 11} className={styles.pointLabel} textAnchor="middle">
                {p.db} dB
              </text>
            )}
          </g>
        );
      })}
    </g>
  );
}

/** Bone conduction for one ear. Markers sit a few pixels outside the air marker, as on
 * a paper audiogram, so a small air-bone gap does not hide one under the other. */
function BoneTrace({
  side,
  thresholds,
}: {
  side: Side;
  thresholds: EarMeasurements["bone_conduction_db"];
}) {
  if (!thresholds) return null;

  const points = AUDIOGRAM_FREQUENCIES.filter(
    (f) => typeof thresholds[f] === "number",
  ).map((f) => ({ frequency: f, db: thresholds[f] as number }));
  if (points.length === 0) return null;

  const shift = side === "right" ? -4 : 4;
  const path = points
    .map((p, i) => `${i === 0 ? "M" : "L"}${xFor(p.frequency) + shift} ${yFor(p.db)}`)
    .join(" ");

  return (
    <g className={styles.trace} data-side={side}>
      <path d={path} className={`${styles.traceLine} ${styles.boneLine}`} />
      {points.map((p) => {
        const x = xFor(p.frequency) + shift;
        const y = yFor(p.db);
        return side === "right" ? (
          <path
            key={p.frequency}
            d={`M${x + 3} ${y - 4} L${x - 3} ${y} L${x + 3} ${y + 4}`}
            className={styles.markerRight}
          />
        ) : (
          <path
            key={p.frequency}
            d={`M${x - 3} ${y - 4} L${x + 3} ${y} L${x - 3} ${y + 4}`}
            className={styles.markerLeft}
          />
        );
      })}
    </g>
  );
}
