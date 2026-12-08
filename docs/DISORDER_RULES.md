# Disorder derivation rules

The seniors' project mapped 17 clinical findings and zero disorders. EarTwin keeps those findings as an input layer and derives named conditions on top of them. This document is the rule set that does that derivation.

Every rule here is the sole authority for how a disorder gets attached to a case. The backend implements exactly these rules, the case file records which rule fired and on which values, and the UI shows that provenance. Nothing assigns a disorder any other way, and in particular no disorder is ever assigned from the model's or a developer's clinical judgement.

Status: **every rule in this document is `review_status: "pending"`.** None has been reviewed by an ENT or an audiologist. The thresholds marked `TODO(ent-review)` are the ones where published sources disagree or where I could not verify a specific number, and they are the first thing to put in front of a reviewer.

## How a rule is defined

Each rule is a record in `contract/fixtures/rules.json` with this shape:

```json
{
  "rule_id": "R02-ome",
  "disorder_id": "otitis-media-effusion",
  "sources": ["nhanes", "clinic"],
  "required_inputs": ["tympanogram_type", "ear_canal_volume", "otoscopy_perforation"],
  "logic": "tympanogram_type == 'B' AND ear_canal_volume within age-normal range AND NOT otoscopy_perforation",
  "confidence": "moderate",
  "citations": ["PMID:5455571", "PMID:26832942"],
  "caveat": "Tympanometry infers effusion, it does not visualise it. Pneumatic otoscopy is the reference standard and NHANES does not perform it.",
  "review_status": "pending"
}
```

Four fields carry most of the weight.

**`sources`** is which data source can supply the rule's inputs, `nhanes` or `clinic`. It is **not** the same axis as a case's publication tier, and keeping them separate matters. The clinic's 19 records are published on the *public* tier once de-identified, but they still carry bone conduction, because de-identification removes identity and not measurements. So a clinic-source rule such as R11 or R12 runs perfectly well on a case that anyone can see without logging in. Where this document says "clinic source only" it means the measurement is unavailable in NHANES, never that the result is hidden behind auth.

**`required_inputs`** is what makes the source split work. A rule declares the measurements it needs. If a case is missing any of them the rule does not fire and does not fail; the engine records `INSUFFICIENT_INPUT` for that rule on that case. A rule never substitutes a weaker proxy for a missing input.

**`confidence`** is one of `high`, `moderate`, `low`. `high` means the rule keys on a direct observation of the thing itself (otoscopy saw impacted cerumen). `moderate` means it keys on a well-established indirect measure (a flat tympanogram implies effusion). `low` means the pattern is suggestive and the rule is explicitly labelled as such in the UI. Nothing in EarTwin is presented as a diagnosis at any confidence level.

**`citations`** is never empty. A rule with no source carries the literal string `NEEDS_SOURCE` and does not ship until it is resolved.

## Strict, recorded and demonstration modes (added 2026-11-30, recorded mode 2026-12-03)

The clinic build has three modes, chosen with `build_clinic_tier.py --mode`:

- **Strict** (the default) is this document exactly.
- **Recorded** adds only the stand-ins that rest on an answer the clinic itself wrote on the
  form: its tympanogram type label and its audiologist's loss type.
- **Demonstration** (`--mode approximate`, or the older `--approximate`) also adds the stand-ins
  that are this code's own inference.

The stand-ins exist so the clinic can see what the rule set could do with the data it already
holds. They are a proposal to the clinic, not a reviewed result.

| Rule | Stands in for | With | Kind | Runs in | Confidence |
|---|---|---|---|---|---|
| R02 | canal volume | intact drum on otoscopy and no "perforation" tympanogram code | recorded | recorded, demonstration | low |
| R04 | peak pressure | the type C label itself, which Jerger defines by a negative peak | recorded | recorded, demonstration | low |
| R12 | a complete bone conduction audiogram | the loss type the clinic's audiologist recorded | recorded | recorded, demonstration | low |
| R08 | otorrhoea duration | history field "yes (discharging ear)" | inferred | demonstration | low |
| R09, R10 | 3 kHz threshold | the Coles notch looked for at 4 and 6 kHz only | inferred | demonstration | low |
| R11 | a verified Carhart notch source | a provisional 10 dB dip at 2 kHz in bone conduction | inferred | demonstration | low |

Every finding produced this way carries `fired_on.approximation`, a sentence saying what was
stood in for, and the case carries `evaluation_mode` (`strict`, `recorded` or `approximate`).
The UI shows both. Outside demonstration mode R08 and R11 record
`runs-only-in-demonstration-mode` as their reason, so nothing reads as a negative finding.
NHANES evaluation is identical in every mode.

