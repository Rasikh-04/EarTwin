# AI context: clinic data and demonstration mode, November 2026

A catch-up brief for an AI assistant joining EarTwin cold. It covers what the branch
`feat/clinic-demo-mapping` changes, why, what was measured on the real clinic data, and what
is still open. Read [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) (golden rules) and
[`docs/DISORDER_RULES.md`](docs/DISORDER_RULES.md) (the rule set) alongside it.

## What EarTwin is

EarTwin is a web proof of concept that derives ear disorders from hearing test data and lights
up the affected structures on a 3D ear model (Z-Anatomy atlas, rendered with React Three Fiber
in a Next.js app under `frontend/`). It is a separate deliverable from the brain thesis
(Corporea-Brain ADR-002) and is being shown to the Ear Foundation Pakistan clinic **as a
possibility**. It is not being installed into their clinic app, Audimed.

The pipeline, all precomputed (golden rule 5):

```
source data -> backend/audimed or nhanes (convert) -> backend/derive (measure, run rules)
            -> frontend/public/data (case JSON, catalog) -> frontend (render only)
```

`contract/` holds the JSON Schemas, fixtures (`disorders.json`, `rules.json`,
`structures.json`) and `validate.py`, the gate between backend and frontend.

## The two data sources

| | NHANES (public tier) | Audimed clinic export |
|---|---|---|
| What it is | US CDC national health survey, 2017 to 2020 audiometry files | The Ear Foundation Pakistan clinic's own patient table |
| Sharing | Public domain, case files committed | Restricted. Identity split off, cases kept outside the repo |
| Air conduction | 500 to 8000 Hz, including 3 kHz | 250 to 8000 Hz, **no 3 kHz column** |
| Bone conduction | **None, in any cycle** | 250 to 4000 Hz |
| Tympanometry | Type plus pressure, canal volume, width, compliance | **Type label only** |
| Otoscopy | Screening checkboxes | Drum field (normal, dullness, perforation, red/bulging, not seen) |
| Symptoms and history | Questionnaire | Structured fields, including `ear_pain` per side |

On the clinic records:

- **Empty on every row:** wax, fungus, OAE results and ABR results. Only "test was done"
  flags exist for OAE and ABR.
- **The audiologist's own conclusions are recorded per ear:** `hearing_loss_*` (conductive,
  sensorineural, mixed, normal), `result_ear_*` (degree), and `screening_refer_*` (pass,
  refer).
- **There is no hidden 3 kHz.** A column named `wave_v` looked like a candidate, but only 41
  rows hold numbers.

## What the branch changes

### Rules (`backend/derive/rule_engine.py`, `thresholds.py`)

- **R12, loss type.** Implemented from the air-bone gap.
  - **The rule.** A gap is significant at 15 dB or more at 2 or more of 500, 1000, 2000 and
    4000 Hz. Bone conduction counts as normal when its mean at 500 to 4000 Hz is under 20 dB.
    No finding when PTA4 is under the WHO 20 dB boundary.
  - **Outcomes.** Reported as three catalog rules, `R12-conductive`, `R12-sensorineural` and
    `R12-mixed`, so each carries its own anatomy. When it cannot run, it reports under the
    umbrella id `R12-loss-type`.
  - **Agreement with the clinic.** Every computed finding records the clinic's own recorded
    type and whether it agrees.
- **New rules.**
  - **R05 (acute otitis media):** red or bulging drum plus ear pain on the same side, and the
    finding records when the patient is outside the guideline's 6-month to 12-year range.
  - **R06 (otitis externa):** canal inflammation plus pain.
  - **R08 (CSOM)** and **R11 (otosclerosis):** demonstration mode only (below).
- **R03, new path.** It also fires on the clinic tympanogram form's own "perforation" code
  (`tympanogram.coded_perforation`), in both modes.
- **Unimplemented.** Only R07 (otomycosis) remains. It is blocked on NEEDS_SOURCE, and the
  fungus field is empty anyway.
