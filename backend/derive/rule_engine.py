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

Evaluation modes: strict, recorded, approximate
-----------------------------------------------
`evaluate(..., mode="strict")` is the rule set exactly as docs/DISORDER_RULES.md states
it. The other two modes add clearly labelled stand-in paths for clinic records, each
standing in for an input the Audimed form does not record. The stand-ins come in two
kinds, and the mode decides which may run:

Recorded stand-ins (modes "recorded" and "approximate"). The stand-in is an answer the
clinic itself wrote on the form:

* R02 without a canal volume: the clinic's type B tympanogram label plus an intact drum
  seen on otoscopy.
* R04 without a pressure: the clinic's type C tympanogram label.
* R12 on an ear without a complete bone conduction audiogram: the loss type the clinic's
  own audiologist recorded.

Inferred stand-ins (mode "approximate" only). The stand-in is a guess this code makes:

* R09 and R10 without a 3 kHz threshold: the notch evaluated at 4 and 6 kHz only.
* R08 with no otorrhoea duration: a perforation now plus a history of a chronically
  discharging ear.
* R11, whose 2 kHz bone conduction dip criterion has no verified source.

Every finding produced on a stand-in path carries `fired_on["approximation"]`, a plain
statement of what was stood in for, at "low" confidence. A path the mode does not allow
reports `APPROXIMATION_ONLY` (for R08 and R11) or its real missing input, so the output
never hides why a rule did not fire. Nothing on a stand-in path is a reviewed clinical
value; the paths exist so the clinic can see what the rule set could do with the data
they hold. `approximate=True` is the older spelling of `mode="approximate"`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import thresholds as T
from nhanes_measurements import notch_without_3k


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


# The rule docs/DISORDER_RULES.md defines and this engine does not implement, with the
# inputs it declares. Every ear records it as unevaluable rather than omitting it, so a
# disorder absent from `derived` never reads as ruled out. R07 stays here: it is blocked
# on NEEDS_SOURCE, and the Audimed fungi field is empty on every row anyway.
UNIMPLEMENTED_RULES = {
    "R07-otomycosis": ("otoscopy_fungi",),
}

# Recorded as the missing reason for a rule that only runs on an inferred stand-in,
# when the mode does not allow one. See the module docstring.
APPROXIMATION_ONLY = "runs-only-in-demonstration-mode"

# The evaluation modes, strictest first, and the stand-in kinds each one allows.
MODES = ("strict", "recorded", "approximate")
RECORDED = "recorded"
INFERRED = "inferred"
_ALLOWED_STAND_INS = {
    "strict": frozenset(),
    "recorded": frozenset({RECORDED}),
    "approximate": frozenset({RECORDED, INFERRED}),
}

# Clinic loss-type labels as the Audimed form records them, mapped to the R12 outcome.
LOSS_TYPES = ("conductive", "sensorineural", "mixed")
R12_RULE_FOR = {
    "conductive": ("R12-conductive", "conductive-hearing-loss"),
    "sensorineural": ("R12-sensorineural", "sensorineural-hearing-loss"),
    "mixed": ("R12-mixed", "mixed-hearing-loss"),
}
ABG_FREQUENCIES = ("500", "1000", "2000", "4000")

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


def _allows(ctx, kind: str) -> bool:
    """Whether this evaluation may use a stand-in of the given kind. Clinic only."""
    if ctx.get("source") != "clinic":
        return False
    return kind in _ALLOWED_STAND_INS[ctx.get("mode", "strict")]


def _otalgia_here(ctx) -> bool | None:
    """Whether the case records ear pain on the ear being evaluated, or None if unknown.

    The Audimed form records ear pain as normal, right, left or both, so it is a
    structured per-side field, not free text.
    """
    sides = ctx.get("otalgia_sides")
    side = ctx.get("side")
    if sides is None or side is None:
        return None
    return side in sides


