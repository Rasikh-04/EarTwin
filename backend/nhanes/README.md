# NHANES staging

Step one of the EarTwin public-tier pipeline. Downloads the CDC audiometry files, records provenance, and emits the tidy tables the derivation rule engine consumes. Runs offline. Nothing here executes on a request.

```bash
pip install -r backend/requirements.txt

python backend/nhanes/fetch_nhanes.py                # download, verify, parse, emit
python backend/nhanes/fetch_nhanes.py --inventory    # variable availability report only
python backend/nhanes/fetch_nhanes.py --verify       # re-check cached files against the manifest
python backend/nhanes/fetch_nhanes.py --download-only
```

Output:

```
data/raw/*.xpt        cached SAS transport files, gitignored
data/manifest.json    url, size, sha256 and fetch time per file
data/tidy/*.csv       audiometry, acoustic_reflex, questionnaire
```

`data/manifest.json` is the provenance record. It is committed; the `.xpt` files and the tidy CSVs are not, because they are reproducible from it and they are large.

## Which cycle, and why

NHANES has run audiometry in eleven file sets between 1999 and 2020, plus a 2021 to 2023 questionnaire. **EarTwin uses the 2017 to 2020 pre-pandemic set: `P_AUX`, `P_AUXAR`, `P_AUXTYM`, `P_AUQ`, `P_DEMO`.**

It is the only file set that carries everything the rule engine needs in one place:

| Requirement | P_AUX 2017-2020 | AUX_C 2003-2004 | AUX1 1999-2000 |
|---|---|---|---|
| Air conduction 500 Hz to 8 kHz | yes | yes | yes |
| Tympanometry summary | yes | yes | yes |
| **Tympanogram type** (`AUATYMTR`, `AUATYMTL`) | **yes** | no | no |
| **Otoscopy** (cerumen, impaction, perforation comment) | **yes** | no | no |
| Acoustic reflex | yes, `P_AUXAR` | yes, `AUXAR_C` | not documented |
| Participants | **5,147** | 1,889 | 1,807 |

The two decisive rows are tympanogram type and otoscopy. Without the type variable, R02, R03 and R04 would have to classify tympanograms from the raw pressure and admittance arrays, which is a modelling exercise this POC has no reason to take on. Without otoscopy, R01 cerumen impaction, the only public-tier rule with `high` confidence, could not run at all.

Sample size is the tiebreaker rather than the reason. 5,147 against 1,889 matters less than having the variables.

**Age eligibility is 6 to 19 and 70 and over.** That is unusual, and it happens to suit the disorder set: the 6 to 19 group is where middle ear disease concentrates, which feeds R02 and R04, and the 70 and over group is a large clean population for R10. The gap in the middle, ages 20 to 69, is a real limitation to state rather than hide. If a working-age population is needed later, for R09 noise-induced hearing loss in particular, `AUX_C` 2003 to 2004 covers ages 20 to 69 and can be added as a second source, at the cost of losing tympanogram type and otoscopy for those cases.

**2013 to 2014 has no audiometry.** There is no `AUX_H`. Do not go looking for it.

## What NHANES does not have

**Bone conduction, in any cycle.** Confirmed in the codebooks for 1999 to 2000, 2003 to 2004 and 2017 to 2018, which between them span the whole series. NHANES is pure tone air conduction only. This is the single most consequential fact about the public tier and it is why `DISORDER_RULES.md` is built around per-rule `required_inputs`. The air-bone gap is not computable here, so conductive and sensorineural loss cannot be separated directly, and rules R11 and R12 are clinic-source only.

`fetch_nhanes.py` actively guards this claim: it scans every parsed file for variables matching a bone conduction naming pattern and prints a loud note if any appear. If CDC ever adds bone conduction the pipeline will say so rather than the documentation quietly going stale.

**Diagnostic otoscopy.** The codebook describes it as "a brief otoscopic screening (physical) exam of the ear canals and eardrums to identify abnormalities" requiring modified testing or referral. There is no category for bulging, retraction, dullness, inflammation or effusion, so R05 acute otitis media and R06 otitis externa cannot run on NHANES data at all.

**Volume.** Some findings are rare. Out of 4,778 examined ears, impacted cerumen appears 55 times on the left and 48 on the right; possible perforated eardrum 3 and 2. Case counts for those disorders are bounded by these numbers and are not padded.

## File notes

- **`P_AUX`** is the main file. Despite the name, it carries the tympanometry *summary* variables (`AUXTMEPR`, `AUXTPVR`, `AUXTWIDR`, `AUXTCOMR` and the left equivalents), the tympanogram type variables, the quality codes and the otoscopy variables, as well as air conduction. This trips people up, so it is worth stating plainly: most of what you want is in `P_AUX`, not in `P_AUXTYM`.
- **`P_AUXTYM`** holds only the raw tympanometry arrays, `TYXP001` to `TYXP256` (pressure) and `TYXA001` to `TYXA256` (admittance), one row per ear. The rule engine does not read these. They exist so a single case can render a real tympanogram curve in the evidence panel, and per `ARCHITECTURE.md` they are downsampled offline to the plotted resolution rather than shipped raw.
- **`P_AUXAR`** is long, not wide: one row per ear per stimulus level, with `RFXSEAR` (1 right, 2 left), `RFXLEVEL` (85, 95, 105 dB at 1 kHz and 2 kHz) and `RFXRFXDC` (reflex detected, 0 or 1). It also carries 340 array columns which the tidy output drops.
- **`AUXU1K1R`** and **`AUXU1K2R`** are the first and second reads at 1 kHz, part of the reliability protocol. Decide and document which one the PTA4 uses; do not average them silently.
- Tympanogram type is coded `A`, `AS`, `AD`, `B`, `C`, with `88888` could not obtain and `99999` could not interpret. Both sentinels must be mapped to null and not treated as numbers.

## Licence

US federal government public-use data. No data use agreement, no registration, no redistribution restriction. This is why the public tier is the critical path: it can be deployed publicly on day one, unlike the clinic records and unlike BrainTwin's imaging datasets.
