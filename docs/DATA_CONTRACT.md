# Data contract

The single interface between preprocessing and frontend. Everything the Python side emits and everything the Next.js side consumes is defined here. It lives in `/contract` as JSON Schema plus example fixtures, and it lands before either half builds, so both can work in parallel against fixtures.

Same principle as BrainTwin's contract, with three additions that the ear needs: a rule catalog, because disorders here are derived rather than dataset-given; a per-ear measurement block, because everything in audiology is sided; and a tier field, because EarTwin has two audiences.

## What the frontend reads

```
/public/data/structures.json          the anatomical catalog
/public/data/disorders.json           the disorder catalog
/public/data/rules.json               the derivation rule catalog
/public/data/cases/index.json         case list with enough to render a picker
/public/data/cases/<case_id>.json     one file per case
/public/assets/atlas/*.glb            the meshes
```

Plus one authenticated endpoint, which is not a file:

```
GET /api/identity/<case_id>           clinic tier only, session required
```

## Asset naming

Deterministic, so the two sides never coordinate on a URL. Lowercase, hyphen separated.

```
/public/assets/atlas/head-shell.glb
/public/assets/atlas/temporal-bone.glb
/public/assets/atlas/ear-outer.glb
/public/assets/atlas/ear-middle.glb
/public/assets/atlas/ear-inner.glb
```

Each glb contains both sides. Node names carry the side, so there is no separate left and right file.

## Identifier formats

**`structure_id`** is `ear-<side>-<slug>`, `bone-<side>-<slug>`, or `head-<slug>` for side-neutral structures. Side is `l` or `r`. Examples: `ear-r-tympanic-membrane`, `ear-l-stapes-base`, `bone-r-temporal`, `head-skin`.

**`case_id`** is `<source>-<n>`. NHANES cases use the published NHANES respondent sequence number: `nhanes-93703`. Clinic cases use an opaque counter assigned in preprocessing: `efp-001`. The clinic counter is not derived from any real identifier, not from a row ID, and not from a name hash.

Using the NHANES `SEQN` is deliberate. It is already public, NCHS publishes it in the public-use files, it is not a real-world identifier, and keeping it means anyone can verify a case against the source data. The clinic side gets the opposite treatment because its source rows are identified.

**`rule_id`** is `R<nn>-<slug>`, matching `DISORDER_RULES.md`. Example: `R02-ome`.

## Structure shape

The mesh and this catalog are joined on `structure_id`, which must equal the node name inside the glb.

```json
{
  "structure_id": "ear-r-tympanic-membrane",
  "name": "Right tympanic membrane",
  "atlas_source": "z-anatomy",
  "side": "right",
  "region": "middle",
  "mesh_ref": "/assets/atlas/ear-middle.glb",
  "parent_structure_id": null,
  "normal_function_description": "NEEDS_SOURCE",
  "description_source": null,
  "review_status": "pending"
}
```

Rules:

- `atlas_source` is `z-anatomy` for everything in this POC. The field exists so a second source can be added without a shape change.
- `side` is `left`, `right` or `none`.
- `region` is `outer`, `middle`, `inner`, `skeletal` or `surface`. This drives layer toggling in the explorer.
- `parent_structure_id` expresses containment, for example `ear-r-stapes-base` under `ear-r-stapes`. It lets the UI roll a highlight up to the parent when the child is too small to see. Null for top-level structures.
- `normal_function_description` stays as the literal string `NEEDS_SOURCE` until a cited description is added, at which point `description_source` must be filled. The frontend renders a `NEEDS_SOURCE` description as a visible pending placeholder, never as blank and never with invented text.

## Disorder shape

```json
{
  "disorder_id": "otitis-media-effusion",
  "name": "Otitis media with effusion",
  "category": "middle-ear",
  "evidence_renderer": "tympanogram",
  "description": "NEEDS_SOURCE",
  "description_source": null,
  "affected_structures": [
    {
      "structure_id": "ear-r-tympanic-cavity",
      "role": "primary",
      "source": "PMID:26832942",
      "note": "effusion occupies the middle ear cleft"
    }
  ],
  "derived_by_rules": ["R02-ome"],
  "case_ids": ["nhanes-93703", "efp-004"],
  "cases": [
    { "case_id": "nhanes-93703", "label": "Type B both ears, age 6-11" }
  ],
  "review_status": "pending"
}
```