def _perforation_seen(ear) -> bool:
    otoscopy = ear.get("otoscopy") or {}
    return bool(otoscopy.get("possible_perforation")) or bool(
        (ear.get("tympanogram") or {}).get("coded_perforation")
    )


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

    if volume is None and _allows(ctx, RECORDED):
        return _r02_clinic_approximation(ear, ctx, tymp_type)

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


def _r02_clinic_approximation(ear, ctx, tymp_type):
    """Type B with an intact drum seen on otoscopy, standing in for the canal volume.

    The canal volume's job in R02 is to rule out a hole in the drum. On a clinic record
    the drum was looked at directly, and the clinic's tympanogram form has its own
    "perforation" option, so both are used to rule the hole out instead.
    """
    otoscopy = ear.get("otoscopy") or {}
    if tymp_type is None:
        return Insufficient("R02-ome", ["tympanogram_type"])
    if not otoscopy.get("performed"):
        return Insufficient("R02-ome", ["otoscopy_perforation"])
    if tymp_type != "B" or _perforation_seen(ear):
        return None
    return Fired(
        "R02-ome", "otitis-media-effusion", "low",
        {
            "path": "clinic-type-b-intact-drum",
            "tympanogram_type": "B",
            "otoscopy_perforation": False,
            "otoscopy_dullness": otoscopy.get("dullness"),
            "history_glue_ear": ctx.get("history_glue_ear"),
            "approximation": (
                "The clinic records no canal volume, so an intact drum on otoscopy and no "
                "perforation code on the tympanogram stand in for the volume check."
            ),
        },
    )


def r03_tm_perforation(ear, ctx):
    """Three paths: a flat tympanogram with an abnormally large canal volume, a direct
    otoscopic observation, or the clinic tympanogram form's own "perforation" code.
    Any one fires the rule."""
    tymp_type = _tymp(ear, "type")
    volume = _tymp(ear, "canal_volume_cm3")
    perforation = ear["otoscopy"]["possible_perforation"]
    bounds = ctx["canal_volume_bounds"]

    if _tymp(ear, "coded_perforation"):
        return Fired(
            "R03-tm-perforation", "tm-perforation", "moderate",
            {
                "path": "clinic-tympanogram-code",
                "tympanogram_coded_perforation": True,
                "otoscopy_perforation": perforation,
            },
        )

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
    if pressure is None and tymp_type is not None and _allows(ctx, RECORDED):
        if tymp_type != "C":
            return None
        return Fired(
            "R04-etd", "eustachian-tube-dysfunction", "low",
            {
                "path": "clinic-type-c-label",
                "tympanogram_type": "C",
                "middle_ear_pressure": None,
                "approximation": (
                    "The clinic records the tympanogram type but not the peak pressure. "
                    "Jerger's type C is defined by a negative pressure peak, so the label "
                    "stands in for the -100 daPa comparison, which could not be made."
                ),
            },
            [T.TYPE_C_PRESSURE_DAPA.as_provenance()],
        )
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


def _notch_or_partial(ear, ctx) -> tuple[bool | None, str | None]:
    """The ear's notch, or in approximate mode the 4-and-6-kHz-only notch, with the
    approximation statement when the partial one was used."""
    if ear["notch"] is not None or not _allows(ctx, INFERRED):
        return ear["notch"], None
    partial = notch_without_3k(ear.get("air_conduction_db") or {})
    if partial is None:
        return None, None
    return partial, (
        "The clinic form records no 3 kHz threshold, so the notch was looked for at 4 and "
        "6 kHz only. A notch at 3 kHz would be missed."
    )


def r09_nihl(ear, ctx):
    """Coles R1 to R3. The noise exposure requirement comes from the questionnaire,
    which is per participant rather than per ear."""
    has_notch, approximation = _notch_or_partial(ear, ctx)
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
    fired_on = {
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
    }
    if approximation:
        fired_on["approximation"] = approximation
    return Fired(
        "R09-nihl", "noise-induced-hearing-loss", "low", fired_on,
        [T.NOTCH_DEPTH_DB.as_provenance()],
    )