- **New provisional thresholds,** each marked `TODO(ent-review)`: `AIR_BONE_GAP_DB` (15),
  `AIR_BONE_GAP_MIN_FREQUENCIES` (2), `BONE_NORMAL_DB` (20, the WHO air conduction boundary
  borrowed by analogy), and `CARHART_DIP_DB` (10, NEEDS_SOURCE).

### Strict and demonstration modes

`evaluate(ear, ctx, source, side, approximate)`. Strict is the rule set as written.
`build_clinic_tier.py --approximate` adds labelled stand-ins for inputs the Audimed form lacks:

| Rule | Stands in for | With |
|---|---|---|
| R02 | canal volume | type B plus an intact drum on otoscopy and no perforation code |
| R04 | peak pressure | the type C label (Jerger defines type C by a negative peak) |
| R08 | otorrhoea duration | history "yes (discharging ear)" plus a perforation now |
| R09, R10 | 3 kHz | the Coles notch looked for at 4 and 6 kHz (`nhanes_measurements.notch_without_3k`) |
| R11 | a verified Carhart notch source | a provisional 10 dB bone conduction dip at 2 kHz |
| R12 | a complete bone conduction audiogram | the loss type the clinic audiologist recorded |

How the modes are kept honest:

- **Every approximated finding is labelled.** It carries `fired_on.approximation` (a sentence)
  at low confidence, and the case carries `evaluation_mode`.
- **Strict mode states its reason.** R08 and R11 record `runs-only-in-demonstration-mode`, so
  absence never reads as a negative finding.
- **NHANES is unaffected.** The demonstration paths are gated on `source == "clinic"`, and a
  test asserts NHANES evaluation is identical in both modes.

### Anatomy links (`contract/fixtures/disorders.json`)

Each link names the ear structure that lights up, cited with a `URL:` key. The quotes and page
dates are in DISORDER_RULES.md.

| Finding | Structure | Source |
|---|---|---|
| tm-perforation | tympanic membrane | MedlinePlus, Ruptured eardrum |
| eustachian-tube-dysfunction | auditory tube | MedlinePlus, Ear barotrauma |
| csom | tympanic membrane and tympanic cavity | MedlinePlus, Ear infection - chronic |
| noise-induced-hearing-loss | cochlea | NIDCD |
| presbycusis | cochlea | NIDCD |
| otosclerosis | stapes base, drawn as the stapes | NIDCD |
| **conductive-hearing-loss** (new) | outer and middle ear, all "secondary" | CDC, Types of hearing loss |
| **sensorineural-hearing-loss** (new) | cochlea; the atlas has no hearing nerve | CDC, Types of hearing loss |
| **mixed-hearing-loss** (new) | both of the above | CDC, Types of hearing loss |

For conductive loss, every outer and middle ear structure is "secondary" because the audiogram
cannot say which part is at fault.

These sources cite the anatomy, not any rule's numbers. Every record stays
`review_status: pending`. `frontend/components/Citation.tsx` renders `URL:` keys as links.

### Converter (`backend/audimed/to_export.py`)

| Clinic field | Read as | Count or note |
|---|---|---|
| Drum "dullness" | `otoscopy.dullness` | 505 ears |
| Tympanogram "perforation" | `tympanogram.coded_perforation` | 90 ears; not forced into a Jerger type |
| `ear_pain` | `history.otalgia_sides` | per side |
| `glue_ear_ome` | `history.glue_ear` | |
| The audiologist's conclusions | per-ear `clinic_record` | loss type, degree, screening, with provenance; never presented as computed |

### Clinic build (`backend/derive/build_clinic_tier.py`)

- `--approximate` flag; each case records `evaluation_mode`.
- Passes `side` and the new history fields into the rules.
- `refreshed_catalog()` rebuilds the published `disorders.json` from the fixture while keeping
  existing case links. The public NHANES build needs raw NHANES files that are not in the repo,
  so it cannot simply be rerun.
- Also copies `rules.json` into `frontend/public/data` so the frontend can look the new rules
  up.

### Contract

- **`case.schema.json`.** Gains an optional per-ear `clinic_record` object and a top-level
  optional `evaluation_mode`.
- **`rule.schema.json` and `validate.py`.** The vocabulary gains
  `tympanogram_coded_perforation`, `otoscopy_dullness` and `clinic_loss_type`.