Rules:

- `category` is `outer-ear`, `middle-ear`, `inner-ear`, `sensorineural` or `functional`.
- `evidence_renderer` is one of `audiogram`, `tympanogram`, `reflex`, `otoscopy-findings`. This is the only switch the frontend uses to decide how to render the evidence panel, so the frontend never hardcodes per-disorder rendering. A disorder may list several; the panel renders them as tabs in the listed order, first one active.
- `affected_structures` is the anatomical claim, and **every entry carries a `source`**. This is the field most likely to be filled in from general knowledge, and it must not be. It is literature-level anatomy, not per-case, and the per-case highlight is generated by joining through it.
- `derived_by_rules` lists the rules that can produce this disorder. It must be non-empty, and every listed rule must exist in `rules.json` with a matching `disorder_id`. A disorder with no rule cannot be produced and does not belong in the catalog.
- `cases` is optional and parallel to `case_ids`, giving a short label for a case picker. Labels are derived by the backend from computed values, never authored by hand. Consumers fall back to `case_ids` when `cases` is absent.

## Rule shape

New relative to BrainTwin, and the reason it exists is that BrainTwin's disorders came labelled with the dataset while EarTwin's are computed. The rule catalog is what makes that computation inspectable.

```json
{
  "rule_id": "R02-ome",
  "disorder_id": "otitis-media-effusion",
  "sources": ["nhanes", "clinic"],
  "required_inputs": ["tympanogram_type", "ear_canal_volume", "otoscopy_perforation"],
  "logic": "tympanogram_type == 'B' AND ear_canal_volume within age-normal range AND NOT otoscopy_perforation",
  "confidence": "moderate",
  "citations": ["PMID:5455571", "PMID:26832942"],
  "caveat": "Tympanometry infers effusion, it does not visualise it.",
  "ui_label": "Tympanometric pattern consistent with middle ear effusion",
  "review_status": "pending"
}
```

Rules:

- `sources` is a non-empty subset of `["nhanes", "clinic"]`, and it is **not** the same axis as a case's `tier`. `sources` says which data source can supply the rule's inputs. `tier` says where a case is published. They are orthogonal, and conflating them is a mistake worth naming because the contract was written that way first and the validator caught it: the clinic's 19 records are published on the **public** tier once de-identified, but they still carry bone conduction, so clinic-source rules such as R12 legitimately run on them. De-identification removes identity, not measurements.
- `required_inputs` is the contract the engine honours. Every name here must appear in the measurement vocabulary below. If a case lacks any of them the rule records `INSUFFICIENT_INPUT` and does not fire.
- `confidence` is `high`, `moderate` or `low`.
- `citations` is non-empty. A rule carrying the literal `NEEDS_SOURCE` fails validation for the shipping build and is allowed only in the working branch.
- `ui_label` is the exact string the frontend shows. It lives in the contract rather than the UI so that the hedged wording an ENT signs off on is the wording that renders. The frontend must not compose its own phrasing for a derived disorder.

## Case shape

The heart of traceability. One file per case, same shape for both tiers.

```json
{
  "case_id": "nhanes-93703",
  "source_dataset": "NHANES 2017-2020 pre-pandemic",
  "source": "nhanes",
  "tier": "public",
  "anonymized_meta": { "age_band": "70-79", "sex": "F" },
  "measurements": {
    "right": {
      "air_conduction_db": { "500": 30, "1000": 35, "2000": 45, "3000": 55, "4000": 60, "6000": 65, "8000": 70 },
      "bone_conduction_db": null,
      "pta4_db": 42.5,
      "who_grade": "moderate",
      "configuration": "sloping",
      "air_bone_gap_db": null,
      "tympanogram": {
        "type": "A",
        "peak_pressure_dapa": -15,
        "canal_volume_cm3": 1.24,
        "compliance_mmho": 0.61,
        "width_dapa": 95
      },
      "acoustic_reflex": { "detected": true, "provenance": "P_AUXAR RFXRFXDC at 1 kHz 95 dB" },
      "otoscopy": {
        "normal": true,
        "excessive_cerumen": false,
        "impacted_cerumen": false,
        "collapsing_canal": false,
        "other_abnormality": null
      }
    },
    "left": { "...": "same shape" }
  },
  "derived": [
    {
      "rule_id": "R10-arhl",
      "disorder_id": "presbycusis",
      "side": "right",
      "confidence": "low",
      "fired_on": { "age_band": "70-79", "configuration": "sloping", "tympanogram_type": "A", "notch": false },
      "provenance": "computed: rule R10-arhl over P_AUX SEQN 93703"
    }
  ],
  "insufficient_input": [
    { "rule_id": "R05-aom", "missing": ["otoscopy_bulging"] },
    { "rule_id": "R11-otosclerosis", "missing": ["bone_conduction_db"] }
  ],
  "structure_mappings": [
    {
      "structure_id": "ear-r-cochlea",
      "role": "primary",
      "evidence_type": "derived_rule",
      "rule_id": "R10-arhl",
      "provenance": "joined: disorder presbycusis affected_structures, cited PMID:XXXXXXX",
      "notes": ""
    }
  ],
  "review_status": "pending"
}
```

