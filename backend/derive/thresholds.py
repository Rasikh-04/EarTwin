"""Every numeric threshold the rule engine uses, in one file, each with its basis.

Nothing in this file is a reviewed clinical value. The rules import from here
rather than inlining numbers so that a reviewer can see the whole set at once,
and so that every case file can record the threshold that was actually applied
to it. See the review process in docs/DISORDER_RULES.md, step 2.

Each entry carries a `basis` string that is one of:

  "cited"       traceable to the reference in `source`, verified
  "provisional" a working value, not from a source, marked TODO(ent-review)
  "data"        derived from the NHANES distribution itself at build time, which
                is honest about being descriptive rather than normative

A rule that needs a threshold whose value is None does not fire and does not
guess; it records INSUFFICIENT_INPUT, exactly as it would for a missing input.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Threshold:
    name: str
    value: float | None
    units: str
    basis: str
    source: str
    note: str = ""

    def as_provenance(self) -> dict:
        return {
            "threshold": self.name,
            "value": self.value,
            "units": self.units,
            "basis": self.basis,
            "source": self.source,
            "review": "TODO(ent-review)" if self.basis != "cited" else "verified",
        }


# WHO World Report on Hearing 2021 grade boundaries, on PTA4. These replaced the
# older 25 dB normal boundary, so they disagree with pre-2021 literature by design.
WHO_GRADES = (
    (20.0, "normal"),
    (35.0, "mild"),
    (50.0, "moderate"),
    (65.0, "moderately-severe"),
    (80.0, "severe"),
    (95.0, "very-severe"),
    (float("inf"), "complete"),
)
WHO_GRADE_SOURCE = "WHO:2021"

SLOPING_DELTA_DB = Threshold(
    name="sloping_configuration_delta_db",
    value=15.0,
    units="dB",
    basis="provisional",
    source="TODO(ent-review)",
    note=(
        "High frequency average minus low frequency average at or above this is "
        "called sloping. Conventional rather than sourced, per docs/DISORDER_RULES.md."
    ),
)

NOTCH_DEPTH_DB = Threshold(
    name="notch_depth_db",
    value=10.0,
    units="dB",
    basis="cited",
    source="PMID:10971532",
    note=(
        "Coles, Lutman and Buffin R3: a threshold at 3, 4 or 6 kHz worse by 10 dB "
        "or more than at the preceding frequencies, with recovery at 8 kHz."
    ),
)

TYPE_C_PRESSURE_DAPA = Threshold(
    name="type_c_peak_pressure_dapa",
    value=-100.0,
    units="daPa",
    basis="provisional",
    source="TODO(ent-review)",
    note=(
        "Published cutoffs range from -100 to -200 daPa with no single accepted "
        "value. -100 is the more inclusive choice and will over-call."
    ),
)

ARHL_MIN_AGE_YEARS = Threshold(
    name="age_related_min_age_years",
    value=60.0,
    units="years",
    basis="provisional",
    source="TODO(ent-review)",
    note="From the R10 rule statement in docs/DISORDER_RULES.md, not from a verified source.",
)

ARHL_SYMMETRY_DB = Threshold(
    name="interaural_symmetry_db",
    value=15.0,
    units="dB",
    basis="provisional",
    source="TODO(ent-review)",
    note="Maximum PTA4 difference between ears for R10's 'symmetric' requirement.",
)

AIR_BONE_GAP_DB = Threshold(
    name="air_bone_gap_significant_db",
    value=15.0,
    units="dB",
    basis="provisional",
    source="TODO(ent-review)",
    note=(
        "A per-frequency air-bone gap at or above this counts as significant. Published "
        "sources use 10 dB and 15 dB about equally, per docs/DISORDER_RULES.md; 15 is the "
        "more conservative of the two."
    ),
)

AIR_BONE_GAP_MIN_FREQUENCIES = Threshold(
    name="air_bone_gap_min_frequencies",
    value=2.0,
    units="frequencies",
    basis="provisional",
    source="TODO(ent-review)",
    note="How many of 500, 1000, 2000 and 4000 Hz must show a significant gap.",
)

BONE_NORMAL_DB = Threshold(
    name="bone_conduction_normal_db",
    value=20.0,
    units="dB",
    basis="provisional",
    source="TODO(ent-review)",
    note=(
        "Mean bone conduction at 500 to 4000 Hz below this is called normal. The number is "
        "the WHO 2021 normal boundary for air conduction (PTA4), applied to bone conduction "
        "by analogy; the WHO grades do not define a bone conduction boundary."
    ),
)

CARHART_DIP_DB = Threshold(
    name="bone_conduction_2k_dip_db",
    value=10.0,
    units="dB",
    basis="provisional",
    source="NEEDS_SOURCE",
    note=(
        "R11's bone conduction dip: 2 kHz worse than both 1 kHz and 4 kHz by at least this. "
        "The Carhart notch attribution is unverified (docs/DISORDER_RULES.md, R11), so this "
        "runs only with --approximate."
    ),
)

ELEVATED_PTA4_DB = Threshold(
    name="elevated_pta4_db",
    value=20.0,
    units="dB",
    basis="cited",
    source="WHO:2021",
    note="R13 calls thresholds elevated at the WHO normal boundary, not at a separate number.",
)

# The canal volume bounds R02 and R03 turn on are the one place where the source
# literature could not be verified. Margolis and Heller 1987's static admittance
# ranges were verified; their equivalent ear canal volume bounds were not, and the
# bounds are strongly age dependent. Rather than invent a literature number, the
# build computes percentile bounds from the NHANES distribution itself, separately
# for children and adults, and every case that a canal volume rule fires on records
# the bound that was applied. This is descriptive, not normative, and it is the
# first thing a reviewer should replace.
CANAL_VOLUME_PERCENTILES = (2.5, 97.5)
CANAL_VOLUME_CHILD_MAX_AGE = 17

STATIC_ADMITTANCE_ADULT = Threshold(
    name="static_admittance_adult_mmho",
    value=None,
    units="mmho",
    basis="cited",
    source="PMID:3632475",
    note="Margolis and Heller 90 percent range 0.27 to 1.38 mmho. Verified but not currently used by any rule.",
)


def canal_volume_threshold(low: float, high: float, group: str, n: int) -> Threshold:
    """Build the age-group canal volume bound from the values the dataset actually has."""
    return Threshold(
        name=f"canal_volume_normal_range_{group}_cm3",
        value=None,
        units="cm3",
        basis="data",
        source=f"NHANES 2017-2020 P_AUX, {group} percentiles {CANAL_VOLUME_PERCENTILES}, n={n}",
        note=(
            f"Provisional normal range {low:.3f} to {high:.3f} cm3, derived from the "
            "distribution of this dataset because the literature bound could not be "
            "verified. Descriptive, not normative. TODO(ent-review)."
        ),
    )


def who_grade(pta4_db: float | None) -> str | None:
    if pta4_db is None:
        return None
    for boundary, grade in WHO_GRADES:
        if pta4_db < boundary:
            return grade
    return "complete"


ALL = (
    SLOPING_DELTA_DB,
    NOTCH_DEPTH_DB,
    TYPE_C_PRESSURE_DAPA,
    ARHL_MIN_AGE_YEARS,
    ARHL_SYMMETRY_DB,
    AIR_BONE_GAP_DB,
    AIR_BONE_GAP_MIN_FREQUENCIES,
    BONE_NORMAL_DB,
    CARHART_DIP_DB,
    ELEVATED_PTA4_DB,
    STATIC_ADMITTANCE_ADULT,
)
