# /contract

The interface between preprocessing and frontend. Read `docs/DATA_CONTRACT.md` for the full definitions and rules; this file is the operating instructions.

```
schema/     JSON Schema for each shape
fixtures/   realistic examples, so the frontend never waits on the pipeline
validate.py the validator, run in CI on every pull request
```

## Running the validator

```bash
python contract/validate.py                    # validate the fixtures
python contract/validate.py --shipping         # also fail on NEEDS_SOURCE
python contract/validate.py \
    --data frontend/public/data \
    --assets frontend/public/assets            # validate the real build
```

`pip install jsonschema` enables JSON Schema validation. Without it the schema pass is skipped and the structural and cross-reference checks still run, which are the ones carrying the safety properties.

Two modes on purpose. The default allows `NEEDS_SOURCE` so work can proceed while citations are being chased. `--shipping` turns every unresolved source into an error, and it is what gates the build that goes in front of the instructor or a reviewer. As of now `--shipping` fails with 20 errors: the four blocked rules and fourteen unsourced `affected_structures` entries listed in `docs/DISORDER_RULES.md`, plus two aggregate lines counting the 63 structure `normal_function_description` and 12 disorder `description` fields still sitting at `NEEDS_SOURCE`. Those last two are aggregated on purpose — 75 identical lines would bury the rest of the report — and both name the count, which is the number that has to reach zero.

## Mesh cross-check

Check 1, that every glb node name has a catalog entry and vice versa, needs a node manifest emitted by the Blender export at `<assets>/atlas/node-manifest.json`:

```json
{ "ear-middle.glb": ["ear-r-tympanic-membrane", "ear-r-malleus", "..."] }
```

The exporter already knows the node names, so writing them out is cheaper and less brittle than parsing glb in the validator. Without the manifest the check is skipped with a warning rather than passing silently.

## About the fixtures

**The numbers in `fixtures/cases/*.json` are invented, and those files never ship.** They exist to give the frontend real shapes to build against before the pipeline runs, which is the same thing BrainTwin's fixtures do. That is not a violation of the no-synthetic-data rule: the rule governs what the application presents as a case, and a fixture is a shape example that never reaches `/public/data`.

The two fixture IDs are `nhanes-fixture-001` and `efp-fixture-001` rather than plausible real IDs, specifically so no one can mistake one for a real record. Real cases use `nhanes-<SEQN>` and `efp-<nnn>`.

`fixtures/structures.json`, `fixtures/disorders.json` and `fixtures/rules.json` are different: those are the real catalogs, and they ship. They carry `NEEDS_SOURCE` where a citation is still missing.

## Two things the validator protects that are easy to break

**The tier separation.** Check 8 walks every key of every `tier: "public"` case and fails if it finds a name on the identifier denylist. It is a structural check rather than a review, because a de-identification bug is silent and the consequence is publishing patient identity. If you add a field to the case shape that could carry an identifier, add it to `IDENTIFIER_DENYLIST` in `validate.py` at the same time.

**The bone conduction absence.** Check 9 fails if any `source: "nhanes"` case has a non-null `bone_conduction_db` or `air_bone_gap_db`. NHANES performs air conduction only in every cycle from 1999 to 2020, so a non-null value there means something fabricated it. See `docs/DISORDER_RULES.md`.

## Source versus tier

These are two different axes and the contract originally conflated them, which the validator caught.

- `case.source` is `nhanes` or `clinic`, and says where the measurements came from. It gates which rules can fire, via `rule.sources`.
- `case.tier` is `public` or `clinic`, and says where the case is published.

A de-identified clinic record is `source: "clinic"`, `tier: "public"`. It is visible without a login and it still has bone conduction, so clinic-source rules run on it. De-identification removes identity, not measurements.

## Changing a shape

Contract changes need a pull request reviewed by whoever owns the other half. Update the schema, the fixtures and `docs/DATA_CONTRACT.md` in the same change, and make sure `validate.py` still passes before requesting review.