def r10_arhl(ear, ctx):
    """Age at or over the cutoff, symmetric sloping loss, type A tympanogram, no notch.
    The notch exclusion is what makes this and R09 mutually exclusive."""
    age = ctx["age_years"]
    config = ear["configuration"]
    tymp_type = _tymp(ear, "type")
    has_notch, approximation = _notch_or_partial(ear, ctx)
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
    fired_on = {
        "age_band": ctx["age_band"],
        "configuration": "sloping",
        "tympanogram_type": "A",
        "notch": False,
        "interaural_pta4_difference_db": symmetry,
    }
    if approximation:
        fired_on["approximation"] = approximation
    return Fired(
        "R10-arhl", "presbycusis", "low", fired_on,
        [T.ARHL_MIN_AGE_YEARS.as_provenance(), T.ARHL_SYMMETRY_DB.as_provenance()],
    )


def r05_aom(ear, ctx):
    """Red or bulging drum on otoscopy plus ear pain on the same side.

    The guideline's criteria are bulging of the drum, or mild bulging with recent onset
    ear pain. The clinic form's "red/bulging" option does not grade the bulging, so the
    rule requires the pain as well, which is the stricter of the two readings.
    """
    bulging = (ear.get("otoscopy") or {}).get("bulging")
    otalgia = _otalgia_here(ctx)
    missing = [n for n, v in (("otoscopy_bulging", bulging), ("symptom_otalgia", otalgia))
               if v is None]
    if missing:
        return Insufficient("R05-aom", missing)
    if not bulging or not otalgia:
        return None
    age = ctx.get("age_years")
    return Fired(
        "R05-aom", "acute-otitis-media", "moderate",
        {
            "otoscopy_bulging": True,
            "symptom_otalgia": True,
            "age_band": ctx.get("age_band"),
            # The guideline covers children 6 months to 12 years.
            "outside_guideline_age_range": None if age is None else not (0.5 <= age < 13),
            "recent_onset": "not recorded per ear",
        },
    )


def r06_otitis_externa(ear, ctx):
    """Canal inflammation on otoscopy plus ear pain on the same side."""
    inflamed = (ear.get("otoscopy") or {}).get("inflammation")
    otalgia = _otalgia_here(ctx)
    missing = [n for n, v in (("otoscopy_inflammation", inflamed), ("symptom_otalgia", otalgia))
               if v is None]
    if missing:
        return Insufficient("R06-otitis-externa", missing)
    if not inflamed or not otalgia:
        return None
    return Fired(
        "R06-otitis-externa", "otitis-externa", "moderate",
        {"otoscopy_inflammation": True, "symptom_otalgia": True},
    )


def r08_csom(ear, ctx):
    """A perforation now, plus a recorded history of a chronically discharging ear.

    Approximate only: the clinic form has no otorrhoea duration, so "does not heal" and
    "keeps draining" (MedlinePlus, chronic ear infection) are read from the history field
    "yes (discharging ear)" rather than measured.
    """
    if not _allows(ctx, INFERRED):
        return Insufficient("R08-csom", [APPROXIMATION_ONLY])
    chronic = ctx.get("history_chronic_infection")
    otoscopy = ear.get("otoscopy") or {}
    if chronic is None or not otoscopy.get("performed"):
        return Insufficient("R08-csom", [n for n, v in (
            ("history_chronic_infection", chronic),
            ("otoscopy_perforation", otoscopy.get("performed") or None),
        ) if v is None])
    if not chronic or not _perforation_seen(ear):
        return None
    return Fired(
        "R08-csom", "csom", "low",
        {
            "otoscopy_perforation": True,
            "history_chronic_infection": True,
            "approximation": (
                "The form records a history of a discharging ear but no duration, so the "
                "chronic criterion comes from that history rather than a measured duration."
            ),
        },
    )


