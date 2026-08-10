# Backend preprocessing

Everything here runs offline and emits static files. Nothing runs on a request.
Golden rule 5 in `docs/ARCHITECTURE.md`.

## Pipeline order

```bash
pip install -r backend/requirements.txt

# 1. NHANES: download, verify against a sha256 manifest, parse, emit tidy tables.
python backend/nhanes/fetch_nhanes.py

# 2. Atlas: export the five glbs from the three Z-Anatomy FBX sources.
#    prime-run because this box switches GPUs; --background because there is no GUI.
prime-run blender --background --python backend/blender/export_atlas.py

# 3. Structure catalog, generated from the same map the export used, and verified
#    against the node names actually inside the glbs.
python backend/blender/build_structures.py

# 4. Run the derivation rules over NHANES and emit the case set.
python backend/derive/build_public_tier.py

# 5. The contract validator. A red validator blocks merge.
python contract/validate.py --data frontend/public/data --assets frontend/public/assets
```

Step 2 takes a few minutes; it imports 96 MB of FBX. Steps 3 and 4 take seconds.

`backend/blender/inventory_zanatomy.py` is a diagnostic, not part of the pipeline. It
dumps every mesh object in the three sources with vertex counts and world bounding
boxes into `backend/blender/inventory/`. Run it when a structure name in
`ear_selection.py` stops resolving; the export fails loudly in that case rather than
exporting a hole.

## Layout

| Path | What |
|---|---|
| `nhanes/fetch_nhanes.py` | download, hash, parse the five NHANES transport files |
| `blender/ear_selection.py` | the structure map: Z-Anatomy object to `structure_id`, and the frame constants. No `bpy`, so it is readable outside Blender |
| `blender/export_atlas.py` | runs inside Blender, writes the five glbs plus a provenance manifest |
| `blender/build_structures.py` | writes `structures.json` and `node-manifest.json`, verifies both directions of contract check 1 |
| `derive/thresholds.py` | every numeric threshold in one place, each tagged `cited`, `provisional` or `data` |
| `derive/nhanes_measurements.py` | NHANES columns to the contract's per-ear measurement block, plus PTA4, configuration and notch |
| `derive/rule_engine.py` | the thirteen rules from `docs/DISORDER_RULES.md` |
| `derive/structure_substitutions.py` | where a disorder's site has no geometry, which structure carries the highlight instead |
| `derive/build_public_tier.py` | orchestration, case curation, contract JSON output |
| `derive/build_clinic_tier.py` | the two-projection clinic script: one export in, a de-identified case and an identity entry out, to different places |
| `derive/build_identity_blob.py` | encrypts an identity table into `EARTWIN_IDENTITY_BLOB`. Prints, never writes into the tree |

## What the first real run produced

5,147 examined participants, 3,000 rule firings, 77 cases shipped. Candidate counts
across the whole survey, before curation:

| Disorder | Candidate cases |
|---|---|
| loss-type-classification (R13) | 666 |
| presbycusis (R10) | 634 |
| noise-induced-hearing-loss (R09) | 366 |
| eustachian-tube-dysfunction (R04) | 205 |
| cerumen-impaction (R01) | 77 |
| otitis-media-effusion (R02) | 65 |
| tm-perforation (R03) | 14 |

The R01 count is the cross-check that the NHANES otoscopy mapping is right: 55 left
and 48 right impacted-cerumen ears in the codebook counts quoted in
`docs/DISORDER_RULES.md` land on 77 participants once bilateral cases are collapsed.
The R03 count is 14 rather than the 5 codebook perforation ears because the rule has
two paths and the tympanometric one (flat trace, large canal volume) fires more often
than the otoscopic one.

Six rules never fire on this tier and every case records why: R05, R06, R07, R08 and
R11 need otoscopic or bone-conduction inputs NHANES does not collect, and R12 needs an
air-bone gap. They appear in each case's `insufficient_input` with the missing input
named, which is what stops an absent disorder from reading as a negative finding.

## The clinic tier

`derive/build_clinic_tier.py` projects a clinic export into its two halves and sends
them to different places: a de-identified case into `frontend/public/data/cases/`, and
an identity entry into a file outside the repository that `build_identity_blob.py`
encrypts. The public half is built by whitelist — every field placed deliberately,
the source record never copied and pruned — and then scanned against the same
identifier denylist contract check 8 uses, aborting rather than stripping on a hit.

```bash
python backend/derive/build_clinic_tier.py \
    --export backend/derive/fixtures/clinic-demo-export.json \
    --identities-out ~/eartwin-private/identities.json
```

Two synthetic demonstration records ship in `derive/fixtures/clinic-demo-export.json`
so the path is runnable and testable without real records. They are invented, they say
so in every field, and their `source_dataset` says so on every page that renders them.
A real export is read from outside the tree and is never committed.

What the clinic tier changes about derivation, all of it visible in the case files:

- **R13 does not run.** It is the public tier's surrogate for R12 — it infers middle
  ear involvement from tympanometry and reflexes *because* NHANES has no bone
  conduction. On a record that has an air-bone gap, using the surrogate would apply
  the weaker inference over the real measurement, so the engine's source gate
  excludes it and the contract's `rules[].sources` says the same thing.
- **R11 and R12 report `rule-not-implemented`,** not a missing measurement. Their
  inputs are present in a clinic case; the rules are what is absent.
- **R02 and R03 report a missing normal range.** The canal volume bounds are 2.5/97.5
  percentiles of the NHANES distribution and do not transfer to another population,
  so a clinic case records that it had no range rather than borrowing one.
- **R05 and R06 stay unevaluable,** and this one is worth reading twice: the otalgia
  they need exists only as free text in `presenting_complaint`, which is denylisted
  into the identity tier. Coding that text into structured fields is human work
  (`TODO(deid-review)`), and until someone does it those rules cannot run on any
  clinic record.

## The one threshold that is neither cited nor provisional

R02 and R03 turn on whether an ear canal volume is inside the normal range, and the
literature bound could not be verified (see `docs/DISORDER_RULES.md`, R02). Rather
than invent a number, the build computes 2.5th and 97.5th percentile bounds from the
NHANES distribution itself, over type A ears only, separately for children and adults:

```
child  0.528 to 1.731 cm3   (n=5198 type A ears)
adult  0.643 to 2.296 cm3   (n=2717 type A ears)
```

This is descriptive, not normative, and it is tagged `basis: "data"` in
`thresholds.json`. Every case a canal volume rule fired on records the bound that was
applied to it. It is the first thing a reviewer should replace.
