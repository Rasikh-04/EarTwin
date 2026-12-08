# Architecture

How EarTwin is put together, and why. Follows the BrainTwin POC architecture (`/home/rasikh/Projects/BrainTwin/docs/ARCHITECTURE.md`) because the two apps merge into one human digital twin later. Where EarTwin departs from BrainTwin, the departure is called out and justified.

Read `DISCOVERY.md` first for what exists and what was decided. Read `DISORDER_RULES.md` before touching anything that assigns a disorder to a case.

## Shape of the system

A Next.js app with a 3D explorer, a 2D evidence layer, and a set of precomputed static files behind them. There is no live backend at runtime except one authenticated route that resolves patient identity.

- **Step 1, the ear explorer.** React Three Fiber (Three.js). Loads the Z-Anatomy derived glbs, lets the user rotate the head, drop into a cutaway of the temporal bone, and click structures. A side panel shows the structure's name, normal function, and atlas source.
- **Step 2, the evidence layer.** Audiogram, tympanogram, acoustic reflex and otoscopy views. These are 2D charts, not a second WebGL context. See "One WebGL context" below, which is the main architectural difference from BrainTwin.
- **Content** is static JSON under `/public/data`. Meshes are static assets under `/public/assets`.
- **The Python side runs offline.** It fetches NHANES, projects the clinic export, runs the derivation rules, exports the meshes, and emits contract-shaped JSON. Nothing in that pipeline runs on a request.

## The two data tiers

This is the part of EarTwin that has no BrainTwin equivalent, so it gets described in full.

Every case in the app is real. There are two sources and two audiences, and the split between them is identification, not clinical content.

| | Source | Audience | Identity | Where it lives |
|---|---|---|---|---|
| Public tier | NHANES 2017 to 2020 pre-pandemic, plus the clinic's 19 records de-identified | anyone, no login | none, stripped in preprocessing | `/public/data/cases/*.json`, in git |
| Clinic tier | the clinic's 19 records | authenticated clinic staff | full, in the clinic's own layout | encrypted env blob, never in git |

The clinical picture of every case is public. The name attached to it is not. The identified records are access-controlled, not deleted.

**Published sources (2026-12-03).** The site now publishes clinic cases only: `build_clinic_tier.py --clinic-only` removes the NHANES cases from `/public/data/cases`, and the case list hides its Source filter while there is one source. The NHANES pipeline is unchanged and `build_public_tier.py` can publish those cases again.

**Identity resolution.** One Next.js Route Handler, `app/api/identity/[case_id]/route.ts`, is the only code in the app that knows identities exist. It checks the session cookie, and only then decrypts the identity blob from `EARTWIN_IDENTITY_BLOB` using `EARTWIN_IDENTITY_KEY`, both environment variables set at deploy time. It returns the identity fields for one case ID. It never returns a list, and it never runs at build time.

That handler is the single seam. If the identity set outgrows an environment variable, swap that one file for a database query and nothing else in the app changes. No user table, no ORM, no migrations, matching BrainTwin's no-database posture.

**De-identification is a projection, not a deletion.** Both copies are produced by the same offline script from the same clinic export, through two different projections. The public projection must:

- generalise `date_of_birth` to a ten-year age band and drop the raw date
- drop `full_name`, `mother_name`, `father_name`, `address`, `city`, `facility`, `telephoneno`, `mobileno`
- drop or review `presenting_complaint` and `comment`, which are free text and can carry identifying detail in prose
- assign an opaque case ID (`efp-001`) that is not derived from any real identifier

Across 19 records, date of birth plus city plus facility plus a named syndrome re-identifies someone on their own, so name removal alone is not sufficient. The free-text review is a human step, marked `TODO(deid-review)` in the pipeline, and the public tier does not ship until it is done.

## One WebGL context

BrainTwin runs two WebGL2 contexts (React Three Fiber for the atlas, Niivue for imaging) and has to tear one down before mounting the other. EarTwin does not have this problem and should not inherit the machinery for it.

The ear has no per-case volumetric imaging in scope. Its evidence is an audiogram, a tympanogram, a reflex result and an otoscopy finding, all of which are small 2D plots. So:

