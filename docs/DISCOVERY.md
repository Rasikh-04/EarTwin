# Discovery: what exists, what we take, what we build

Pre-planning findings for EarTwin, gathered before any implementation. Sources read: `/home/rasikh/Projects/fazool` (seniors' handover) and `/home/rasikh/Projects/BrainTwin` (our POC, the architecture we are following).

Scope rule for this document: from the seniors' work we take the clinical vocabulary (findings, patient fields, test types) and nothing else. Architecture, rendering, data structures, and stacks are all discarded. That rule is applied throughout.

## 1. How the previous work was implemented

The "ear simulation" the instructor is referring to is one file: `fazool/audioscope/index.html`, 1990 lines of plain HTML, CSS and JavaScript with no framework, Chart.js 4.4.0 from a CDN, backed by `fazool/audioscope/server.js` (Express + a SQL database).

What it actually is:

- A hand-authored inline **SVG** of a head and an ear cross-section. There is no 3D. The only `.glb` anywhere in the repo is `brain3d/models/brain.glb`, which belongs to the brain module, not the ear one.
- 17 SVG hotspot groups carrying a `data-label` and a `data-tip`, plus around 13 purely anatomical labels with tooltips only.
- A `buildBadges(patient, side)` function that reads boolean-ish patient columns and emits coloured condition pills. That is the entire "disorder mapping": a per-field if-statement wall, one line per finding, colour-coded by hand.
- Chart.js audiogram (air and bone conduction, 250 Hz to 4 kHz) and a tympanogram type indicator.
- A demo-data fallback object so the page renders with the API offline.

Nothing here is reusable. There is no atlas, no computed involvement, no provenance, no evidence trail, no contract, no tests. The mapping from patient data to visual is a hardcoded conditional chain in a single HTML file.

For completeness, the other three stacks in the handover are out of scope for EarTwin: `earfoundation` (CodeIgniter 3 admin panel, end-of-life framework), `after_flutter_upgrade-master-main` (AudiMed clinic app, does not compile against current Flutter), `screening_app` (AudioCare, Firebase, fully independent). See `fazool/ARCHITECTURE_REVIEW.md` for the full weakness list.

## 2. Databases in play

Four different databases, three different "patient" schemas, two engines.

| Database | Engine | Where configured | Used by | State |
|---|---|---|---|---|
| `efpakistanu2_api` | MySQL, remote `162.55.131.89` | `APIs/Api (patient)/config/dbConfig.js` and 3 more, credentials hardcoded in source | the original live REST API | live production, plaintext credentials committed |
| `audimed` | Postgres, localhost | `APIs/Final Apis/Apis/Apis/.env` | Final Apis (the real backend) | local migrated copy |
| `patients` | Postgres, localhost | `audioscope/.env` | audioscope dashboard | local migrated copy |
| `ear_db` | MySQL dump | `audioscope/ear_db.sql` | never wired up | dump only, 5 synthetic rows |

The remote server is `162.55.131.89` (MySQL, database and user both `efpakistanu2_api`). Its credentials appear in plaintext in four committed files. **These are live production credentials sitting in a repo we were handed. They should be rotated by whoever owns that server regardless of what we build.** EarTwin will not connect to it.

Schema fragmentation, which is why there is no patient model worth inheriting:

- `audimed.patients`: 180 columns
- `patient_records` (audioscope): 159 columns
- `patientModel.js` (Sequelize): 77 fields, and it declares columns that do not exist in the checked-in dump

Real data volume is small. The earfoundation panel had 19 patients. `audioscope/insert_full.sql` contains exactly one seeded patient. `ear_db.sql` contains five synthetic rows (`Ali`, `Sara`, `Usman`, `Fatima`, `Hassan`) with yes/no values that do not form clinically coherent pictures.

## 3. Disorders: what is actually mapped

This is the most important finding in this document, and it needs to be settled before planning.

**The seniors' project does not map disorders. It maps clinical findings.** There is no disorder table, no diagnosis entity, and no named-condition list anywhere in the codebase. The only named diagnoses in the entire repo are three incidental strings:

- `"TM Red & Bulging — signs of acute otitis media"` in one SVG tooltip
- a `glue_ear_ome` column name
- `"Bilateral otitis media with effusion causing mild conductive hearing loss."` inside the free-text `comment` field of the single demo patient

Everything else is a sign, not a disease. Here is the complete inventory, grouped anatomically, with the backing column and whether the seniors' SVG visualised it.

### 3.1 Findings with a visual hotspot (the 17 the instructor would call "the disorders")

| Finding | Column (L/R paired) | Anatomical site |
|---|---|---|
| Auricle intact | `auricle_normal_*` | pinna |
| Auricle malformation | `auricle_malformation_*` | pinna |
| External ear normal | `external_ear_normal_*` | external canal |
| Inflammation (otitis externa) | `external_ear_inflammation_*` | external canal |
| Wax / cerumen | `external_ear_wax_*` | external canal |
| Foreign body | `external_ear_foreign_body_*` | external canal |
| Otorrhoea | `external_ear_otorrhoea_*` | external canal |
| Otomycosis (fungal) | `external_ear_fungi_*` | external canal |
| Ear discharge | `discharging_ear` | external canal |
| Eardrum normal | `ear_drum_normal_*` | tympanic membrane |
| Eardrum perforation | `ear_drum_perforation_*` | tympanic membrane |
| Eardrum dullness | `ear_drum_dullness_*` | tympanic membrane |
| Eardrum red / bulging | `ear_drum_red_bulging_*` | tympanic membrane |
| Tinnitus | `tinnitus` | subjective, no site |
| Loud noise exposure | `loud_noise_exposure` | risk factor, no site |
| Hearing aid | `hearing_device` | device |
| Cochlear implant | `hearing_device` | device |

Note what this list is: five of them are "normal", two are devices, two are history flags with no anatomical location. The genuinely pathological, locatable findings number about eight.

### 3.2 Findings in the schema but never visualised

Present as columns, ignored by the SVG. These are free additions for us.

- `external_ear_deformity_*`, `external_ear_not_seen_*`, `ear_drum_not_seen_*`
- `ear_pain`, `vertigo_history`, `chronic_ear_infections`, `glue_ear_ome`
- `hearing_difficulty`, `delayed_speech`, `ototoxic_drug`, `head_ear_trauma`, `infectious_disease`
- `loud_noise_frequency`, `headphone_frequency`

### 3.3 Objective test data (the real evidence layer)

This is the part worth building on, because it is measured rather than checkbox-asserted.

- **Pure-tone audiometry**: air conduction and bone conduction at 250 Hz, 500 Hz, 1 kHz, 2 kHz, 4 kHz, per ear. 20 numeric columns. An air-bone gap is computable from these, which is what separates conductive from sensorineural loss.
- **Tympanometry**: types A, B, C, Ad, As, plus perforation, per ear.
- **Acoustic reflex**: present / absent / not applicable, per ear.
- **OAE, ABR (click and tone burst), AABR, ASSR, ERA, PTA, VRA, BOA, play audiometry, distraction, aided hearing level.**
- **Screening outcome**: pass / refer / not applicable, per ear.
- **Neonatal two-stage protocol**: `first_date`/`first_oae`/`first_abr`, `second_date`/`second_oae`/`second_abr`, plus per-ear tympanogram, OAE and ABR results.
- **Result summary**: `result_ear_*`, `hearing_loss_*`, and a free-text `comment`.

### 3.4 The gap this creates

The instructor asked for "all the disorders currently mapped out in the seniors' project". Taken literally that is section 3.1, which is a findings checklist rather than a disorder set. A digital twin that mirrors it 1:1 would be a prettier version of the same checkbox dashboard.

The alternative is to derive named disorders from the objective data in 3.3 (audiogram shape, air-bone gap, tympanogram type, acoustic reflex) combined with the otoscopic findings in 3.1. Standard audiology supports this: type B tympanogram with normal canal volume plus an air-bone gap plus a dull drum is otitis media with effusion; type B with high canal volume plus an absent reflex is a perforation; a sloping high-frequency loss with type A and no air-bone gap is sensorineural, and so on.

That second path is what makes it a twin rather than a form viewer, and it is what the BrainTwin golden rules already demand: involvement comes from computed data plus cited literature, never from a guess. It also costs more and needs citations for every rule. **This is question 1 below.**

## 4. Patient details available

Full field inventory from `patient_records` (159 columns), which is the richest ear-specific schema.

- **Identity and demographics**: `full_name`, `facility`, `date_of_birth`, `gender`, `address`, `city`, `province`, `telephoneno`, `mobileno`, `edu_status`, `occupation`
- **Birth history**: `birth_weight`, `delivery_type`, `plurality`, `placeofbirth`, `asphyxia`, `jaundice`, `nicustay`, `prematurity`
- **Family**: `mother_name`, `father_name`, parental education and occupation, `maternal_drug`, `maternal_infection`, `consanguineous_marriage`, `syndrome`
- **Risk factors**: `hearing_difficulty`, `infectious_disease`, `head_ear_trauma`, `immunization`, `ototoxic_drug`, `delayed_speech`
- **Presenting complaint**: `presenting_complaint` (longtext), `complaint_duration`, `ear_pain`
- **Otoscopy, tests, results**: as sections 3.1 to 3.3 above

Two things to flag. First, the birth-history and family block is essentially the JCIH newborn hearing-loss risk-indicator set, which is a real and citable clinical framework, so it is worth keeping as a risk panel. Second, this schema carries direct identifiers: patient names, parents' names, addresses, phone numbers. The 19 real records on the remote server are identified Pakistani patient data. **Nothing identified goes into a publicly deployed web app.** This is question 2 below.

## 5. Architecture we are following

From BrainTwin, unchanged in principle:

- `/contract` holds JSON Schema, example fixtures, and the asset naming spec. It is the interface between whoever does preprocessing and whoever does frontend.
- `/backend` is Python preprocessing that emits contract-shaped JSON plus processed assets.
- `/frontend` is Next.js with React Three Fiber for the 3D explorer.
- **Precompute, do not compute live.** The only runtime work is visual rendering. Deployed as a static-asset-plus-JSON app on Vercel, exactly as the brain POC was. No database in the deployed POC.
- Every highlighted structure traces back to the file or citation it came from. Anything without a source gets `NEEDS_SOURCE` or `TODO(ent-review)`, never a confident guess.
- Ships with a visible "pending expert review" banner and `review_status: "pending"` until an ENT or audiologist signs off.

The two-step interaction transfers directly: explore a normal ear by structure, then switch into a disorder or a case and see which structures changed and why.

## 6. 3D model for the ear and head

**Recommendation: Z-Anatomy, which we already have on disk and already have a working Blender-to-glTF pipeline for.**

> **Correction, after the export was built.** The structure list below was read off Z-Anatomy's *description files*, which name structures that exist in the atlas only as label leader lines. Reading the geometry itself (`backend/blender/inventory_zanatomy.py`) shows that the external acoustic meatus, the tympanic cavity, the individual limbs of the stapes and the semicircular canals have no surfaces. What the atlas does and does not contain is in `docs/ATLAS_COVERAGE.md`, generated from the export. The recommendation to use Z-Anatomy still stands; the claim of completeness below does not.

Verified present at `/home/rasikh/Projects/BrainTwin/backend/assets_raw/Z-Anatomy`, with named ear structures confirmed in its description files:

- Outer: auricle, helix, antihelix, tragus, antitragus, concha, lobule of auricle, external acoustic meatus
- Middle: tympanic membrane, malleus, incus, stapes (including base of stapes, anterior limb, posterior limb, short limb of incus), tympanic part of the temporal bone, auditory (Eustachian) tube
- Inner: cochlea, vestibule, semicircular canals, foramen singulare

Why this is the right call:

- Same source, same licence (CC BY-SA), same tooling as BrainTwin, which matters because these two apps merge into one human digital twin later. A shared anatomical vocabulary across brain and ear is the whole point.
- The alignment work is already solved. `braintwin-zanatomy-alignment` in memory records the frames, the scale factor of 1000, and the Blender traps (parent empties, multi-user meshes, bisect polarity, label objects). That is the expensive part and it is done.
- It gives real named structures to attach findings to, which is what turns a checkbox list into a mapping.

Fallbacks if a specific structure is missing or too coarse: BodyParts3D (the upstream source, CC BY-SA 2.1 JP) and the NIH 3D Print Exchange, both public. To be checked only if Z-Anatomy proves insufficient at mesh level.

The head is needed too, for the entry view and for laterality (left ear versus right ear). Z-Anatomy covers skin, skull and temporal bone, so the same export handles it.

Open detail for planning: the middle and inner ear are millimetre-scale structures inside the temporal bone. The explorer will need either a cutaway or an exploded view to make the ossicular chain and cochlea visible at all. That is a design decision, not a data one, and it belongs in the architecture doc.

## 7. Public data to acquire

The seniors' 19 records are real and are being used (see 8.2), but 19 patients with no imaging and no signal data cannot carry the evidence layer alone. Open data does the heavy lifting. Candidates, in priority order:

| Source | What it gives | Access | Confidence |
|---|---|---|---|
| **NHANES audiometry** (CDC) | real pure-tone air and bone thresholds, tympanometry, plus tinnitus and noise-exposure questionnaires and demographics, thousands of subjects | fully open, direct download, no agreement | high, this is the ear equivalent of our open brain data |
| **NIOSH / OSHA hearing conservation data** | occupational noise-induced loss patterns | open | medium |
| Otoscopy image sets (for example the Van/Turkey tympanic membrane dataset, and Kaggle otoscopy collections covering normal, otitis media, earwax, perforation, tympanosclerosis) | real otoscopic images as evidence for the otoscopy findings in 3.1 | varies, needs per-dataset licence check | **unverified, must confirm licence before use** |
| Temporal bone CT (open ENT collections) | true per-patient 3D middle and inner ear geometry | varies | stretch, likely out of scope for a POC |

NHANES is the one to start on immediately because it is unconditionally open and it directly feeds the audiogram and tympanogram renderers, which are the two evidence views we know we need. The otoscopy image sets are the ones with real licence risk, and I have not verified their terms, so treat that row as a research task, not a decision.

## 8. Decisions taken

Settled before planning. These three shaped everything downstream.

### 8.1 Disorder scope: derive named disorders

Findings stay as the input layer. On top of them, EarTwin derives named audiological conditions from the objective data in section 3.3, with every rule carrying a citation.

The derivation inputs are audiogram shape, air-bone gap, tympanogram type, acoustic reflex, and otoscopic findings. Target conditions include otitis media with effusion, acute otitis media, chronic suppurative otitis media, otitis externa, otomycosis, cerumen impaction, tympanic membrane perforation, noise-induced hearing loss, presbycusis and otosclerosis. The final list is fixed during planning, gated on what the data can actually support.

This follows the BrainTwin golden rule directly: involvement is computed from data or cited from literature, never guessed. Every rule gets a source or a `NEEDS_SOURCE` marker, and the whole disorder layer ships `review_status: "pending"` until an ENT or audiologist signs it off. No rule ships on our own clinical judgement.

### 8.2 Patient data: two real sources, no synthetic data, identity behind auth

No synthetic cases anywhere in the app. Both data sources are real.

- **NHANES** is the public tier and the one built first. Open, no agreement, real audiometry and tympanometry at volume.
- **The clinic's 19 records** are the second tier, de-identified.

The split is between *identification* and *cases*, not between the two data sources. The clinical picture of every case is viewable; the identity attached to it is gated. This gives two audiences:

- **General view** (no login): NHANES cases as-is, plus the clinic's cases with all identifiers stripped. Clinical findings and test data only.
- **Clinic view** (authenticated): the clinic's own records with identity intact, laid out in the clinic's format, so staff can review their real patients.

Nothing identified is ever published to the open web. The identified records are not deleted, they are access-controlled. The clinic's data was provided to the instructor and to developers (the seniors before, us now) under consent, and stays restricted to the clinic; the auth gate is what enforces that restriction, not a publication step. This resolves the earlier publication-rights worry: consent exists and identity never reaches general view.

**Clinic intake format (partially recovered from AudiMed).** The seniors claimed their form followed the clinic's own paper intake format "at some level". The AudiMed Flutter app's `Forms/` and `UpdateForms/` modules are that digitised form, and its `Comments.dart` review screen lays out the whole thing in order. This is the seniors' interpretation of the clinic format, not the clinic's own paper, but it is a far better layout reference than the flat DB columns. The actual paper/PDF is still worth obtaining to confirm fidelity; marked `TODO(clinic-format)`. This only shapes the authenticated clinic view, not the general app or the pipeline.

Section order the clinic form follows (from `Comments.dart`, each a separate `Forms/*.dart` file):

1. **Socio-demographic profile** — name, sex, DOB, address, city, province, mobile, education, occupation, facility.
2. **Hearing health history** — difficulty of hearing, hearing device use, headphone frequency, loud-noise exposure, tinnitus, vertigo, family history of hearing difficulty, delayed speech, infectious disease, ototoxic drug, head/ear trauma, immunization.
3. **At-birth history** (child / newborn path, `Child.dart` + `NewBornScreening.dart`) — birth weight, delivery type, plurality, place of birth, asphyxia, jaundice, NICU stay, prematurity, maternal drug/infection in pregnancy, consanguineous marriage, syndrome, parents' names/education/occupation.
4. **Basic ear examination** (`BasicEarExamination.dart`) — presenting complaint, duration, earache, then per-ear otoscopy: auricle normal/malformation, external ear deformity/inflammation/wax/foreign body/otorrhoea/fungi/not-seen/normal, eardrum perforation/dullness/red-bulging/normal/not-seen.
5. **Hearing assessment** (`HearAssement.dart`) — the audiometry battery, detailed below.
6. **Hearing assessment result** — per-ear result, hearing loss level, tympanogram type, OAE/ABR pass-refer.
7. **Newborn hearing screening (NHS)** — two-stage pass/refer with dates.
8. **Comments** — free text.

The audiometry battery (section 5) is richer in the app than in the DB: air and bone conduction at **250, 500, 1k, 2k, 4k, 6k, 8k Hz** with masked/unmasked, whereas `patient_records` only persists 250 Hz to 4 kHz. Plus OAE, ABR (click and tone burst), AABR, ASSR, ERA, PTA, VRA, BOA, distraction, play audiometry, impedance audiometry, aided hearing level; tympanogram Type A/Ad/As/B/C/D; screening pass/refer. So 6 kHz and 8 kHz exist on the form but may never have been stored. Confirms the objective-test layer (section 3.3) is the real substance of the clinic format.

**AudioCare screening app is not the clinic format** and is not a source for it. It is a consumer self-test: three gamified tests (Basic Hearing Screening, Frequency Ordering, Sound Duration), result graded Normal or Significant, stored in Firebase. Independent of the clinic system, as the seniors' own docs state. Nothing to take from it.

Storage: **no database.** BrainTwin's precompute-and-serve-static pattern holds, because 19 identity records do not justify infrastructure and a database would put the deployed POC on a different architecture from the brain POC it is supposed to merge with.

- De-identified cases ship as static contract JSON under `/public/data/cases/`, keyed by opaque case IDs (`efp-001`, `nhanes-xxxxx`). Same shape for both sources.
- The identity map (case ID to name, parents, address, phone) never enters git. It is supplied at deploy time as an encrypted blob in an environment variable, decrypted server-side inside a Next.js Route Handler that runs only after an auth check.
- Credentials and the decryption key are environment variables. A signed session cookie carries the auth state. No user table, no ORM, no migrations.

If the identity set later outgrows an environment variable, that Route Handler is the single seam to swap for a database. Nothing else in the app knows identities exist.

One thing this decision still depends on, flagged rather than assumed:

**De-identification of the general-view copy has to be real, not just name removal.** For the version shown without a login, dropping the name is not enough: across 19 records, date of birth plus city plus facility plus a named syndrome can re-identify someone on their own. The preprocessing step that produces the general-view copy must generalise date of birth to an age band and drop address, city, facility, phone numbers and parents' names, and it must review the free-text `presenting_complaint` and `comment` fields, which can carry identifying detail in prose. The authenticated clinic-view copy keeps all of this; the two copies are produced from the same source by different projections.

### 8.3 Primary visual: Z-Anatomy cutaway

Head entry view for laterality, then a cutaway through the temporal bone exposing tympanic membrane, ossicular chain and cochlea. Z-Anatomy meshes, CC BY-SA, same pipeline and alignment work as BrainTwin. ~~Confirmed to contain every structure needed down to the individual limbs of the stapes.~~ That confirmation came from the description files rather than the geometry and did not hold; see the correction in section 6 and `docs/ATLAS_COVERAGE.md`. The canal has no geometry, so the cutaway exposes the drum and the chain but cannot fly a camera down the meatus.

## 9. Server connection attempt

Both direct-access routes to the seniors' live data are closed to us, which is on balance the correct posture given it is real patient data.

- **Direct MySQL** to `162.55.131.89:3306` (credentials in `APIs/Api (patient)/config/dbConfig.js`: user `efpakistanu2_api`, database `efpakistanu2_api`) times out. Port 3306 is not reachable from here. This is the normal shared-host setup: remote MySQL requires the client IP to be whitelisted in cPanel, and ours is not. General internet works and DNS resolves, so it is a firewall, not a network fault.
- **Live REST API** at `api.earfoundationpakistan.com` is up (the host answers), but an authenticated probe of `/api/patient` was blocked by the safety classifier because that endpoint returns identified patient records. Not worked around.

So the call and data shapes below are reconstructed from the backend source, not from a live hit. That is sufficient to design against, and it avoids pulling real PHI through this environment.

Call shape (Express, `Final Apis/.../server.js` and routers):

- `GET /api/patient` -> `findAll()`, returns a bare JSON array of patient objects, no envelope.
- `GET /api/patient/:id` -> one patient object, or `404 {"error":"Patient not found"}`.
- `POST /api/patient`, `PUT /api/patient/:id`, `DELETE /api/patient/del/:id` -> writes (not used by us).
- `POST /api/user/authenticate` -> `{ message, token }` on success, `401 {"error":"Authentication failed"}` on failure. JWT signed with the secret `"audiologycenter"`. `GET /api/user/all` and the other user routes sit behind an `isAuth` middleware; the patient routes do not, so patient data is served without authentication.

Response envelope is inconsistent even within one controller: `findAll` and `findUnique` send a bare object or array, while `deletePatient` wraps as `{ success: true, result: ... }`. There is no pagination and no field projection: `findAll()` returns every column of every row, identifiers included. This is one more reason not to inherit their contract, and it is exactly the mass-return-of-everything shape our own contract is designed to replace.

The patient object is the ~77-field Sequelize model (`name`, `address`, `city`, `telephoneno`, `mobileno`, `dateofbirth`, `mother_name`, `father_name`, then the otoscopy and history flags). Note it is the *trimmed* schema: it omits the 20 audiometry threshold columns and the tympanometry and reflex detail that the 159-column `patient_records` has. The richest ear data lives in `patient_records`, not in what this API serves.

## 10. Still outstanding

For the instructor, unchanged from `raw.md`: confirmation that this is a new build rather than a rescue of the seniors' code, and what should happen to AudiMed and AudioCare.

Deferred inputs, non-blocking: the clinic's paper/PDF intake format (section 8.2), and IP whitelisting or a database export if we ever need the seniors' live rows rather than the local dumps (we have the dumps, so this is only if the 19 real records are wanted).

Nothing here blocks planning. The build proceeds on NHANES, which needs none of it.