def _bone_dip_at_2k(bone) -> bool | None:
    values = [bone.get(f) for f in ("1000", "2000", "4000")]
    if any(v is None for v in values):
        return None
    b1k, b2k, b4k = values
    dip = T.CARHART_DIP_DB.value
    return b2k - b1k >= dip and b2k - b4k >= dip


def r11_otosclerosis(ear, ctx):
    """Significant air-bone gap, a bone conduction dip at 2 kHz, a type A or As
    tympanogram and absent acoustic reflexes. Approximate only: the dip criterion has
    no verified source (thresholds.CARHART_DIP_DB)."""
    if not _allows(ctx, INFERRED):
        return Insufficient("R11-otosclerosis", [APPROXIMATION_ONLY])
    gap = _significant_gap(ear)
    bone = ear.get("bone_conduction_db") or {}
    dip = _bone_dip_at_2k(bone)
    tymp_type = _tymp(ear, "type")
    reflex = _reflex_detected(ear)
    missing = [n for n, v in (("air_bone_gap_db", gap), ("bone_conduction_db", dip),
                              ("tympanogram_type", tymp_type), ("acoustic_reflex", reflex))
               if v is None]
    if missing:
        return Insufficient("R11-otosclerosis", missing)
    if not gap[0] or not dip or tymp_type not in ("A", "As") or reflex:
        return None
    return Fired(
        "R11-otosclerosis", "otosclerosis", "low",
        {
            "air_bone_gap_db": {f: (ear.get("air_bone_gap_db") or {}).get(f) for f in ABG_FREQUENCIES},
            "significant_gap_frequencies": gap[1],
            "bone_conduction_dip_at_2k": True,
            "tympanogram_type": tymp_type,
            "acoustic_reflex": "absent",
            "approximation": (
                "The 2 kHz bone conduction dip criterion has no verified source yet; the "
                f"{T.CARHART_DIP_DB.value:g} dB depth is provisional."
            ),
        },
        [T.AIR_BONE_GAP_DB.as_provenance(), T.CARHART_DIP_DB.as_provenance()],
    )


def _significant_gap(ear) -> tuple[bool, int] | None:
    """(significant, how many frequencies), or None if the gap is not measured at all
    four of 500, 1000, 2000 and 4000 Hz."""
    gaps = ear.get("air_bone_gap_db") or {}
    values = [gaps.get(f) for f in ABG_FREQUENCIES]
    if any(v is None for v in values):
        return None
    count = sum(1 for v in values if v >= T.AIR_BONE_GAP_DB.value)
    return count >= T.AIR_BONE_GAP_MIN_FREQUENCIES.value, count


