import type { DerivedFinding, Rule, Side, Structure } from "./types";

/**
 * Plain-language wording for what a finding rests on, for a doctor reading the case.
 *
 * Everything here restates values already in the case file (`fired_on`); nothing is
 * inferred. The headline depends on which path the rule took, because the same rule can
 * fire on a measurement or on an answer the clinic recorded, and a doctor needs to know
 * which. The raw `fired_on` stays one click away under "Technical details".
 */

/** Jerger tympanogram types, as the tympanometry panel explains them. */
export const TYMPANOGRAM_TYPE_MEANING: Record<string, string> = {
  A: "normal middle ear pressure and mobility",
  As: "shallow peak: reduced mobility, stiff system",
  Ad: "deep peak: hypermobile system",
  B: "flat, no identifiable peak",
  C: "peak at significantly negative pressure",
};

export const REGION_LABEL: Record<string, string> = {
  outer: "Outer ear",
  middle: "Middle ear",
  inner: "Inner ear",
  skeletal: "Skull",
  surface: "Head surface",
};

export function sideLabel(side: Side | "none"): string | null {
  if (side === "right") return "Right side";
  if (side === "left") return "Left side";
  return null;
}

/** "Middle ear · Right side". */
export function structureContext(structure: Structure): string {
  return [REGION_LABEL[structure.region] ?? structure.region, sideLabel(structure.side)]
    .filter(Boolean)
    .join(" · ");
}

/** Parts the 3D model cannot draw, named the way a clinician would. */
const UNDRAWN_PART: Record<string, string> = {
  "external-acoustic-meatus": "the ear canal",
  "tympanic-cavity": "the middle ear space",
  "stapes-base": "the base (footplate) of the stapes",
};

export function undrawnPartName(structureId: string): string {
  const part = structureId.replace(/^ear-[lr]-/, "");
  return UNDRAWN_PART[part] ?? part.replaceAll("-", " ");
}

export const ROLE_LABEL = {
  primary: "Affected",
  secondary: "Possibly affected",
} as const;

export interface Fact {
  label: string;
  value: string;
}

export interface FindingSummary {
  /** One sentence: what in this record made the rule fire. */
  headline: string;
  /** The individual values behind it, labelled in words. */
  facts: Fact[];
  /** What a clinic answer stood in for, when the finding did not rest on a measurement. */
  standIn: string | null;
}

export function summariseFinding(finding: DerivedFinding, rule?: Rule): FindingSummary {
  const f = finding.fired_on;
  const path = typeof f.path === "string" ? f.path : null;
  return {
    headline: headlineFor(finding.rule_id, path, f) ?? rule?.ui_label ?? finding.rule_id,
    facts: factsFrom(f),
    standIn: typeof f.approximation === "string" ? f.approximation : null,
  };
}

function headlineFor(
  ruleId: string,
  path: string | null,
  f: Record<string, unknown>,
): string | null {
  switch (ruleId) {
    case "R01-cerumen-impaction":
      return "Otoscopy recorded impacted ear wax in this ear.";

    case "R02-ome":
      if (path === "clinic-type-b-intact-drum") {
        return (
          "The clinic recorded a flat (type B) tympanogram, and otoscopy saw no " +
          "perforation of the eardrum. The canal volume is not on the clinic form."
        );
      }
      return (
        "Flat (type B) tympanogram with an ear canal volume in the normal range and no " +
        "perforation seen."
      );

    case "R03-tm-perforation":
      if (path === "clinic-tympanogram-code") {
        return "The clinic's tympanogram form for this ear is marked “perforation”.";
      }
      if (path === "otoscopic") return "Otoscopy recorded a possible perforation of the eardrum.";
      return (
        "Flat (type B) tympanogram with an ear canal volume above the normal range, which " +
        "points to an opening in the eardrum."
      );

    case "R04-etd":
      if (path === "clinic-type-c-label") {
        return (
          "The clinic recorded a type C tympanogram (peak at negative pressure). The " +
          "pressure value itself is not on the clinic form."
        );
      }
      return typeof f.middle_ear_pressure === "number"
        ? `Type C tympanogram with a middle ear pressure of ${signed(f.middle_ear_pressure)} daPa.`
        : "Type C tympanogram with negative middle ear pressure.";

    case "R05-aom":
      return "Otoscopy recorded a red or bulging eardrum, and the patient reported pain in this ear.";

    case "R06-otitis-externa":
      return "Otoscopy recorded an inflamed ear canal, and the patient reported pain in this ear.";

    case "R08-csom":
      return "Otoscopy saw a perforation, and the history records a discharging ear.";

    case "R09-nihl":
      return "The audiogram shows a noise notch, and the history records noise exposure.";

    case "R10-arhl":
      return (
        `Age ${String(f.age_band ?? "not recorded")}, a sloping loss that is similar in both ` +
        "ears, a normal (type A) tympanogram and no noise notch."
      );

    case "R11-otosclerosis":
      return (
        "An air-bone gap, a dip in bone conduction at 2 kHz, a type " +
        `${String(f.tympanogram_type ?? "A")} tympanogram and absent acoustic reflexes.`
      );

    case "R12-conductive":
    case "R12-sensorineural":
    case "R12-mixed":
      return lossTypeHeadline(path, f);

    case "R13-loss-type-surrogate":
      return surrogateHeadline(f);

    default:
      return null;
  }
}

