"""Turn the NHANES tidy tables into the per-ear measurement block the contract defines.

No rule logic lives here. This file only reads what NHANES measured and computes the
derived quantities listed in docs/DISORDER_RULES.md (PTA4, high frequency average,
configuration, notch, WHO grade). A value NHANES did not measure comes out as None,
which the contract reads as "not measured" and never as zero.
"""

from __future__ import annotations

import math

from thresholds import NOTCH_DEPTH_DB, SLOPING_DELTA_DB, who_grade

# Air conduction test frequencies, in the order the audiogram plots them. NHANES
# tests 1 kHz twice; AUXU1K1x is the first run and the one used, AUXU1K2x is the
# retest and is kept only as provenance.
FREQUENCIES = (500, 1000, 2000, 3000, 4000, 6000, 8000)
FREQUENCY_COLUMN = {
    500: "AUXU500{E}", 1000: "AUXU1K1{E}", 2000: "AUXU2K{E}", 3000: "AUXU3K{E}",
    4000: "AUXU4K{E}", 6000: "AUXU6K{E}", 8000: "AUXU8K{E}",
}

# PTA4 is the mean at these four, per docs/DISORDER_RULES.md, and it is the average
# the WHO grades are defined on.
PTA4_FREQUENCIES = (500, 1000, 2000, 4000)
HIGH_FREQUENCIES = (4000, 6000, 8000)
LOW_FREQUENCIES = (500, 1000, 2000)

# NHANES threshold special codes. 666 is "could not obtain a threshold at the
# maximum output", which is a real finding of profound loss but not a number, and
# 888 is "could not test". Both become None: a rule that needs a number records
# INSUFFICIENT_INPUT rather than treating an out-of-range ear as 666 dB.
SPECIAL_CODES = {666.0, 888.0, 999.0}

TYMPANOGRAM_TYPES = {
    "Type A": "A", "Type AS": "As", "Type AD": "Ad", "Type B": "B", "Type C": "C",
}

EAR_COLUMN_SUFFIX = {"right": "R", "left": "L"}
TYMPANOMETRY_COLUMNS = {
    "peak_pressure_dapa": "AUXTMEP{E}",
    "canal_volume_cm3": "AUXTPV{E}",
    "width_dapa": "AUXTWID{E}",
    "compliance_mmho": "AUXTCOM{E}",
}
TYMPANOGRAM_TYPE_COLUMN = {"right": "AUATYMTR", "left": "AUATYMTL"}

# Otoscopy is a screening exam with checkbox categories only. There is no bulging,
# retraction, dullness or inflammation category, which is why R05 through R08 are
# clinic source only. Codes are 1 yes, 2 no.
OTOSCOPY_COLUMNS = {
    "right": {
        "performed": "AUXROTSP", "excessive_cerumen": "AUXROEXC",
        "impacted_cerumen": "AUXROIMC", "collapsing_canal": "AUXROCOL",
        "other_abnormality": "AUXROABN", "abnormality_code": "AUDROABC",
    },
    "left": {
        "performed": "AUXOTSPL", "excessive_cerumen": "AUXLOEXC",
        "impacted_cerumen": "AUXLOIMC", "collapsing_canal": "AUXLOCOL",
        "other_abnormality": "AUXLOABN", "abnormality_code": "AUDLOABC",
    },
}

# The comment code for the free "other abnormality" field. Code 1 is the possible
# perforated eardrum code; its frequency in this file (2 right, 3 left) matches the
# count published in docs/DISORDER_RULES.md, which is how the mapping was confirmed.
ABNORMALITY_POSSIBLE_PERFORATION = 1.0


def clean(value) -> float | None:
    """Normalise one NHANES numeric cell.

    Two things happen here. Missing and special codes become None. And values that
    read back as a denormal near zero become exactly 0.0: pandas decodes the SAS
    transport representation of 0 dB as 5.4e-79, which would otherwise compare as a
    tiny positive number and quietly pass threshold tests it should fail.
    """
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(number):
        return None
    if abs(number) < 1e-10:
        return 0.0
    if number in SPECIAL_CODES:
        return None
    return number


def yes_no(value) -> bool | None:
    number = clean(value)
    if number is None:
        return None
    if number == 1.0:
        return True
    if number == 2.0:
        return False
    return None


def mean_of(values: list[float | None]) -> float | None:
    """Mean, or None if any input is missing. Partial averages are not comparable."""
    if not values or any(v is None for v in values):
        return None
    return round(sum(values) / len(values), 2)


def air_conduction(row, ear: str) -> dict[str, float | None]:
    suffix = EAR_COLUMN_SUFFIX[ear]
    return {
        str(freq): clean(row.get(FREQUENCY_COLUMN[freq].format(E=suffix)))
        for freq in FREQUENCIES
    }


def configuration(thresholds: dict[str, float | None]) -> str | None:
    """One of flat, sloping or rising. Requires the low and high averages."""
    low = mean_of([thresholds[str(f)] for f in LOW_FREQUENCIES])
    high = mean_of([thresholds[str(f)] for f in HIGH_FREQUENCIES])
    if low is None or high is None:
        return None
    delta = high - low
    if delta >= SLOPING_DELTA_DB.value:
        return "sloping"
    if delta <= -SLOPING_DELTA_DB.value:
        return "rising"
    return "flat"