**Measured on the Audimed export (3,131 cases, as of 2026-11-03), counts only:**

| | Cases with a finding | Cases that light up the model |
|---|---|---|
| Before this change | 130 | 130 |
| Strict | 1,764 | 1,764 |
| Recorded (2026-12-03) | 2,543 | 2,543 |
| Demonstration | 2,566 | 2,566 |

R12's computed type agrees with the loss type the clinic's audiologist recorded on **2,480 of
3,071 ears (81%)**. The largest disagreement is computed mixed against recorded sensorineural
(282 ears), which is the air-bone gap threshold question below put as a number. Of the 565
cases still without a finding, 290 have normal hearing in both ears and 194 have no audiogram
numbers at all (mostly infants, whose OAE and ABR results the form does not store).

### Audimed fields now read

`ear_pain` is a structured field (normal, right, left, both), not free text, so R05 and R06 have
per-ear otalgia. The drum field's "dullness" and "red/bulging" options, the tympanogram list's
"perforation" option, `glue_ear_ome`, and the audiologist's own `hearing_loss_*`, `result_ear_*`
and `screening_refer_*` are converted too; the last three are kept under `clinic_record` and are
never presented as computed. Wax, fungi, OAE and ABR result fields are empty on every row.

## What each source can actually measure

This table is the constraint that shapes everything below. It was verified against the CDC codebooks, not assumed.

| Input | NHANES 2017 to 2020 | Clinic export (19 records) |
|---|---|---|
| Air conduction thresholds | yes, 500 Hz to 8 kHz (`AUXU500R` … `AUXU8KL`) | yes, 250 Hz to 4 kHz |
| **Bone conduction thresholds** | **no, in no cycle from 1999 to 2020** | yes, 250 Hz to 4 kHz |
| **Air-bone gap** | **not computable** | computable, 250 Hz to 4 kHz |
| Tympanogram type | yes (`AUATYMTR`, `AUATYMTL`) | yes, types A, Ad, As, B, C |
| Tympanometric detail | yes: pressure, canal volume, width, compliance | type only |
| Acoustic reflex | yes (`P_AUXAR`, reflex detected per level per ear) | yes, present / absent |
| Otoscopy | screening only: cerumen, impacted cerumen, collapsed canal, other abnormality | full: auricle, canal, drum, per finding |
| Symptoms and history | yes, questionnaire (`P_AUQ`) | yes, structured intake |
| Age | yes, banded | yes, from DOB |

### The bone conduction problem

NHANES performs **pure tone air conduction audiometry only**. This was confirmed in the codebooks for 1999 to 2000 (AUX1), 2003 to 2004 (AUX_C) and 2017 to 2018 (AUX_J), which between them span every audiometry cycle NHANES has run. There is no bone conduction variable anywhere in the series.

The air-bone gap is the single measurement that separates conductive from sensorineural hearing loss. Losing it on NHANES has three consequences, and they are the reason this document is structured around `required_inputs`:

1. Rules that need an air-bone gap (otosclerosis, conductive versus sensorineural classification, perforation with a measured gap) are **clinic source only**.
2. NHANES separates middle ear from inner ear problems **indirectly**, using tympanometry and acoustic reflex, which measure middle ear mechanics without reference to bone conduction. This is weaker, and every NHANES-source rule that relies on it says so in its `caveat`.
3. NHANES cannot be used to validate the clinic source's air-bone gap rules, because it has no ground truth for them. That is a limitation to state to the instructor, not to paper over.

### The NHANES otoscopy caveat

NHANES otoscopy is described in the codebook as "a brief otoscopic screening (physical) exam of the ear canals and eardrums to identify abnormalities" that would require modified testing or referral. It is not a diagnostic otoscopy. It has checkbox categories for excessive cerumen, impacted cerumen, collapsing canals, and a free "other abnormality" with a small comment code list. It has **no category for bulging, retraction, dullness, inflammation or effusion**.

So NHANES cannot see the otoscopic signs that define acute otitis media and otitis externa. Those rules are clinic source only, and it is a data limitation rather than a design choice.

### How rare the rare findings are

Counts from the 2017 to 2020 file, both ears, out of 4,778 examined:

| Finding | Left | Right |
|---|---|---|
| Excessive cerumen | 815 | 831 |
| Impacted cerumen | 55 | 48 |
| Collapsing ear canal | 7 | 10 |
| Possible perforated eardrum | 3 | 2 |
| Growth or foreign body in canal | 1 | 1 |

The disorder catalog's case counts are bounded by these numbers. A disorder with five candidate cases ships as five cases. It is not padded, and it is not supplemented with synthetic examples.

## Derived quantities

Computed by the backend before any rule runs. Each is stored on the case so the UI can show the number the rule fired on.