function lossTypeHeadline(path: string | null, f: Record<string, unknown>): string {
  const outcome = String(f.outcome ?? "");
  if (path === "clinic-recorded") {
    return (
      `The clinic's audiologist recorded this ear's hearing loss as ${outcome}. Bone ` +
      "conduction was not complete enough to work it out here."
    );
  }
  const gapCount = typeof f.significant_gap_frequencies === "number" ? f.significant_gap_frequencies : null;
  const bone = typeof f.bone_conduction_mean_db === "number" ? `${f.bone_conduction_mean_db} dB HL` : null;
  const gap = gapCount == null ? "an air-bone gap" : `an air-bone gap at ${gapCount} of 4 frequencies`;
  switch (outcome) {
    case "conductive":
      return `Worked out from the audiogram: ${gap}, with bone conduction in the normal range${bone ? ` (average ${bone})` : ""}.`;
    case "sensorineural":
      return `Worked out from the audiogram: raised bone conduction${bone ? ` (average ${bone})` : ""} with no significant air-bone gap.`;
    case "mixed":
      return `Worked out from the audiogram: ${gap}, and bone conduction is also raised${bone ? ` (average ${bone})` : ""}.`;
    default:
      return "Worked out from the audiogram.";
  }
}

function surrogateHeadline(f: Record<string, unknown>): string {
  const mechanics =
    `a type ${String(f.tympanogram_type ?? "?")} tympanogram and ` +
    `${String(f.acoustic_reflex ?? "unknown")} acoustic reflex`;
  switch (f.outcome) {
    case "middle-ear-involvement-likely":
      return `Reduced hearing with ${mechanics}, which points to the middle ear.`;
    case "middle-ear-involvement-unlikely":
      return `Reduced hearing with ${mechanics}, which points away from the middle ear.`;
    default:
      return `Reduced hearing with ${mechanics}; these do not settle where the loss is.`;
  }
}

// --- facts ----------------------------------------------------------------------------

/** Keys the headline or the stand-in line already says in words. */
const NOT_A_FACT = new Set(["path", "approximation", "outcome"]);

type Formatter = (value: unknown, all: Record<string, unknown>) => string | null;

const yesNo: Formatter = (v) => (v === true ? "Yes" : v === false ? "No" : "Not recorded");
const db: Formatter = (v) => (typeof v === "number" ? `${v} dB HL` : "Not measured");