def notch(thresholds: dict[str, float | None]) -> bool | None:
    """The Coles R3 audiometric criterion.

    A threshold at 3, 4 or 6 kHz worse by the notch depth or more than at the
    preceding frequencies, with recovery at 8 kHz. Returns None when the
    frequencies the criterion needs were not all measured, because an unevaluable
    criterion is not the same as a negative one.
    """
    needed = [500, 1000, 2000, 3000, 4000, 6000, 8000]
    values = {f: thresholds[str(f)] for f in needed}
    if any(values[f] is None for f in needed):
        return None

    depth = NOTCH_DEPTH_DB.value
    for notch_freq in (3000, 4000, 6000):
        preceding = [values[f] for f in needed if f < notch_freq]
        if not preceding:
            continue
        if values[notch_freq] - min(preceding) < depth:
            continue
        # Recovery at 8 kHz: the notch has to come back up, or it is a slope.
        if values[8000] < values[notch_freq]:
            return True
    return False


def notch_without_3k(thresholds: dict[str, float | None]) -> bool | None:
    """The same criterion evaluated at 4 and 6 kHz only, for a record with no 3 kHz.

    Coles R3 names 3, 4 *or* 6 kHz, so a notch at 4 or 6 kHz is still the criterion;
    what is lost is the chance to find one at 3 kHz. A False here therefore means "no
    notch at 4 or 6 kHz", which is weaker than `notch` returning False, and the rules
    only use it under --approximate and say so in the finding. The Audimed form has no
    3 kHz column (verified over all 3,137 rows, 2026-11-30).
    """
    needed = [500, 1000, 2000, 4000, 6000, 8000]
    values = {f: thresholds.get(str(f)) for f in needed}
    if any(values[f] is None for f in needed):
        return None
    depth = NOTCH_DEPTH_DB.value
    for notch_freq in (4000, 6000):
        preceding = [values[f] for f in needed if f < notch_freq]
        if values[notch_freq] - min(preceding) >= depth and values[8000] < values[notch_freq]:
            return True
    return False


def tympanogram(row, ear: str) -> dict:
    suffix = EAR_COLUMN_SUFFIX[ear]
    raw_type = row.get(TYMPANOGRAM_TYPE_COLUMN[ear])
    block = {
        "type": TYMPANOGRAM_TYPES.get(str(raw_type).strip()) if raw_type is not None else None
    }
    for field, template in TYMPANOMETRY_COLUMNS.items():
        block[field] = clean(row.get(template.format(E=suffix)))
    columns = ", ".join(
        [TYMPANOGRAM_TYPE_COLUMN[ear]]
        + [t.format(E=suffix) for t in TYMPANOMETRY_COLUMNS.values()]
    )
    block["provenance"] = f"P_AUX {columns}"
    return block


def otoscopy(row, ear: str) -> dict:
    columns = OTOSCOPY_COLUMNS[ear]
    performed = yes_no(row.get(columns["performed"]))
    code = clean(row.get(columns["abnormality_code"]))
    block = {
        "performed": performed,
        "excessive_cerumen": yes_no(row.get(columns["excessive_cerumen"])),
        "impacted_cerumen": yes_no(row.get(columns["impacted_cerumen"])),
        "collapsing_canal": yes_no(row.get(columns["collapsing_canal"])),
        "other_abnormality": yes_no(row.get(columns["other_abnormality"])),
        "abnormality_code": code,
        "possible_perforation": code == ABNORMALITY_POSSIBLE_PERFORATION,
    }
    block["normal"] = (
        performed is True
        and block["excessive_cerumen"] is False
        and block["impacted_cerumen"] is False
        and block["collapsing_canal"] is False
        and block["other_abnormality"] is False
    )
    block["provenance"] = (
        f"P_AUX {', '.join(columns.values())}. Screening otoscopy only: no bulging, "
        "retraction, dullness or inflammation category exists in this exam."
    )
    return block


def ear_block(row, ear: str, reflex: dict | None) -> dict:
    thresholds = air_conduction(row, ear)
    pta4 = mean_of([thresholds[str(f)] for f in PTA4_FREQUENCIES])
    return {
        "air_conduction_db": thresholds,
        # NHANES performs air conduction only, in every cycle from 1999 to 2020.
        # Null means not measured. It never means zero, and it never means normal.
        "bone_conduction_db": None,
        "air_bone_gap_db": None,
        "pta4_db": pta4,
        "high_frequency_average_db": mean_of([thresholds[str(f)] for f in HIGH_FREQUENCIES]),
        "who_grade": who_grade(pta4),
        "configuration": configuration(thresholds),
        "notch": notch(thresholds),
        "tympanogram": tympanogram(row, ear),
        "acoustic_reflex": reflex,
        "otoscopy": otoscopy(row, ear),
    }


def age_band(age: float | None) -> str | None:
    """Ten-year band. A raw age never appears in a public case file."""
    if age is None:
        return None
    if age >= 80:
        # NHANES top-codes age at 80, so this band is open ended by construction.
        return "80+"
    low = int(age // 10) * 10
    return f"{low}-{low + 9}"


def sex(code) -> str | None:
    number = clean(code)
    return {1.0: "M", 2.0: "F"}.get(number)