**PTA4**, the four-frequency pure tone average, is the mean of the air conduction thresholds at 500, 1000, 2000 and 4000 Hz, per ear. This is the average the WHO grades are defined on.

**High-frequency average** is the mean at 4000, 6000 and 8000 Hz. Computed on both sources; on a clinic ear missing any of the three it is null.

**Audiogram configuration** is one of `flat`, `sloping`, `rising`, `notched`. `sloping` when the high-frequency average exceeds the low-frequency average (500, 1000, 2000 Hz) by 15 dB or more. `TODO(ent-review)` on the 15 dB boundary, which is conventional rather than sourced.

**Notch**, per the Coles criteria below, is a threshold at 3, 4 or 6 kHz that is 10 dB or more worse than the thresholds at the preceding frequencies, with recovery at 8 kHz.

**Air-bone gap**, clinic source only, is the air conduction threshold minus the bone conduction threshold at the same frequency and ear. A gap is called significant at 15 dB or more at two or more frequencies. `TODO(ent-review)` on both the 15 dB and the two-frequency boundary; published sources use 10 dB and 15 dB about equally.

**WHO grade** from PTA4, per the World Report on Hearing 2021: normal below 20 dB, mild 20 to 34, moderate 35 to 49, moderately severe 50 to 64, severe 65 to 79, very severe 80 to 94, complete or total at 95 and above. Note this replaced the older 25 dB normal boundary, so it disagrees with pre-2021 literature by design.

## The rule table

`Source` is which data source can supply the rule's inputs. `Conf` is the confidence class.

| Rule | Disorder | Source | Conf | Fires on |
|---|---|---|---|---|
| R01 | Cerumen impaction | nhanes, clinic | high | otoscopy records impacted cerumen |
| R02 | Otitis media with effusion | nhanes, clinic | moderate | type B tympanogram, normal canal volume, no perforation |
| R03 | Tympanic membrane perforation | nhanes, clinic | moderate | type B tympanogram with abnormally large canal volume, or otoscopy records perforation |
| R04 | Eustachian tube dysfunction | nhanes, clinic | moderate | type C tympanogram, middle ear pressure at or below -100 daPa |
| R05 | Acute otitis media | clinic | moderate | bulging or red drum plus otalgia of recent onset |
| R06 | Otitis externa | clinic | moderate | canal inflammation plus otalgia |
| R07 | Otomycosis | clinic | low | otoscopy records fungal appearance in the canal |
| R08 | Chronic suppurative otitis media | clinic | moderate | persistent perforation plus otorrhoea plus history of chronic infection |
| R09 | Noise-induced hearing loss | nhanes, clinic | low | high-frequency notch at 3, 4 or 6 kHz with recovery at 8 kHz, plus sufficient noise exposure history |
| R10 | Age-related hearing loss | nhanes, clinic | low | age 60 or over, symmetric sloping high-frequency loss, type A tympanogram, no notch |
| R11 | Otosclerosis | clinic | low | significant air-bone gap, bone conduction dip maximal at 2 kHz, type A or As tympanogram, absent reflexes (demonstration mode only) |
| R12 | Loss type classification | clinic | moderate | air-bone gap present, absent or partial; reported as R12-conductive, R12-sensorineural or R12-mixed, each with its own anatomy |
| R13 | Loss type surrogate | public | low | tympanogram type and reflex status, no air-bone gap available |

Thirteen rules covering ten named disorders plus two classification rules. Nine of the thirteen run on NHANES data, which is the source that ships first.

## Rule detail

### R01, cerumen impaction

Fires when otoscopy directly records impacted cerumen. On NHANES that is `AUXROIMC == 1` or `AUXLOIMC == 1`. On the clinic export it is `external_ear_wax_*`.

Confidence is `high` because this is a direct visual observation of the condition itself, not an inference. It is the only NHANES-source rule that gets `high`.

Where an elevated air conduction threshold accompanies the finding, the case records it as an associated conductive-pattern elevation, not as proof of causation. Cerumen has to occlude substantially before it moves thresholds, and the guideline is explicit that the presence of cerumen is not by itself impaction.

Citation: Schwartz et al. 2017, AAO-HNS clinical practice guideline update on earwax and cerumen impaction, `DOI:10.1177/0194599816671491`.

Caveat: NHANES distinguishes "excessive" from "impacted" cerumen and only the impacted flag fires this rule. The 815 and 831 excessive-cerumen ears are not cerumen impaction cases.

### R02, otitis media with effusion

Fires on a type B tympanogram with a canal volume inside the age-normal range and no recorded perforation. A flat tympanogram means the middle ear system is not moving; a normal canal volume means the probe is sealed against an intact drum, so the immobility is fluid behind the drum rather than a hole in it.