def r12_loss_type(ear, ctx):
    """Conductive, sensorineural or mixed, from the air-bone gap and bone conduction.

    Normal hearing (PTA4 below the WHO 20 dB boundary) produces no finding. When the
    bone conduction audiogram is incomplete, recorded and approximate modes fall back on the loss
    type the clinic's audiologist recorded on the form, which is a professional's
    recorded conclusion, not ours, and the finding says which path it came from.
    """
    recorded = (ear.get("clinic_record") or {}).get("loss_type")
    gap = _significant_gap(ear)
    bone = ear.get("bone_conduction_db") or {}
    bone_values = [bone.get(f) for f in ABG_FREQUENCIES]
    pta4 = ear.get("pta4_db")

    if gap is not None and pta4 is not None and all(v is not None for v in bone_values):
        if pta4 < T.ELEVATED_PTA4_DB.value:
            return None
        bone_mean = round(sum(bone_values) / len(bone_values), 2)
        bone_normal = bone_mean < T.BONE_NORMAL_DB.value
        significant, count = gap
        if significant and bone_normal:
            outcome = "conductive"
        elif significant:
            outcome = "mixed"
        elif not bone_normal:
            outcome = "sensorineural"
        else:
            # Raised air thresholds, no significant gap, normal bone: the measurements
            # disagree with each other, and no type is claimed.
            return None
        rule_id, disorder_id = R12_RULE_FOR[outcome]
        return Fired(
            rule_id, disorder_id, "moderate",
            {
                "path": "computed",
                "outcome": outcome,
                "pta4_db": pta4,
                "bone_conduction_mean_db": bone_mean,
                "air_bone_gap_db": {f: (ear.get("air_bone_gap_db") or {}).get(f) for f in ABG_FREQUENCIES},
                "significant_gap_frequencies": count,
                "clinic_recorded_loss_type": recorded,
                "agrees_with_clinic_record": None if recorded not in LOSS_TYPES else recorded == outcome,
            },
            [T.ELEVATED_PTA4_DB.as_provenance(), T.AIR_BONE_GAP_DB.as_provenance(),
             T.AIR_BONE_GAP_MIN_FREQUENCIES.as_provenance(), T.BONE_NORMAL_DB.as_provenance()],
        )

    if _allows(ctx, RECORDED) and recorded in LOSS_TYPES:
        rule_id, disorder_id = R12_RULE_FOR[recorded]
        return Fired(
            rule_id, disorder_id, "low",
            {
                "path": "clinic-recorded",
                "outcome": recorded,
                "clinic_recorded_loss_type": recorded,
                "approximation": (
                    "Bone conduction is incomplete for this ear, so the loss type is the one "
                    "the clinic's audiologist recorded on the form, not one computed here."
                ),
            },
        )
    missing = []
    if pta4 is None:
        missing.append("pta4_db")
    if any(v is None for v in bone_values):
        missing.append("bone_conduction_db")
    if gap is None:
        missing.append("air_bone_gap_db")
    return Insufficient("R12-loss-type", missing)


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
    ("R05-aom", r05_aom, ("clinic",)),
    ("R06-otitis-externa", r06_otitis_externa, ("clinic",)),
    ("R08-csom", r08_csom, ("clinic",)),
    ("R09-nihl", r09_nihl, ("nhanes", "clinic")),
    ("R10-arhl", r10_arhl, ("nhanes", "clinic")),
    ("R11-otosclerosis", r11_otosclerosis, ("clinic",)),
    # One function, three possible findings (R12-conductive, R12-sensorineural, R12-mixed
    # mixed), each its own rule in the catalog so each can carry its own anatomy. When
    # it cannot run it reports under the umbrella id R12-loss-type.
    ("R12-loss-type", r12_loss_type, ("clinic",)),
    ("R13-loss-type-surrogate", r13_loss_type_surrogate, ("nhanes",)),
)

# The rule ids a family entry above can produce, for the catalog agreement test.
PRODUCES = {
    "R12-loss-type": tuple(rule_id for rule_id, _ in R12_RULE_FOR.values()),
}


def evaluate(
    ear: dict,
    ctx: dict,
    source: str = "nhanes",
    side: str | None = None,
    approximate: bool = False,
    mode: str | None = None,
) -> tuple[list[Fired], list[Insufficient]]:
    """Run every rule the given source may run against one ear.

    `mode` is one of MODES (see the module docstring). Left unset, it is "approximate"
    when `approximate` is true and "strict" otherwise.

    A rule the source gate excludes is not evaluated and not recorded as missing an
    input, because nothing was missing: it does not apply here. Its disorder is still
    accounted for — R13's disorder is also R12's, and R12 is recorded as unevaluable
    on every ear — so an absent finding never reads as a ruled-out one.
    """
    fired: list[Fired] = []
    insufficient: list[Insufficient] = []
    mode = resolve_mode(mode, approximate)
    ctx = {**ctx, "source": source, "side": side, "mode": mode}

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


def resolve_mode(mode: str | None, approximate: bool = False) -> str:
    """The evaluation mode, from the explicit mode or the older approximate flag."""
    if mode is None:
        return "approximate" if approximate else "strict"
    if mode not in MODES:
        raise ValueError(f"unknown evaluation mode {mode!r}; expected one of {MODES}")
    if approximate and mode != "approximate":
        raise ValueError(f"approximate=True contradicts mode={mode!r}")
    return mode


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