- The R3F canvas is the only WebGL context in the app. It can stay mounted while the evidence panel is open.
- Charts render as SVG. At the data sizes involved (7 air conduction frequencies per ear, a 256-point tympanometry array) SVG is cheaper than a canvas library and it stays crisp, selectable and accessible. Do not pull in a charting library with a canvas renderer for this.
- This means the ear explorer and the evidence panel can sit side by side, and structure highlighting can react live to which frequency or which ear the user is inspecting. That is a better interaction than BrainTwin's step-swap, and it is available specifically because the evidence is 2D.

## The 3D model

Z-Anatomy (CC BY-SA), the same source, licence and Blender-to-glTF pipeline as BrainTwin. `braintwin-zanatomy-alignment` in memory records the frames, the scale factor and the Blender traps; all of them apply here.

**Layered export.** Five glbs, so the frontend can load progressively and toggle layers rather than shipping one heavy file:

- `head-shell.glb` (skin, for the entry view and laterality) — 1 node, 11,896 triangles
- `temporal-bone.glb` — 2 nodes, 28,188 triangles
- `ear-outer.glb` (the auricle surface, 21 named patches per side) — 42 nodes, 4,840 triangles
- `ear-middle.glb` (tympanic membrane, malleus, incus, stapes, auditory tube, chorda tympani) — 12 nodes, 32,032 triangles
- `ear-inner.glb` (cochlea, vestibule, vestibulocochlear nerve) — 6 nodes, 33,032 triangles

Each glb contains both sides; the node name carries the side, so there is no separate left and right file. Every node name equals its `structure_id` in `structures.json`. This is the load-bearing agreement, exactly as in BrainTwin: raycast to a node, highlight by swapping that node's material, no per-vertex CPU work at runtime.

The layer contents above are what the source actually holds, which is not what `DISCOVERY.md` section 6 predicted. There is no external acoustic meatus, no tympanic cavity, no separate stapes footplate and no separate semicircular canals: each of those exists in Z-Anatomy only as a label leader line, which is a text anchor and not a surface. `docs/ATLAS_COVERAGE.md` is generated from the export and lists every absent structure with the reason and what it costs the product. Where a disorder's primary site is one of them, the highlight is substituted onto the nearest exported structure and the case file records the substitution; the substitutions and their reasons are in `backend/derive/structure_substitutions.py`.

**Three source files, not one.** The ear is split across three Z-Anatomy systems: `SkeletalSystem100.fbx` (ossicles, temporal bone), `NervousSystem100.fbx` (tympanic membrane, cochlea, vestibule, auditory tube, VIII), and `Regions of human body100.fbx` (the auricle and the head skin, which Z-Anatomy models as named surface patches rather than as a single skin mesh). The head shell is those patches joined into one node; any patch left out is a hole in the head, which is why `HEAD_SHELL_PATCHES` is exhaustive over the head and neck rather than curated.

**The cutaway.** The middle and inner ear are millimetre-scale structures buried in the temporal bone, so they are invisible from outside. The entry view is the head; the user picks a side; the camera flies to that temporal bone and a cutaway opens.

Implement the cutaway as a **Three.js clipping plane** (`renderer.localClippingEnabled`) applied to `head-shell` and `temporal-bone` only, not as pre-cut geometry. Reasons: it is pure rendering, so it stays inside the precompute rule; it is reversible, so the user can close the head again; and it lets the cut position animate, which is what makes the transition readable. The ear layers themselves are never clipped.

**Two traps specific to ear scale.** Both cost time if discovered late.

- The atlas is in millimetres (Z-Anatomy metres times 1000, per the alignment memory). The stapes is around 3 mm. A default camera near plane of 0.1 combined with a far plane sized for a whole head gives visible z-fighting on the ossicles. Set the near plane per view, or enable `logarithmicDepthBuffer`, and verify on the stapes specifically.
- Z-Anatomy mirrors left and right by sharing one mesh datablock. `transform_apply` aborts the whole operation on multi-user data with only a warning, so call `make_single_user(obdata=True)` before baking. This bit BrainTwin already.