NHANES inputs: `AUATYMTR` or `AUATYMTL` equal to type B, `AUXTPVR` or `AUXTPVL` for canal volume, and the absence of a perforation code in `AUDROABC` or `AUDLOABC`. Clinic export: tympanogram type plus `ear_drum_perforation_*`.

Citations: Jerger 1970, the tympanogram type classification, `PMID:5455571`. Rosenfeld et al. 2016, AAO-HNS clinical practice guideline update on otitis media with effusion, `PMID:26832942`. Margolis and Heller 1987, screening tympanometry criteria for medical referral, `PMID:3632475`, for the normative framework.

`TODO(ent-review)` on the canal volume normal range. Margolis and Heller give static admittance 90 percent ranges of 0.27 to 1.38 mmho for adults and 0.22 to 0.81 mmho for preschool children, which I have verified. I could not verify their equivalent ear canal volume bounds, and the bounds are strongly age-dependent, so the numeric cutoff is left for a reviewer to set rather than guessed at here.

Caveat, and it is a real one: tympanometry infers effusion, it does not see it. The AAO-HNS guideline's reference standard for diagnosing OME is pneumatic otoscopy, which neither source performs. The UI must say "tympanometric pattern consistent with middle ear effusion", never "this patient has OME".

### R03, tympanic membrane perforation

Two independent paths, either of which fires the rule.

The tympanometric path is a type B tympanogram with a canal volume above the age-normal upper bound. A flat trace with a large measured volume means the probe is measuring the middle ear space as well as the canal, which happens when the drum is open. The same pattern is produced by a patent ventilation tube, which the rule cannot distinguish and which the caveat states.

The otoscopic path is a direct observation: `AUDROABC == 1` or `AUDLOABC == 1` on NHANES, which is the "possible perforated eardrum" comment code, or `ear_drum_perforation_*` on the clinic export.

Citations: Jerger 1970, `PMID:5455571`. Margolis and Heller 1987, `PMID:3632475`.

`TODO(ent-review)` on the large-volume cutoff, for the same reason as R02.

Caveat: NHANES codes this as "possible" perforated eardrum, in a screening exam, in 3 left and 2 right ears. The word "possible" belongs in the UI.

### R04, Eustachian tube dysfunction

Fires on a type C tympanogram, meaning a mobile drum with the compliance peak shifted to negative pressure. NHANES uses `AUATYMTR` or `AUATYMTL` for the type and `AUXTMEPR` or `AUXTMEPL` for the peak pressure. The rule requires peak pressure at or below -100 daPa.

Citation: Jerger 1970, `PMID:5455571`.

`TODO(ent-review)` on the -100 daPa boundary. Published cutoffs range from -100 to -200 daPa and there is no single accepted value; -100 is the more inclusive choice and will over-call.

Caveat: negative middle ear pressure is common, often transient, and frequently of no clinical significance. This is presented as a finding, not a disorder, and it is grouped under "middle ear pressure abnormality" in the UI rather than being announced as a diagnosis.

### R05, acute otitis media

**Clinic source only.** The AAP guideline's diagnostic criteria require moderate to severe bulging of the tympanic membrane, or new onset otorrhoea not attributable to otitis externa, or mild bulging with recent onset otalgia. NHANES otoscopy has no bulging category, so NHANES cannot evaluate this rule at all and records `INSUFFICIENT_INPUT`.

Clinic inputs: `ear_drum_red_bulging_*`, `ear_pain`, `complaint_duration`, `discharging_ear`.

Citation: Lieberthal et al. 2013, AAP and AAFP clinical practice guideline on the diagnosis and management of acute otitis media, Pediatrics 131(3):e964 to e999, `PMID:23439909`.

Caveat: the guideline scope is children aged 6 months through 12 years. Applying these criteria to adult records is outside the source's scope and the rule must record that when the case is an adult.

### R06, otitis externa

**Clinic source only.** Fires on recorded canal inflammation together with otalgia. Clinic inputs: `external_ear_inflammation_*`, `ear_pain`.

Citation: Rosenfeld et al. 2014, AAO-HNS clinical practice guideline on acute otitis externa, `DOI:10.1177/0194599813517083`; executive summary `PMID:24492208`.

Caveat: the guideline defines acute otitis externa as diffuse inflammation of the canal, typically with rapid onset and tenderness on tragal pressure. The clinic schema records inflammation as a single boolean with no tenderness field, so the rule is firing on a coarser signal than the guideline describes.

### R07, otomycosis

**Clinic source only.** Fires on `external_ear_fungi_*`.