Rules, and these are the ones a validator enforces:

- `source` is `nhanes` or `clinic` and gates which rules may fire, via `rules[].sources`. `tier` is `public` or `clinic` and controls publication only. A de-identified clinic case is `source: "clinic"`, `tier: "public"`.
- A `public` tier case file **must not contain** any field on the identifier denylist: `full_name`, `mother_name`, `father_name`, `address`, `city`, `facility`, `telephoneno`, `mobileno`, `date_of_birth`, `presenting_complaint`, `comment`. This is checked structurally, not by inspection.
- `anonymized_meta.age_band` is a ten-year band string. A raw age or date never appears in a public case.
- `bone_conduction_db`, `air_bone_gap_db` are `null` on every NHANES case, because NHANES has no bone conduction. Null means not measured. It never means zero, and the frontend must render it as "not measured" rather than plotting it.
- Every entry in `derived` names a `rule_id` that exists in `rules.json`, and its `disorder_id` must match that rule's. `fired_on` records the actual values the rule matched on, so a reviewer can check the decision without rerunning the pipeline.
- `insufficient_input` is not optional padding. It is how the case says which rules were considered and could not run, which is what stops a missing disorder from looking like a negative finding. `missing` names what actually blocked the rule on that ear, computed per case and never assumed: usually an input, sometimes a threshold or a normal range the tier does not have, and `rule-not-implemented` when the rule had everything it declared and still has no implementation. That last one matters on clinic cases — R11 and R12 have the bone conduction they need, so reporting it as missing would be a false statement about data sitting in the same file.
- A rule the source gate excludes is absent from both lists. It is not missing an input; it does not apply. R13 is the case that exists: it is the public tier's surrogate for R12 and is `sources: ["nhanes"]`, so a clinic case neither fires it nor records it, and its disorder is still accounted for by R12's entry.
- `structure_mappings` are generated by joining a fired rule's disorder to that disorder's `affected_structures`. They are never authored per case. `provenance` records the join and carries the citation forward.
- `evidence_type` is `derived_rule`, `otoscopy` or `measurement`.
- No field is populated with a fabricated value to make the file look complete. Missing is `null`, `NEEDS_SOURCE`, or an empty array.

## Measurement vocabulary

The names `required_inputs` draws from. Fixed list, because a typo here silently disables a rule.

```
air_conduction_db          bone_conduction_db         air_bone_gap_db
pta4_db                    high_frequency_average_db  configuration
notch                      who_grade                  age_band
tympanogram_type           ear_canal_volume           middle_ear_pressure
tympanometric_width        static_compliance          acoustic_reflex
otoscopy_impacted_cerumen  otoscopy_excessive_cerumen otoscopy_perforation
otoscopy_bulging           otoscopy_inflammation      otoscopy_fungi
otoscopy_discharge         symptom_otalgia            symptom_tinnitus
symptom_vertigo            history_noise_exposure     history_chronic_infection
```

Inputs a tier cannot supply are simply absent from its cases, which is what drives `INSUFFICIENT_INPUT`. `otoscopy_bulging`, `otoscopy_inflammation`, `otoscopy_fungi` and `otoscopy_discharge` are clinic tier only. `bone_conduction_db` and `air_bone_gap_db` are clinic tier only.

## Identity shape

