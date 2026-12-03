/**
 * TypeScript mirror of the shapes in /contract/schema. This file is the frontend's
 * half of the contract in docs/DATA_CONTRACT.md. Changing a shape here without
 * changing the schema is a contract violation; see golden rule 3 in
 * docs/ARCHITECTURE.md.
 *
 * The literal string "NEEDS_SOURCE" is a real value in this data, not a placeholder
 * to clean up. It means no citation exists yet, and the UI must render it as a
 * visible pending marker rather than as blank or as invented text.
 */

export const NEEDS_SOURCE = "NEEDS_SOURCE" as const;

export type Side = "left" | "right";
export type StructureSide = Side | "none";
export type ReviewStatus = "pending" | "reviewed";
export type Tier = "public" | "clinic";
export type CaseSource = "nhanes" | "clinic";
export type Confidence = "high" | "moderate" | "low";
export type Role = "primary" | "secondary";
export type EvidenceType = "derived_rule" | "otoscopy" | "measurement";

/** A description that is either cited prose or the pending marker. */
export type SourcedText = string | typeof NEEDS_SOURCE;

export function isPending(text: SourcedText | null | undefined): boolean {
  return text === NEEDS_SOURCE || text == null || text === "";
}

// --- structures.json ---------------------------------------------------------

export interface Structure {
  structure_id: string;
  name: string;
  atlas_source: string;
  side: StructureSide;
  region: string;
  mesh_ref: string;
  mesh_status: "verified" | "unverified" | "absent";
  parent_structure_id: string | null;
  normal_function_description: SourcedText;
  description_source: string | null;
  review_status: ReviewStatus;
}

// --- disorders.json ----------------------------------------------------------

export interface AffectedStructure {
  structure_id: string;
  role: Role;
  /** A PMID/DOI string, or NEEDS_SOURCE while the anatomical claim is uncited. */
  source: SourcedText;
  note: string;
  substituted_for?: string;
}

export interface Disorder {
  disorder_id: string;
  name: string;
  category: string;
  evidence_renderer: EvidenceRenderer[];
  description: SourcedText;
  description_source: string | null;
  affected_structures: AffectedStructure[];
  derived_by_rules: string[];
  case_ids: string[];
  cases: unknown[];
  review_status: ReviewStatus;
}

export type EvidenceRenderer =
  | "audiogram"
  | "tympanogram"
  | "acoustic-reflex"
  | "otoscopy-findings";

// --- rules.json --------------------------------------------------------------

export interface Rule {
  rule_id: string;
  disorder_id: string;
  sources: CaseSource[];
  required_inputs: string[];
  logic: string;
  confidence: Confidence;
  /** Carries NEEDS_SOURCE for rules that are blocked from shipping. */
  citations: string[];
  caveat: string;
  ui_label: string;
  review_status: ReviewStatus;
}

export function isRuleBlocked(rule: Rule): boolean {
  return rule.citations.length === 0 || rule.citations.includes(NEEDS_SOURCE);
}

// --- thresholds.json ---------------------------------------------------------

export interface Threshold {
  threshold: string;
  value: number | null;
  units: string;
  basis: "cited" | "data" | "provisional";
  source: string;
  review: string;
  note?: string;
}

// --- cases -------------------------------------------------------------------

/** Audiometric frequencies in Hz, as string keys because they come from JSON. */
export type FrequencyKey = "500" | "1000" | "2000" | "3000" | "4000" | "6000" | "8000";

export const AUDIOGRAM_FREQUENCIES: FrequencyKey[] = [
  "500",
  "1000",
  "2000",
  "3000",
  "4000",
  "6000",
  "8000",
];

export type WhoGrade =
  | "normal"
  | "mild"
  | "moderate"
  | "moderately-severe"
  | "severe"
  | "profound";

export interface Tympanogram {
  type: "A" | "As" | "Ad" | "B" | "C" | null;
  peak_pressure_dapa: number | null;
  canal_volume_cm3: number | null;
  width_dapa: number | null;
  compliance_mmho: number | null;
  provenance: string;
}

export interface AcousticReflex {
  detected: boolean | null;
  levels_tested?: number | null;
  levels_detected?: number | null;
  provenance: string;
}