Citation: `NEEDS_SOURCE`. There is no major society clinical practice guideline for otomycosis comparable to the AAO-HNS documents cited above, and I did not find one to cite. This rule does not ship until an ENT supplies a reference or confirms that the otoscopic finding alone is sufficient for the label.

Confidence is `low` and the rule is currently blocked on the missing citation.

### R08, chronic suppurative otitis media

**Clinic source only.** Fires on a persistent perforation plus otorrhoea plus a history of chronic infection: `ear_drum_perforation_*`, `discharging_ear`, `chronic_ear_infections`.

Citation: `NEEDS_SOURCE`. The usual reference is the WHO 2004 report on chronic suppurative otitis media, which defines it by a persistent perforation with discharge over a stated duration. I have not verified that document's exact title, date or duration criterion, so it is not cited here as though I had. The duration threshold in particular, commonly given as two or six weeks, must come from a verified source before this rule ships.

Caveat: the clinic schema has no duration field for otorrhoea, so even with a verified source the duration criterion may not be evaluable. If it is not, the rule is either dropped or relabelled as "perforation with active discharge", which is what the data actually supports.

### R09, noise-induced hearing loss

Runs on both sources, because it needs only air conduction, which is what NHANES has.

The Coles, Lutman and Buffin guidelines define three requirements: R1, a high-frequency hearing impairment; R2, a potentially hazardous amount of noise exposure; R3, an identifiable high-frequency audiometric notch or bulge. The audiometric criterion is a threshold at 3, 4 or 6 kHz that is 10 dB or more worse than at the preceding frequencies.

NHANES inputs: `AUXU1K1R` through `AUXU8KL` for the notch, and the noise exposure items in `P_AUQ` for R2. Clinic export: the air thresholds (the form has 4, 6 and 8 kHz but no 3 kHz column) plus `loud_noise_exposure` and `loud_noise_frequency`.

Citation: Coles, Lutman and Buffin 2000, guidelines on the diagnosis of noise-induced hearing loss for medicolegal purposes, Clinical Otolaryngology and Allied Sciences 25(4):264 to 273, `PMID:10971532`.

Confidence is `low`, and the reason matters. These are **medicolegal criteria for adjudicating individual compensation claims**, being applied here to a cross-sectional screening dataset with no occupational history verification and no serial audiograms. That is not what they were written for. The UI label is "audiometric pattern consistent with noise exposure", and the case records that the criteria were applied outside their intended setting.

Second caveat: the clinic form has no 3 kHz column, so the full notch cannot be evaluated on the clinic export and `notch` is null there. In demonstration mode the notch is looked for at 4 and 6 kHz only (`notch_without_3k`, which still checks recovery at 8 kHz), and the finding records that it did. An earlier version of this section said the clinic records stop at 4 kHz; that was wrong. Counted over the clinic build on 2026-12-08, 2,789 ears carry a 6 kHz threshold and 4,170 an 8 kHz one.

### R10, age-related hearing loss

Fires on age 60 or over, a symmetric sloping high-frequency loss, a type A tympanogram, and no notch. The notch exclusion is what separates this from R09, and the two rules are deliberately mutually exclusive.

NHANES is well suited to this: NHANES 2017 to 2020 eligibility is ages 6 to 19 and 70 and over, so the 70 and over group is a large, clean population for this rule.

Citation: `NEEDS_SOURCE`. The standard reference is Gates and Mills, "Presbycusis", in The Lancet in 2005, but I have not verified its volume, pages or PMID and will not cite it as though I had. More importantly, presbycusis is a diagnosis of exclusion defined by the absence of other causes rather than by a threshold rule, so a reviewer needs to confirm that a rule-based derivation is defensible at all here.

Confidence is `low`. Age plus a sloping loss is a pattern, not a diagnosis, and every other cause of high-frequency loss produces the same audiogram.

### R11, otosclerosis

**Clinic source only**, because it needs bone conduction.

Fires on a significant air-bone gap with a bone conduction dip maximal at 2 kHz, the Carhart notch, together with a type A or As tympanogram and absent acoustic reflexes. The 2 kHz bone conduction dip is a mechanical artefact of stapes fixation rather than true cochlear loss, which is what makes it specific.

Clinic inputs: air and bone thresholds at 250 Hz to 4 kHz, tympanogram type, acoustic reflex.

Citation: `NEEDS_SOURCE`. The Carhart notch is attributed to Carhart's 1950 work on clinical bone conduction audiometry, which I have not verified. Do not ship this rule on an unverified attribution.

Confidence is `low`, and this rule is the most likely of the thirteen to be cut. There are 19 clinic records total; otosclerosis is unlikely to appear in them, and a rule that never fires is better dropped than kept for completeness.

### R12, loss type classification, clinic source