Never in git, never in a file, never in a public case. This is the response body of `GET /api/identity/<case_id>` after a successful session check, and the shape of one entry inside the encrypted `EARTWIN_IDENTITY_BLOB`.

```json
{
  "case_id": "efp-001",
  "full_name": "...",
  "date_of_birth": "...",
  "sex": "...",
  "address": "...",
  "city": "...",
  "province": "...",
  "facility": "...",
  "telephoneno": "...",
  "mobileno": "...",
  "mother_name": "...",
  "father_name": "...",
  "presenting_complaint": "...",
  "comment": "..."
}
```

Rules:

- Keyed by `case_id` only. The blob contains no clinical measurements; those are in the public case file. Identity and findings are joined in the browser, after auth, and never in a stored artifact.
- The endpoint returns one case. It has no list form. There is no `GET /api/identity` returning everything, which is exactly the mass-return shape the seniors' API had and that this contract exists to replace.
- NHANES cases have no identity entry. Requesting one returns 404 regardless of session state.

## Validation

`contract/validate.py` runs in CI on every pull request. A red validator blocks merge. It checks:

1. Every glb node name has a `structures.json` entry, and every `structures.json` entry has a glb node. A mismatch is a contract violation, not something to ignore silently.
2. Every `parent_structure_id` resolves, and the parent graph has no cycles.
3. Every `case.derived[].rule_id` exists in `rules.json` and its `disorder_id` matches.
4. Every `disorder.derived_by_rules` entry exists and points back at that disorder.
5. Every `structure_mappings[].structure_id` exists in `structures.json`.
6. Every `rules[].required_inputs` name is in the measurement vocabulary.
7. Every `affected_structures[]` entry has a non-null `source`.
8. **No public case file contains a denylisted identifier field.** This is the one that protects the tier separation, and it fails loudly.
9. No `bone_conduction_db` or `air_bone_gap_db` is non-null on a case whose `source_dataset` starts with `NHANES`.
10. Every referenced asset path exists.
11. No field contains invented content where a `NEEDS_SOURCE` marker belongs, checked by requiring `description_source` to be non-null whenever `description` is not `NEEDS_SOURCE`. This applies to `disorders[].description` and to `structures[].normal_function_description`, and it is an error in both modes — a filled description with no citation reads as reviewed when it is not. Descriptions still carrying `NEEDS_SOURCE` are counted and named: a warning by default, an error under `--shipping`, so the outstanding sourcing work is visible to CI rather than invisible.

## Changes made while building the first real data

Four additive fields, each because the build hit a case the original shape could not
express honestly. All are optional, so the fixtures still validate.

- **`affected_structures[].substituted_for`** on a disorder, and the same field on a
  case's `structure_mappings[]`. Set when the atlas has no geometry for the structure
  the anatomical claim names, so the highlight lands on the nearest exported structure
  instead. The claim does not move; the field records that the drawing is less specific
  than the claim. Reasons live in `backend/derive/structure_substitutions.py`, absences
  in `docs/ATLAS_COVERAGE.md`.
- **`insufficient_input[].side`.** A rule can have the inputs it needs on one ear and
  not the other. Collapsing that to one per-case entry hides it.
- **`derived[].thresholds_used`.** Each threshold the rule compared against, carrying
  its value, units, basis (`cited`, `provisional` or `data`) and source. This is what
  lets a reviewer see which numbers are cited and which are still `TODO(ent-review)`
  without opening the code. The full set is also written to `/public/data/thresholds.json`.
- **`acoustic_reflex.levels_tested` and `.levels_detected`.** A reflex called present
  off one stimulus level is thinner evidence than one called present off six.

`structures.json` is **generated**, not authored: `backend/blender/build_structures.py`
emits it from the same selection map the Blender export reads, and refuses to write it
unless the node names in the five glbs and the catalog entries agree in both directions.
That makes validation check 1 true by construction. It also writes
`/public/assets/atlas/node-manifest.json`, which is what check 1 reads.

## Fixtures come first

Before real data exists, `/contract/fixtures` carries realistic examples so the frontend never waits on the pipeline: a `structures.json` with real Z-Anatomy names across all three ear regions, a `disorders.json` with the full derived set, a `rules.json` with all thirteen rules, one public case and one clinic case, and a low-poly placeholder glb per layer. When real data lands it drops into the same shapes and the frontend does not change.