export interface Otoscopy {
  performed: boolean;
  excessive_cerumen: boolean | null;
  impacted_cerumen: boolean | null;
  collapsing_canal: boolean | null;
  other_abnormality: boolean | null;
  abnormality_code: string | number | null;
  possible_perforation: boolean | null;
  normal: boolean | null;
  /** Clinic form only. Absent on NHANES cases, which is how the panel tells them apart. */
  bulging?: boolean | null;
  inflammation?: boolean | null;
  discharge?: boolean | null;
  provenance: string;
}

export interface EarMeasurements {
  /** Partial: a frequency the exam did not test is absent, and is not plotted. */
  air_conduction_db: Partial<Record<FrequencyKey, number>> | null;
  /** Always null on NHANES cases. Null means not measured, never zero. */
  bone_conduction_db: Partial<Record<FrequencyKey, number>> | null;
  air_bone_gap_db: number | null;
  pta4_db: number | null;
  high_frequency_average_db: number | null;
  who_grade: WhoGrade | null;
  configuration: string | null;
  notch: boolean | null;
  /** Null when tympanometry was not done on this ear, distinct from a type that could
   *  not be classified, which is `{ type: null }`. */
  tympanogram: Tympanogram | null;
  /** Null when reflex testing was not done at all on this ear, distinct from a
   *  tested-and-absent reflex, which is `{ detected: false }`. */
  acoustic_reflex: AcousticReflex | null;
  otoscopy: Otoscopy;
}

export interface ThresholdUsed {
  threshold: string;
  value: number | null;
  units: string;
  basis: string;
  source: string;
  review: string;
}

export interface DerivedFinding {
  rule_id: string;
  disorder_id: string;
  side: Side;
  confidence: Confidence;
  /** The actual values the rule matched on, so a reviewer can check it. */
  fired_on: Record<string, unknown>;
  thresholds_used?: ThresholdUsed[];
  provenance: string;
}

export interface InsufficientInput {
  rule_id: string;
  side?: Side;
  missing: string[];
}

export interface StructureMapping {
  structure_id: string;
  role: Role;
  evidence_type: EvidenceType;
  rule_id: string;
  provenance: string;
  notes: string;
  substituted_for?: string;
}

export interface Case {
  case_id: string;
  source_dataset: string;
  source: CaseSource;
  tier: Tier;
  anonymized_meta: {
    age_band: string;
    sex: string;
  };
  measurements: Record<Side, EarMeasurements>;
  derived: DerivedFinding[];
  insufficient_input: InsufficientInput[];
  structure_mappings: StructureMapping[];
  /** Clinic cases only. "recorded" means stand-ins built on the clinic's own recorded
   *  answers ran; "approximate" adds inferred stand-ins. See backend/derive/rule_engine.py.
   *  Absent on cases built before the field existed. */
  evaluation_mode?: "strict" | "recorded" | "approximate";
  review_status: ReviewStatus;
}

/** One row of /data/cases/index.json. Enough to list cases without fetching each. */
export interface CaseSummary {
  case_id: string;
  source: CaseSource;
  tier: Tier;
  age_band: string;
  sex: string;
  disorder_ids: string[];
  who_grade: Record<Side, WhoGrade | null>;
  review_status: ReviewStatus;
}

// --- atlas manifest ----------------------------------------------------------

export interface AtlasNode {
  structure_id: string;
  triangles: number;
  vertices: number;
  source: string;
  object: string;
  patches?: string[];
}

export interface AtlasLayer {
  file: string;
  bytes: number;
  nodes: AtlasNode[];
}

export type LayerName =
  | "head-shell"
  | "temporal-bone"
  | "ear-outer"
  | "ear-middle"
  | "ear-inner";

export interface AtlasManifest {
  atlas_source: string;
  source_files: Record<string, string>;
  frame: {
    units: string;
    axes: string;
    scale_from_source: number;
    rotation: string;
    origin: string;
    origin_in_source_metres: [number, number, number];
  };
  total_triangles: number;
  triangle_budget: number;
  layers: Record<LayerName, AtlasLayer>;
}

// --- identity (never in git, only ever the response of the auth'd route) ------

export interface Identity {
  case_id: string;
  full_name: string;
  date_of_birth: string;
  sex: string;
  address: string;
  city: string;
  province: string;
  facility: string;
  telephoneno: string;
  mobileno: string;
  mother_name: string;
  father_name: string;
  presenting_complaint: string;
  comment: string;
}