Not a disorder, a classification that other rules and the UI depend on.

- Conductive: significant air-bone gap with bone conduction thresholds in the normal range.
- Sensorineural: no significant air-bone gap, with both air and bone elevated together.
- Mixed: significant air-bone gap with bone conduction also elevated.
- Normal: PTA4 below the WHO 20 dB boundary in both ears.

Citation: World Health Organization, World Report on Hearing, 2021, for the grade boundaries. `TODO(ent-review)` on the air-bone gap significance threshold, as described under derived quantities.

### R13, loss type surrogate, NHANES source

The NHANES replacement for R12, since it has no air-bone gap. It infers middle ear involvement from mechanics rather than from bone conduction.

- Middle ear involvement likely: abnormal tympanogram, type B or C, or absent acoustic reflex, together with elevated air conduction thresholds.
- Middle ear involvement unlikely: type A tympanogram with present acoustic reflexes and elevated air conduction thresholds, which points at the cochlea or beyond.
- Indeterminate: everything else.

Citation: Jerger 1970, `PMID:5455571`.

Confidence is `low` and the output vocabulary is deliberately hedged. This rule outputs "middle ear involvement likely" and never "conductive hearing loss", because conductive is a term defined by the air-bone gap and NHANES does not have one. Keeping the two vocabularies distinct is what stops the weaker inference from being read as the stronger one.

## What we deliberately do not derive

Recorded so that the absences read as decisions rather than oversights.

- **Ménière's disease, vestibular schwannoma, sudden sensorineural hearing loss.** All need history, serial audiograms or imaging that neither source has. The clinic schema has a `vertigo_history` boolean, which is nowhere near sufficient.
- **Auditory neuropathy spectrum disorder.** Needs OAE present with ABR absent. The clinic schema has both fields but the 19 records are unlikely to contain a case, and a rule that cannot be exercised is not worth shipping.
- **Congenital and syndromic hearing loss.** The clinic schema carries the JCIH newborn risk indicator set, which is a real and citable framework, and it is worth surfacing as a **risk panel** rather than as a derived disorder. Risk indicators indicate risk; they do not diagnose. That distinction is the whole point of keeping it out of the rule table.
- **Any laterality claim beyond left and right.** Both sources record per-ear data and nothing finer.

## Review process

The rule set does not ship without these steps, in this order.

1. Resolve the four `NEEDS_SOURCE` markers: R07 otomycosis, R08 chronic suppurative otitis media, R10 age-related hearing loss, R11 otosclerosis. A rule with no citation does not ship, and dropping the rule is an acceptable resolution.
2. Have an ENT or audiologist set the `TODO(ent-review)` numeric thresholds: canal volume normal ranges by age, the type C pressure cutoff, the air-bone gap significance threshold, the sloping configuration boundary.
3. Have the reviewer confirm the confidence class and the UI wording for each rule, since the wording is what carries the hedge.
4. Run the rule set over both sources and review the cases where more than one rule fires on the same ear. Overlaps are expected, R02 and R03 in particular, and the resolution order needs to be a decision rather than an accident of evaluation order.
5. Only then flip `review_status` from `pending` and remove the banner.

## Citations

Verified references, with the identifier confirmed against the source.

| Key | Reference |
|---|---|
| `PMID:5455571` | Jerger J. Clinical experience with impedance audiometry. Archives of Otolaryngology. 1970;92(4):311-324. `DOI:10.1001/archotol.1970.04310040005002` |
| `PMID:3632475` | Margolis RH, Heller JW. Screening tympanometry: criteria for medical referral. Audiology. 1987. |
| `PMID:26832942` | Rosenfeld RM, Shin JJ, Schwartz SR, et al. Clinical practice guideline: otitis media with effusion (update). Otolaryngology Head and Neck Surgery. 2016;154(1 Suppl):S1-S41. `DOI:10.1177/0194599815623467` |
| `PMID:23439909` | Lieberthal AS, Carroll AE, Chonmaitree T, et al. The diagnosis and management of acute otitis media. Pediatrics. 2013;131(3):e964-e999. `DOI:10.1542/peds.2012-3488` |
| `PMID:24492208` | Rosenfeld RM, Schwartz SR, Cannon CR, et al. Clinical practice guideline: acute otitis externa. Otolaryngology Head and Neck Surgery. 2014;150(1 Suppl). `DOI:10.1177/0194599813517083` |
| `PMID:10971532` | Coles RRA, Lutman ME, Buffin JT. Guidelines on the diagnosis of noise-induced hearing loss for medicolegal purposes. Clinical Otolaryngology and Allied Sciences. 2000;25(4):264-273. |
| `DOI:10.1177/0194599816671491` | Schwartz SR, Magit AE, Rosenfeld RM, et al. Clinical practice guideline (update): earwax (cerumen impaction). Otolaryngology Head and Neck Surgery. 2017;156(1 Suppl):S1-S29. |
| `WHO:2021` | World Health Organization. World Report on Hearing. Geneva: WHO; 2021. Hearing loss grades. |