const FACTS: Record<string, { label: string; format: Formatter }> = {
  tympanogram_type: {
    label: "Tympanogram type",
    format: (v) =>
      typeof v === "string"
        ? `Type ${v}${TYMPANOGRAM_TYPE_MEANING[v] ? ` (${TYMPANOGRAM_TYPE_MEANING[v]})` : ""}`
        : "Not classified",
  },
  middle_ear_pressure: {
    label: "Middle ear pressure",
    format: (v) => (typeof v === "number" ? `${signed(v)} daPa` : "Not on the clinic form"),
  },
  ear_canal_volume: {
    label: "Ear canal volume",
    format: (v) => (typeof v === "number" ? `${v} cm³` : "Not measured"),
  },
  ear_canal_volume_normal_range: {
    label: "Normal range used",
    format: (v) => (Array.isArray(v) && v.length === 2 ? `${v[0]} to ${v[1]} cm³` : null),
  },
  ear_canal_volume_upper_bound: {
    label: "Top of the normal range",
    format: (v) => (typeof v === "number" ? `${v} cm³` : null),
  },
  tympanogram_coded_perforation: { label: "Tympanogram form marked “perforation”", format: yesNo },
  otoscopy_perforation: {
    label: "Perforation seen on otoscopy",
    format: (v) => (v === true ? "Yes" : v === false ? "None seen" : "Not recorded"),
  },
  otoscopy_dullness: { label: "Dull eardrum on otoscopy", format: yesNo },
  history_glue_ear: { label: "History of glue ear", format: yesNo },
  abnormality_code: {
    label: "Otoscopy abnormality code",
    format: (v) => (v == null ? null : String(v)),
  },
  otoscopy_bulging: { label: "Red or bulging eardrum", format: yesNo },
  otoscopy_inflammation: { label: "Inflamed ear canal", format: yesNo },
  otoscopy_impacted_cerumen: { label: "Impacted ear wax", format: yesNo },
  otoscopy_excessive_cerumen: { label: "Excess ear wax", format: yesNo },
  symptom_otalgia: { label: "Ear pain on this side", format: yesNo },
  recent_onset: {
    label: "Recent onset",
    format: (v) => (v === "not recorded per ear" ? "Not recorded for each ear" : v == null ? null : String(v)),
  },
  age_band: { label: "Age band", format: (v) => (v == null ? "Not recorded" : String(v)) },
  outside_guideline_age_range: {
    label: "Outside the guideline's age range (6 months to 12 years)",
    format: (v) => (v === true ? "Yes" : v === false ? "No" : "Age not recorded"),
  },
  history_chronic_infection: { label: "History of a discharging ear", format: yesNo },
  pta4_db: { label: "Average hearing level (PTA4: 0.5, 1, 2, 4 kHz)", format: db },
  bone_conduction_mean_db: { label: "Average bone conduction (0.5 to 4 kHz)", format: db },
  air_bone_gap_db: { label: "Air-bone gap", format: (v) => byFrequency(v, "dB") },
  significant_gap_frequencies: {
    label: "Frequencies with a significant gap",
    format: (v) => (typeof v === "number" ? `${v} of 4` : null),
  },
  clinic_recorded_loss_type: {
    label: "Loss type the clinic recorded",
    format: (v) => (typeof v === "string" ? v : "Not recorded"),
  },
  agrees_with_clinic_record: {
    label: "Agrees with the clinic's record",
    format: (v) => (v === true ? "Yes" : v === false ? "No, they differ" : null),
  },
  notch: { label: "Noise notch on the audiogram", format: yesNo },
  history_noise_exposure: { label: "History of noise exposure", format: yesNo },
  noise_exposure_items: {
    label: "Noise exposure recorded",
    format: (v) =>
      Array.isArray(v) && v.length > 0 ? v.map((item) => String(item).replaceAll("_", " ")).join(", ") : null,
  },
  air_conduction_db: { label: "Air conduction thresholds", format: (v) => byFrequency(v, "dB HL") },
  high_frequency_average_db: { label: "High-frequency average", format: db },
  criteria_applied_outside_intended_setting: {
    label: "Criteria used outside their intended setting",
    format: (v) => (v === true ? "Yes: they were written for medicolegal assessment" : null),
  },
  configuration: {
    label: "Audiogram shape",
    format: (v) => (v == null ? "Not classified" : String(v)),
  },
  interaural_pta4_difference_db: {
    label: "Difference between the ears (PTA4)",
    format: (v) => (typeof v === "number" ? `${v} dB` : null),
  },
  bone_conduction_dip_at_2k: { label: "Bone conduction dip at 2 kHz", format: yesNo },
  acoustic_reflex: {
    label: "Acoustic reflex",
    format: (v) => (v == null ? "Not tested" : capitalise(String(v))),
  },
};

export function factsFrom(firedOn: Record<string, unknown>): Fact[] {
  const facts: Fact[] = [];
  for (const [key, value] of Object.entries(firedOn)) {
    if (NOT_A_FACT.has(key)) continue;
    const known = FACTS[key];
    if (!known) {
      facts.push({ label: capitalise(key.replaceAll("_", " ")), value: rawValue(value) });
      continue;
    }
    const formatted = known.format(value, firedOn);
    if (formatted !== null) facts.push({ label: known.label, value: formatted });
  }
  return facts;
}

/** The raw value as the case file holds it, for "Technical details". */
export function rawValue(value: unknown): string {
  if (value == null) return "not measured";
  if (Array.isArray(value)) return `[${value.map(rawValue).join(", ")}]`;
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

function byFrequency(value: unknown, unit: string): string | null {
  if (!value || typeof value !== "object") return null;
  const parts = Object.entries(value as Record<string, unknown>)
    .filter(([, v]) => typeof v === "number")
    .sort(([a], [b]) => Number(a) - Number(b))
    .map(([hz, v]) => `${frequency(hz)} ${v}`);
  return parts.length ? `${parts.join(" · ")} ${unit}` : null;
}

function frequency(hz: string): string {
  const n = Number(hz);
  return n >= 1000 ? `${n / 1000} kHz` : `${n} Hz`;
}

/** A typographic minus, so "-150" does not read as a dash. */
function signed(n: number): string {
  return n < 0 ? `−${Math.abs(n)}` : String(n);
}

function capitalise(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}