Export with `export_yup=False` and `export_draco_mesh_compression_enable=False`, matching BrainTwin, because this Blender build has no libdraco and the canvas applies the Z-up to Y-up rotation once for all layers.

## Performance rules

The only runtime work is rendering and one small decrypt, so both must stay cheap.

- Decimate meshes before export. Target under 150k triangles for all five layers combined. The auricle's cartilage detail is the expensive part and is the first thing to decimate.
- Highlight by material swap on the picked node. Never rebuild geometry, never recolor per vertex per frame.
- Load `head-shell` first and show it as soon as it is ready. Fetch the inner layers when the user enters a cutaway, not on first paint.
- Case JSON is fetched on demand per case. Do not bundle every case into the initial payload; NHANES contributes thousands of rows and only a curated subset ships (see `DATA_CONTRACT.md`).
- The tympanometry pressure and admittance arrays are 256 points per ear. Downsample them offline to the plotted resolution rather than shipping raw arrays and decimating in the browser.

## Clinician edits

Added 2026-12-08. A doctor can correct the prose the app shows, in place, without a code change. Three kinds of text are editable, each keyed by what it describes and never by a case:

| Key | Text | Where it shows |
|---|---|---|
| `structure:<part>` | What an ear part is and does (`normal_function_description`). Left and right share one key, for example `structure:ear-tympanic-membrane`. | Structure panel, "About this part" |
| `disorder:<id>` | What a condition is (`description`) | Disorders page, and "What this condition is" in the findings and the structure panel |
| `link:<disorder>:<part>` | Why a condition involves a part (the `affected_structures` note) | Structure panel, "Why this part" |

Computed values are not editable: findings, thresholds, rule logic and the mapping itself stay as the pipeline produced them (golden rule 2).

**Who.** Anyone with a staff session, from the same passcode as identity resolution (`/staff`). The session cookie is `SameSite=Strict`, so another site cannot post an edit on a doctor's behalf. The editor types their name, which is shown with the edit. The passcode is shared, so the name is a label, not proof of identity.

**Where.** One JSON file, `frontend/edits/doctor-edits.json` (git-ignored), or wherever `EARTWIN_EDITS_FILE` points. It holds the current edits and a history of every edit and restore, with the text each replaced. Writes go to a temporary file that is renamed over the old one, one at a time. The file holds no patient data: the route refuses any key the published catalog does not contain, and no key can name a case. `app/api/edits/route.ts` and `lib/editsStore.ts` are the whole server side; `components/edits/` is the UI.

**How it reads.** A correction shows a "Corrected" tag, the editor's name, the date, and the source given or "no source given", with the original one click away. Uncorrected text shows its citation and a "Pending ENT review" tag. A part with no checked source shows a visible gap, which a clinician can fill. "Restore original" removes the correction; the history keeps it.

**Making a correction permanent.** Edits sit on top of the contract, not in it. To fold one in, copy it and its source into `backend/blender/structure_descriptions.py` (parts) or `contract/fixtures/disorders.json` (conditions and links) through a reviewed change, rebuild, then restore the original in the app.

**Deployment.** The store needs a writable disk: the app run with `next start` or `next dev` on one machine, such as a clinic laptop. On a serverless host the disk is read-only or temporary; a save then answers 503 with a readable message and the cited originals keep showing. A hosted deployment swaps `lib/editsStore.ts` for a database table, the same single-seam pattern as identity resolution.

## Repo map

Mirrors BrainTwin so that a developer moving between the two projects does not have to relearn the layout.

- `/contract` owned jointly. JSON Schema, example fixtures, the asset naming spec and the validator. This is the interface between preprocessing and frontend. See `DATA_CONTRACT.md`.
- `/backend` Python preprocessing. NHANES fetch and parse, clinic export projection, the derivation rule engine, the Blender export scripts.
- `/frontend` Next.js. The R3F explorer, the evidence panel, the identity route handler, and the clinician edits route.
- `/docs` shared reference. This file, `DISCOVERY.md`, `DATA_CONTRACT.md`, `DISORDER_RULES.md`.

## Golden rules

Inherited from BrainTwin unchanged, because the same failure mode applies.