Public health pages, read 2026-11-30, cited for **where in the ear** a finding sits (the anatomy
links in `contract/fixtures/disorders.json`) and as `URL:` citations. Each quote is verbatim.

| Key | Page | Quote |
|---|---|---|
| `URL:https://www.cdc.gov/hearing-loss-children/about/types-of-hearing-loss.html` | CDC, Types of Hearing Loss (dated May 15, 2024) | conductive: "caused by something that stops sounds from getting through the outer or middle ear"; sensorineural: "a problem in the way the inner ear or hearing nerve works"; mixed: "includes both a conductive and a sensorineural hearing loss" |
| `URL:https://medlineplus.gov/ency/article/003044.htm` | MedlinePlus, Hearing loss (reviewed 4/29/2026) | "Conductive hearing loss (CHL) occurs because of a mechanical problem in the outer or middle ear." |
| `URL:https://medlineplus.gov/ency/article/001038.htm` | MedlinePlus, Ruptured eardrum (reviewed 4/29/2026) | "A ruptured eardrum is an opening or hole in the eardrum." |
| `URL:https://medlineplus.gov/ency/article/001064.htm` | MedlinePlus, Ear barotrauma (reviewed 4/29/2026) | "The eustachian tube is the connection between the middle ear and the back of the nose and upper throat." |
| `URL:https://medlineplus.gov/ency/article/000619.htm` | MedlinePlus, Ear infection - chronic (reviewed 1/1/2025) | "involves a hole in the eardrum (perforation) that does not heal." |
| `URL:https://www.nidcd.nih.gov/health/age-related-hearing-loss` | NIDCD, Age-Related Hearing Loss (updated March 17, 2023) | "changes in the inner ear that can affect hearing are common." |
| `URL:https://www.nidcd.nih.gov/health/otosclerosis` | NIDCD, Otosclerosis (updated March 16, 2022) | "Otosclerosis is most often caused when one of the bones in the middle ear, the stapes, becomes stuck in place." |
| `URL:https://www.nidcd.nih.gov/health/noise-induced-hearing-loss` | NIDCD, Noise-Induced Hearing Loss (updated April 16, 2025) | "These sounds can damage sensitive structures in the inner ear and cause noise-induced hearing loss (NIHL)." |

These cite the anatomy and the condition. They do not cite any rule's numeric thresholds, which
stay `TODO(ent-review)`. Every anatomy link still carries `review_status: pending`.

Unresolved, blocking the rules named:

| Marker | Blocks | What is needed |
|---|---|---|
| `NEEDS_SOURCE` | R07 otomycosis | any citable diagnostic criterion |
| `TODO(ent-review)` | R08 chronic suppurative otitis media | the WHO definition with its otorrhoea duration criterion; MedlinePlus now cites the anatomy, and the rule runs in demonstration mode only |
| `TODO(ent-review)` | R10 age-related hearing loss | confirmation that a rule-based derivation is defensible; NIDCD now cites the anatomy |
| `NEEDS_SOURCE` | R11 otosclerosis | verified source for the Carhart notch; NIDCD now cites the stapes, and the rule runs in demonstration mode only |

## Plain-language descriptions

Added 2026-12-08. The text a doctor reads about each part of the ear (`backend/blender/structure_descriptions.py`, written into `structures.json`) and about each condition (`description` and the anatomy notes in `contract/fixtures/disorders.json`) is written in plain words from the wording of the page cited next to it. Every page below was read on 2026-12-08. All of it is pending ENT review, and signed-in staff can correct any of it in the app (`ARCHITECTURE.md`, "Clinician edits").

