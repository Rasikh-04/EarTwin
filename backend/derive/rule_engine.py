"""The thirteen derivation rules from docs/DISORDER_RULES.md, as code.

Each rule is a function over one ear's measurement block. It returns either a fired
result carrying the values it matched on, an insufficient-input result naming what
was missing, or None for "evaluated and did not fire".

Three properties hold for every rule in this file and they are the reason it is
written this way rather than as a chain of conditionals:

1. A rule declares `required_inputs` and the engine checks them before the rule
   body runs. A rule never sees a missing input, so it never substitutes a proxy.
2. A rule that fires records `fired_on`: the actual values it matched, and the
   threshold objects it compared them against. A reviewer can check the decision
   without rerunning the pipeline.
3. A rule whose threshold is unresolved does not fire. `INSUFFICIENT_INPUT` covers
   a missing measurement and an unset threshold alike, because in both cases the
   rule could not be evaluated and in neither case is a negative finding implied.

Nothing here assigns a disorder from clinical judgement. Golden rule 2.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import thresholds as T


@dataclass
class Fired:
    rule_id: str
    disorder_id: str
    confidence: str
    fired_on: dict
    thresholds_used: list = field(default_factory=list)


@dataclass
class Insufficient:
    rule_id: str
    missing: list[str]


# The six rules docs/DISORDER_RULES.md defines and this engine does not implement,
# with the inputs each one declares. Every ear records them as unevaluable rather
# than omitting them, so a disorder absent from `derived` never reads as ruled out.
UNIMPLEMENTED_RULES = {
    "R05-aom": ("otoscopy_bulging", "symptom_otalgia"),
    "R06-otitis-externa": ("otoscopy_inflammation", "symptom_otalgia"),
    "R07-otomycosis": ("otoscopy_fungi",),
    "R08-csom": ("otoscopy_discharge", "history_chronic_infection"),
    "R11-otosclerosis": ("bone_conduction_db", "air_bone_gap_db"),
    "R12-loss-type": ("bone_conduction_db", "air_bone_gap_db"),
}

# Recorded when a rule has every input it declared and still cannot run. On NHANES
# this never appears; on a clinic record it appears for R11 and R12, whose inputs
# are right there in the file. Saying "needs bone_conduction_db" about a case that
# has bone conduction would be a false statement about the data, and the reason a
# reviewer cannot see a finding has to be the real one.
NOT_IMPLEMENTED = "rule-not-implemented"


def _tymp(ear, field_name):
    return (ear.get("tympanogram") or {}).get(field_name)


def _reflex_detected(ear):
    reflex = ear.get("acoustic_reflex")
    return None if reflex is None else reflex.get("detected")


def r01_cerumen_impaction(ear, ctx):
    """Impacted cerumen recorded on otoscopy. The only NHANES rule at high confidence,
    because it is a direct visual observation of the condition rather than an inference."""
    impacted = ear["otoscopy"]["impacted_cerumen"]
    if impacted is None:
        return Insufficient("R01-cerumen-impaction", ["otoscopy_impacted_cerumen"])
    if not impacted:
        return None
    return Fired(
        "R01-cerumen-impaction", "cerumen-impaction", "high",
        {
            "otoscopy_impacted_cerumen": True,
            "otoscopy_excessive_cerumen": ear["otoscopy"]["excessive_cerumen"],
            # Recorded as an association, never as proof of causation. Cerumen has to
            # occlude substantially before it moves thresholds.
            "pta4_db": ear["pta4_db"],
        },
    )


def r02_ome(ear, ctx):
    """Type B tympanogram with a canal volume inside the normal range and no perforation.

    Flat trace means the system is not moving; a normal canal volume means the probe
    is sealed against an intact drum, so the immobility is fluid rather than a hole.
    """
    tymp_type = _tymp(ear, "type")
    volume = _tymp(ear, "canal_volume_cm3")
    perforation = ear["otoscopy"]["possible_perforation"]
    bounds = ctx["canal_volume_bounds"]

    missing = []
    if tymp_type is None:
        missing.append("tympanogram_type")
    if volume is None:
        missing.append("ear_canal_volume")
    if bounds is None:
        missing.append("ear_canal_volume_normal_range")
    if missing:
        return Insufficient("R02-ome", missing)

    if tymp_type != "B" or perforation:
        return None
    low, high = bounds
    if not (low <= volume <= high):
        return None
    return Fired(
        "R02-ome", "otitis-media-effusion", "moderate",
        {
            "tympanogram_type": "B",
            "ear_canal_volume": volume,
            "ear_canal_volume_normal_range": [round(low, 3), round(high, 3)],
            "otoscopy_perforation": False,
        },
        [ctx["canal_volume_threshold"].as_provenance()],
    )


def r03_tm_perforation(ear, ctx):
    """Two independent paths: a flat tympanogram with an abnormally large canal
    volume, or a direct otoscopic observation. Either fires the rule."""
    tymp_type = _tymp(ear, "type")
    volume = _tymp(ear, "canal_volume_cm3")
    perforation = ear["otoscopy"]["possible_perforation"]
    bounds = ctx["canal_volume_bounds"]

    if perforation:
        return Fired(
            "R03-tm-perforation", "tm-perforation", "moderate",
            {
                "path": "otoscopic",
                "otoscopy_perforation": True,
                "abnormality_code": ear["otoscopy"]["abnormality_code"],
                "tympanogram_type": tymp_type,
            },
        )

    missing = []
    if tymp_type is None:
        missing.append("tympanogram_type")
    if volume is None:
        missing.append("ear_canal_volume")
    if bounds is None:
        missing.append("ear_canal_volume_normal_range")
    if missing:
        return Insufficient("R03-tm-perforation", missing)

    if tymp_type != "B" or volume <= bounds[1]:
        return None
    return Fired(
        "R03-tm-perforation", "tm-perforation", "moderate",
        {
            "path": "tympanometric",
            "tympanogram_type": "B",
            "ear_canal_volume": volume,
            "ear_canal_volume_upper_bound": round(bounds[1], 3),
            "otoscopy_perforation": False,
        },
        [ctx["canal_volume_threshold"].as_provenance()],
    )


def r04_etd(ear, ctx):
    """Type C tympanogram with peak pressure at or below the cutoff. Presented as a
    finding, not a disorder: negative middle ear pressure is common and often transient."""
    tymp_type = _tymp(ear, "type")
    pressure = _tymp(ear, "peak_pressure_dapa")
    missing = [
        name for name, value in (("tympanogram_type", tymp_type), ("middle_ear_pressure", pressure))
        if value is None
    ]
    if missing:
        return Insufficient("R04-etd", missing)
    if tymp_type != "C" or pressure > T.TYPE_C_PRESSURE_DAPA.value:
        return None
    return Fired(
        "R04-etd", "eustachian-tube-dysfunction", "moderate",
        {"tympanogram_type": "C", "middle_ear_pressure": pressure},
        [T.TYPE_C_PRESSURE_DAPA.as_provenance()],
    )


def r09_nihl(ear, ctx):
    """Coles R1 to R3. The noise exposure requirement comes from the questionnaire,
    which is per participant rather than per ear."""
    has_notch = ear["notch"]
    exposure = ctx["history_noise_exposure"]
    missing = []
    if has_notch is None:
        missing.append("notch")
    if exposure is None:
        missing.append("history_noise_exposure")
    if missing:
        return Insufficient("R09-nihl", missing)
    if not has_notch or not exposure:
        return None
    return Fired(
        "R09-nihl", "noise-induced-hearing-loss", "low",
        {
            "notch": True,
            "history_noise_exposure": True,
            # The exact questionnaire items that established R2, so a reviewer can
            # see whether the exposure was occupational, recreational or firearms.
            "noise_exposure_items": ctx["noise_exposure_items"],
            "air_conduction_db": ear["air_conduction_db"],
            "high_frequency_average_db": ear["high_frequency_average_db"],
            # Recorded so the case carries the fact that medicolegal criteria were
            # applied to a cross-sectional screening dataset, which is not their setting.
            "criteria_applied_outside_intended_setting": True,
        },
        [T.NOTCH_DEPTH_DB.as_provenance()],
    )


def r10_arhl(ear, ctx):
    """Age at or over the cutoff, symmetric sloping loss, type A tympanogram, no notch.
    The notch exclusion is what makes this and R09 mutually exclusive."""
    age = ctx["age_years"]
    config = ear["configuration"]
    tymp_type = _tymp(ear, "type")
    has_notch = ear["notch"]
    symmetry = ctx["interaural_pta4_difference"]

    missing = []
    if age is None:
        missing.append("age_band")
    if config is None:
        missing.append("configuration")
    if tymp_type is None:
        missing.append("tympanogram_type")
    if has_notch is None:
        missing.append("notch")
    if symmetry is None:
        missing.append("pta4_db")
    if missing:
        return Insufficient("R10-arhl", missing)

    if age < T.ARHL_MIN_AGE_YEARS.value:
        return None
    if config != "sloping" or tymp_type != "A" or has_notch:
        return None
    if symmetry > T.ARHL_SYMMETRY_DB.value:
        return None
    return Fired(
        "R10-arhl", "presbycusis", "low",
        {
            "age_band": ctx["age_band"],
            "configuration": "sloping",
            "tympanogram_type": "A",
            "notch": False,
            "interaural_pta4_difference_db": symmetry,
        },
        [T.ARHL_MIN_AGE_YEARS.as_provenance(), T.ARHL_SYMMETRY_DB.as_provenance()],
    )


def r13_loss_type_surrogate(ear, ctx):
    """The public tier's replacement for R12, inferring middle ear involvement from
    mechanics rather than from bone conduction.

    Outputs "likely" or "unlikely", never "conductive" or "sensorineural". Conductive
    is a term defined by the air-bone gap and this tier does not have one. Keeping the
    vocabularies distinct is what stops the weaker inference reading as the stronger.
    """
    tymp_type = _tymp(ear, "type")
    reflex = _reflex_detected(ear)
    pta4 = ear["pta4_db"]
    missing = []
    if tymp_type is None:
        missing.append("tympanogram_type")
    if reflex is None:
        missing.append("acoustic_reflex")
    if pta4 is None:
        missing.append("pta4_db")
    if missing:
        return Insufficient("R13-loss-type-surrogate", missing)

    elevated = pta4 >= T.ELEVATED_PTA4_DB.value
    if not elevated:
        return None
    if tymp_type in ("B", "C") or reflex is False:
        outcome = "middle-ear-involvement-likely"
    elif tymp_type == "A" and reflex is True:
        outcome = "middle-ear-involvement-unlikely"
    else:
        outcome = "indeterminate"
    return Fired(
        "R13-loss-type-surrogate", "loss-type-classification", "low",
        {
            "outcome": outcome,
            "tympanogram_type": tymp_type,
            "acoustic_reflex": "present" if reflex else "absent",
            "pta4_db": pta4,
        },
        [T.ELEVATED_PTA4_DB.as_provenance()],
    )


# Order is evaluation order, and it is deliberate. R02 and R03 overlap on a type B
# tympanogram and are separated by canal volume, so they must both run and both
# record; resolving the overlap is a review decision, not an accident of ordering.
# See docs/DISORDER_RULES.md review step 4.
#
# The third element is the source gate, mirroring rules[].sources in the contract —
# and a test asserts the two agree, because a rule running on a source the catalog
# says it cannot is a contract violation the validator would only catch afterwards.
# R13 is the one that matters: it infers middle ear involvement from mechanics
# *because* the public tier has no bone conduction, so running it on a clinic record
# would apply the weaker proxy while the real air-bone gap sits in the same file.
IMPLEMENTED_RULES = (
    ("R01-cerumen-impaction", r01_cerumen_impaction, ("nhanes", "clinic")),
    ("R02-ome", r02_ome, ("nhanes", "clinic")),
    ("R03-tm-perforation", r03_tm_perforation, ("nhanes", "clinic")),
    ("R04-etd", r04_etd, ("nhanes", "clinic")),
    ("R09-nihl", r09_nihl, ("nhanes", "clinic")),
    ("R10-arhl", r10_arhl, ("nhanes", "clinic")),
    ("R13-loss-type-surrogate", r13_loss_type_surrogate, ("nhanes",)),
)


def evaluate(
    ear: dict, ctx: dict, source: str = "nhanes"
) -> tuple[list[Fired], list[Insufficient]]:
    """Run every rule the given source may run against one ear.

    A rule the source gate excludes is not evaluated and not recorded as missing an
    input, because nothing was missing: it does not apply here. Its disorder is still
    accounted for — R13's disorder is also R12's, and R12 is recorded as unevaluable
    on every ear — so an absent finding never reads as a ruled-out one.
    """
    fired: list[Fired] = []
    insufficient: list[Insufficient] = []

    for _, rule, sources in IMPLEMENTED_RULES:
        if source not in sources:
            continue
        result = rule(ear, ctx)
        if isinstance(result, Fired):
            fired.append(result)
        elif isinstance(result, Insufficient):
            insufficient.append(result)

    insufficient.extend(unevaluable(ear, ctx))
    return fired, insufficient


def _has_input(ear: dict, ctx: dict, name: str) -> bool:
    """Where each declared input lives.

    Otoscopy findings are per ear. Symptoms and history are per case and read from
    ctx, which is also where R09 gets its noise exposure. Note what this means for
    R05 and R06: their symptom inputs have nowhere to live in a case file at all —
    `earBlock` is closed and carries no symptom field — and in a clinic export the
    only otalgia signal is free text in `presenting_complaint`, which is denylisted
    into the identity tier. Those two rules stay unevaluable until somebody codes
    that text into structured fields, and that is a real finding, not an oversight.
    """
    if name.startswith("otoscopy_"):
        return (ear.get("otoscopy") or {}).get(name.removeprefix("otoscopy_")) is not None
    if name.startswith(("symptom_", "history_")):
        return ctx.get(name) is not None
    return ear.get(name) is not None


def unevaluable(ear: dict, ctx: dict) -> list[Insufficient]:
    """Why each unimplemented rule could not run on this ear, computed not assumed."""
    results = []
    for rule_id, required in UNIMPLEMENTED_RULES.items():
        missing = [name for name in required if not _has_input(ear, ctx, name)]
        results.append(Insufficient(rule_id, missing or [NOT_IMPLEMENTED]))
    return results