1. **Never invent clinical or anatomical facts.** Every statement in a data file or a UI label comes from a computed derivation or a cited reference. No source means `NEEDS_SOURCE` or `TODO(ent-review)`, never a confident guess. The one other source of text is a signed-in clinician's correction, which is always shown with their name, the date and the source they gave, next to the cited original.
2. **Disorder assignment comes from data, not from prior knowledge.** Every case's disorder is produced by a rule in `DISORDER_RULES.md` firing on that case's own measurements, and the case file records which rule fired and on what values. A case with no rule match gets no disorder, not a plausible one.
3. **Contract first.** Do not change a shape in `/contract` without a reviewed pull request. Build against the fixtures so both halves proceed in parallel.
4. **Everything ships pending expert review.** `review_status: "pending"` on every derived record and a visible banner in the UI until an ENT or audiologist signs off.
5. **Precompute, do not compute live.** The only runtime work is rendering, the identity decrypt, and saving a clinician's correction to displayed text (see "Clinician edits"). A correction changes words, never a computed value.
6. **Nothing identified reaches the public tier.** Enforced by the projection in preprocessing and by the auth check in the identity route, and checked by the contract validator, which fails if any public case file contains a field on the identifier denylist.

## What the data cannot do

Recorded here because it constrains the product, and because discovering it late would be expensive. Verified against the CDC codebooks, see `DISORDER_RULES.md` for the full treatment.

**NHANES has no bone conduction.** Not in any cycle from 1999 to 2020. Air conduction only. So the air-bone gap, which is the single measurement that separates conductive from sensorineural loss, cannot be computed on the public tier. The public tier separates them indirectly, using tympanometry and acoustic reflex for middle ear status. Every rule declares which inputs it needs and which tier can satisfy them, and a rule whose inputs are absent emits `INSUFFICIENT_INPUT` rather than a weaker guess.

The clinic's 19 records do have bone conduction, at 250 Hz to 4 kHz, so the air-bone gap rules run on the clinic tier only.

**Some disorders are rare in NHANES.** In the 2017 to 2020 file, impacted cerumen appears in 55 left and 48 right ears, and possible perforated eardrum in 3 left and 2 right. The disorder catalog's case counts are bounded by these numbers, and a disorder with five candidate cases is presented as five cases, not padded.

## Production target

The static JSON shapes serialize one to one onto a relational schema, so moving to Postgres later is a load step and not a redesign.

```
Structure(id, name, atlas_source, side, region, normal_function_description, description_source, mesh_ref, review_status)
Disorder(id, name, category, evidence_renderer, description, description_source, review_status)
Case(id, source_dataset, tier, anonymized_meta, review_status)
CaseDisorder(case_id, disorder_id, rule_id, confidence, fired_on, provenance)
CaseStructureMapping(case_id, structure_id, role, evidence_type, provenance, notes)
Identity(case_id, ...) -- separate database, separate credentials, never joined in the public path
```

`Identity` is a separate store on purpose. The moment it becomes a table in the same database as the cases, someone writes a join and the separation that the whole tier design rests on is gone.

What else changes for production: live clinic ingestion instead of a one-off export, an ENT-signed rule set instead of `review_status: "pending"`, real audiometry file formats (NOAH, HIMSA) instead of a CSV projection, and the merge with BrainTwin into a single desktop application. None of it blocks the POC.

## Deployment

Vercel, same as the brain POC, with one addition.

- Frontend code and the Z-Anatomy derived meshes are CC BY-SA and deploy publicly without concern. Attribution must appear in the UI.
- NHANES is public domain US government data with no data use agreement and no redistribution restriction, so the public tier deploys freely. This is why NHANES is the critical path.
- The clinic tier requires `EARTWIN_IDENTITY_BLOB` and `EARTWIN_IDENTITY_KEY` as environment variables and a session secret. If those are absent the app still builds and runs; the clinic view returns a clear "not configured" state rather than failing. The public tier never depends on them.
- The seniors' production credentials found in the handover (`162.55.131.89`) are not used anywhere in EarTwin and must not be added. They should be rotated by whoever owns that server.