| Source | Page date | Used for |
|---|---|---|
| MedlinePlus 000979, Ear wax | reviewed 4/29/2026 | cerumen impaction |
| MedlinePlus 007010, Otitis media with effusion | reviewed 7/31/2024 | otitis media with effusion |
| MedlinePlus 001038, Ruptured eardrum | reviewed 4/29/2026 | tympanic membrane perforation |
| MedlinePlus 001064, Ear barotrauma | reviewed 4/29/2026 | Eustachian tube dysfunction; the auditory (Eustachian) tube |
| MedlinePlus 000638, Ear infections in children, acute | reviewed 1/1/2025 | acute otitis media |
| MedlinePlus 000622, Swimmer's ear | reviewed 7/22/2026 | otitis externa |
| MedlinePlus 000619, Ear infection, chronic | reviewed 1/1/2025 | chronic suppurative otitis media |
| MedlinePlus 003044, Hearing loss | reviewed 4/29/2026 | sensorineural hearing loss |
| CDC, Types of hearing loss | May 15, 2024 | loss type, conductive and mixed hearing loss; the hearing nerve link for sensorineural and mixed loss |
| NIDCD, How do we hear? | March 16, 2022 | auricle, eardrum, malleus, incus, stapes, cochlea |
| NIDCD, Balance disorders | March 6, 2018 | vestibule (the page describes the labyrinth, utricle and saccule; it does not use the word "vestibule") |
| NIDCD, Noise-induced hearing loss | April 16, 2025 | noise-induced hearing loss |
| NIDCD, Age-related hearing loss | March 17, 2023 | presbycusis |
| NIDCD, Otosclerosis | March 16, 2022 | otosclerosis (the page does not name the type of loss) |
| Gray's Anatomy (1918), auricle and its cartilage, as transcribed by UNSW Embryology (`File:Gray0904.jpg`, `File:Gray0905.jpg`) | 1918, public domain | helix, antihelix and its crura, tragus, antitragus, intertragic notch, concha and its two parts, scapha, triangular fossa, Darwin's tubercle, eminentia conchae, eminentia triangularis |
| Wikipedia: Earlobe, Auricle, Chorda tympani, Vestibulocochlear nerve, Temporal bone, Otomycosis | read 2026-12-08 | lobule, posterior auricular groove, chorda tympani, vestibulocochlear nerve, temporal bone, otomycosis |
| Z-Anatomy | the atlas itself | the head surface, which is in the model for orientation only |

Corrections made on 2026-12-08 while checking the old text against these pages and against the clinic data:

- The sensorineural and mixed loss notes said the atlas draws no hearing nerve. It does, and CDC names the hearing nerve, so both now mark the vestibulocochlear nerve as possibly affected.
- The R10 caveat said NIDCD describes age-related loss as arising mostly from changes in the inner ear; the page says such changes are common, and it also names the middle ear and the nerve pathway.
- The R02 and R04 caveats still described the recorded-mode stand-ins as demonstration-only.
- The R09 caveat and the derived-quantities section said the clinic records stop at 4 kHz. They do not: 2,789 clinic ears carry a 6 kHz threshold and 4,170 an 8 kHz one.
- Rule caveats are shown to doctors as "Limits of this finding", so they no longer carry `TODO(ent-review)`, `INSUFFICIENT_INPUT` or script names; `backend/tests/test_descriptions.py` keeps it that way. The review markers stay in this document and in `thresholds.py`.

Weaker sources, to replace when better ones are available: Wikipedia (six entries above) and Gray's 1918, whose wording is old though the anatomy has not changed. Four outer-ear landmarks still have no checked source and show as a visible gap: the fossa antihelica, eminentia scaphae, anterior notch and apex of the auricle. Wikipedia treats the anterior notch as the same as the intertragic notch, which other sources do not, so it was left out rather than guessed.

Where to look (these pages could not be read automatically; the NCBI pages ask for a CAPTCHA):

| Page | For |
|---|---|
| StatPearls, NBK470359 (ear anatomy), on the NCBI Bookshelf | every part of the ear; would replace most Wikipedia and Gray's entries |
| StatPearls, NBK555908 (Eustachian tube dysfunction) | Eustachian tube dysfunction |
| StatPearls, NBK556055 (otitis externa) | otitis externa and otomycosis |
| StatPearls, NBK537359 (vestibulocochlear nerve) | the hearing and balance nerve |
| StatPearls, chorda tympani (possibly NBK526119, not confirmed) | the chorda tympani |
| FIPAT, Terminologia Anatomica 2nd edition (TA2) | the official names and definitions of the four landmarks with no source |
| patient.info, Fungal ear infection (otomycosis), professional article | otomycosis, to replace Wikipedia |
| PubMed Central PMC9643015 (an otomycosis article found in the same search, not yet read) | otomycosis |

## Data sources

| Source | Files | Licence |
|---|---|---|
| NHANES 2017 to 2020 pre-pandemic | `P_AUX`, `P_AUXAR`, `P_AUXTYM`, `P_AUQ`, `P_DEMO` | US government public domain, no data use agreement, redistributable |
| Clinic export | 19 records, provided under existing consent | restricted, identity behind auth, see `ARCHITECTURE.md` |

NHANES cycle selection is justified in `backend/nhanes/README.md`. The short version: `P_AUX` is the only file set that carries otoscopy, tympanogram type, tympanometric detail and air conduction together, at 5,147 participants.