- **Rule ids** must match `^R[0-9]{2}-...`, which is why the R12 outcomes are named
  `R12-conductive` and so on, not R12a.
- **Golden rule 3 applies.** Contract shape changes need a reviewed pull request, so this
  branch must be reviewed before merge.

### Frontend

- Cases in demonstration mode show a banner.
- Each approximated finding shows an "Approximation:" note.
- `Case.evaluation_mode` is added to `lib/types.ts`.
- Typecheck, lint (one old warning) and the 21 vitest tests pass.

## Measured on the real clinic data (aggregates only)

3,131 cases (3,137 rows; 6 excluded for implausible birth dates), ages computed as of
2026-11-03:

| | Cases with a finding | Cases lighting up the 3D ear |
|---|---|---|
| Before this branch | 130 | 130 (all R03) |
| Strict | 1,764 | 1,764 |
| Demonstration | 2,566 | 2,566 |

**Agreement with the clinic.** R12's computed type agrees with the audiologist's recorded type
on **2,480 of 3,071 ears (81%)**. The largest disagreement is computed mixed against recorded
sensorineural (282 ears). That is the air-bone gap threshold question, now measurable.

**Cases still without a finding:**

| Reason | Cases |
|---|---|
| Normal hearing in both ears | 290 |
| No audiogram numbers at all (mostly infants) | 194 |
| Raised thresholds, but the clinic recorded normal or nothing | 54 |
| Other | 27 |

**Findings per rule (ears):**

| Rule | Strict | Demonstration |
|---|---|---|
| R12-sensorineural | 1,392 | 2,683 |
| R12-mixed | 1,136 | 1,205 |
| R12-conductive | 543 | 591 |
| R03 | 212 | 212 |
| R02 | none | 683 |
| R04 | none | 639 |
| R10 | none | 196 |
| R08 | none | 111 |
| R09 | none | 53 |
| R11 | none | 41 |

## Handling the clinic data

- **The raw dump and the converted export are never in the repo.** They live in a private
  folder outside OneDrive, and the converter refuses `--out` paths inside the repo.
- **Real cases are built in a separate throwaway git worktree, never in the main checkout.**
  `build_clinic_tier.py` writes case files into `frontend/public/data/cases`. Only the two
  synthetic demo records (`efp-001`, `efp-002`, from
  `backend/derive/fixtures/clinic-demo-export.json`, built in strict mode) are committed.
- **The identity table** (names and contacts) is written outside the repo with mode 600. It
  only becomes the encrypted identity blob through `build_identity_blob.py`.
- **Report counts, never individual patients,** when discussing the data.

## Open items

1. **The clinic's sign-off**, which is what turns this from a demonstration into a result:
   - **Approve the table** of finding, ear structure and source.
   - **Set the provisional numbers:** gap size, frequency count, bone normal limit, type C
     pressure, sloping boundary and ARHL age.
   - **Consider form changes:**
     - Add a 3 kHz box.
     - Record tympanogram pressure and volume, not just the type letter.
     - Store OAE and ABR results.
     - Actually fill in the wax and fungus fields.
     - Record the exam date.
2. Sources still missing:
   - The WHO CSOM definition with its duration criterion (R08).
   - A verified Carhart notch source (R11).
   - Any otomycosis criterion (R07).
   - Disorder descriptions (all NEEDS_SOURCE).
3. Infant screening (`clinic_record.screening`, pass or refer) is converted but no rule uses it
   yet. A finding without an anatomy link would not light the model.
4. `docs/DISORDER_RULES.md` still says "19 clinic records" in older sections. The real export
   is about 3,100.

## Quick commands

```bash
python -m pytest                         # backend tests (pandas, jsonschema, pytest)
python contract/validate.py              # contract gate
python backend/audimed/to_export.py --rows <private>/patients.sql --as-of 2026-11-03 --out <private>/clinic-export.json
python backend/derive/build_clinic_tier.py --export <private>/clinic-export.json \
    --identities-out <private>/identities.json --approximate     # in the throwaway worktree only
cd frontend && npm ci && npm run typecheck && npm test && npx next dev
```
