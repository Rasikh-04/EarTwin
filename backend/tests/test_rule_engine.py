"""The seven NHANES-evaluable rules.

Every rule gets three cases: it fires on the shape it is defined for, it stays silent
on a shape it is not, and it reports INSUFFICIENT_INPUT rather than guessing when an
input it declared is missing. That third case is the one that matters — a rule that
silently substituted a proxy would produce a finding no reviewer could audit.
"""

import pytest

import rule_engine as R
import thresholds as T

CANAL_VOLUME_BOUNDS = (0.643, 2.296)
CANAL_VOLUME_THRESHOLD = T.canal_volume_threshold(*CANAL_VOLUME_BOUNDS, "adult", 2717)


def ear(**overrides) -> dict:
    """A normal right ear: flat 10 dB audiogram, type A tympanogram, reflex present,
    otoscopy performed and clear."""
    block = {
        "air_conduction_db": {"500": 10.0, "1000": 10.0, "2000": 10.0, "3000": 10.0,
                              "4000": 10.0, "6000": 10.0, "8000": 10.0},
        "bone_conduction_db": None,
        "air_bone_gap_db": None,
        "pta4_db": 10.0,
        "high_frequency_average_db": 10.0,
        "who_grade": "normal",
        "configuration": "flat",
        "notch": False,
        "tympanogram": {"type": "A", "peak_pressure_dapa": 0.0,
                        "canal_volume_cm3": 1.0, "compliance_mmho": 0.7, "width_dapa": 80.0},
        "acoustic_reflex": {"detected": True},
        "otoscopy": {"performed": True, "excessive_cerumen": False, "impacted_cerumen": False,
                     "collapsing_canal": False, "other_abnormality": False,
                     "abnormality_code": None, "possible_perforation": False, "normal": True},
    }
    for key, value in overrides.items():
        if key in ("tympanogram", "otoscopy", "acoustic_reflex") and isinstance(value, dict):
            block[key] = {**block[key], **value} if block[key] else value
        else:
            block[key] = value
    return block


def ctx(**overrides) -> dict:
    base = {
        "canal_volume_bounds": CANAL_VOLUME_BOUNDS,
        "canal_volume_threshold": CANAL_VOLUME_THRESHOLD,
        "history_noise_exposure": False,
        "noise_exposure_items": [],
        "age_years": 40.0,
        "age_band": "40-49",
        "interaural_pta4_difference": 0.0,
    }
    base.update(overrides)
    return base


def missing_inputs(result) -> list[str]:
    assert isinstance(result, R.Insufficient), f"expected Insufficient, got {result!r}"
    return result.missing


# --- R01 cerumen impaction ---------------------------------------------------


def test_r01_fires_on_impacted_cerumen():
    result = R.r01_cerumen_impaction(ear(otoscopy={"impacted_cerumen": True}), ctx())
    assert isinstance(result, R.Fired)
    assert result.disorder_id == "cerumen-impaction"
    assert result.confidence == "high"
    assert result.fired_on["otoscopy_impacted_cerumen"] is True


def test_r01_silent_on_a_clear_canal():
    assert R.r01_cerumen_impaction(ear(), ctx()) is None


def test_r01_excessive_cerumen_alone_does_not_fire():
    """Excessive and impacted are separate NHANES categories and only impacted is
    the disorder."""
    subject = ear(otoscopy={"excessive_cerumen": True, "impacted_cerumen": False})
    assert R.r01_cerumen_impaction(subject, ctx()) is None


def test_r01_reports_missing_otoscopy():
    subject = ear(otoscopy={"impacted_cerumen": None})
    assert missing_inputs(R.r01_cerumen_impaction(subject, ctx())) == [
        "otoscopy_impacted_cerumen"
    ]


# --- R02 otitis media with effusion ------------------------------------------


def type_b(volume: float) -> dict:
    return ear(tympanogram={"type": "B", "canal_volume_cm3": volume})


def test_r02_fires_on_type_b_with_a_normal_canal_volume():
    result = R.r02_ome(type_b(1.0), ctx())
    assert isinstance(result, R.Fired)
    assert result.disorder_id == "otitis-media-effusion"
    assert result.fired_on["ear_canal_volume"] == 1.0
    # The bound actually applied is recorded on the case, so a reviewer replacing it
    # can see which cases were decided under the old one.
    assert result.thresholds_used[0]["threshold"] == "canal_volume_normal_range_adult_cm3"
    # Computed from the NHANES distribution rather than cited, and it says so.
    assert result.thresholds_used[0]["basis"] == "data"
    assert result.thresholds_used[0]["review"] == "TODO(ent-review)"


def test_r02_silent_when_the_volume_is_above_the_normal_range():
    """A large canal volume on a flat trace is a hole, not fluid — that is R03."""
    assert R.r02_ome(type_b(3.0), ctx()) is None


def test_r02_silent_on_a_type_a_tympanogram():
    assert R.r02_ome(ear(), ctx()) is None


def test_r02_silent_when_otoscopy_saw_a_perforation():
    subject = type_b(1.0)
    subject["otoscopy"]["possible_perforation"] = True
    assert R.r02_ome(subject, ctx()) is None


def test_r02_reports_every_missing_input_at_once():
    subject = ear(tympanogram={"type": None, "canal_volume_cm3": None})
    assert missing_inputs(R.r02_ome(subject, ctx())) == [
        "tympanogram_type",
        "ear_canal_volume",
    ]


def test_r02_treats_an_unresolved_bound_as_insufficient_not_as_no_finding():
    """An unset threshold is indistinguishable from a missing measurement: in both
    cases the rule could not be evaluated, and in neither is a negative implied."""
    assert missing_inputs(R.r02_ome(type_b(1.0), ctx(canal_volume_bounds=None))) == [
        "ear_canal_volume_normal_range"
    ]


# --- R03 TM perforation, two independent paths -------------------------------


def test_r03_fires_on_the_otoscopic_path():
    subject = ear(otoscopy={"possible_perforation": True, "abnormality_code": 1.0})
    result = R.r03_tm_perforation(subject, ctx())
    assert isinstance(result, R.Fired)
    assert result.fired_on["path"] == "otoscopic"


def test_r03_otoscopic_path_does_not_need_a_tympanogram():
    """The otoscopic path is a direct observation, so it fires even when the
    tympanometric inputs the other path needs are absent."""
    subject = ear(
        otoscopy={"possible_perforation": True},
        tympanogram={"type": None, "canal_volume_cm3": None},
    )
    assert isinstance(R.r03_tm_perforation(subject, ctx()), R.Fired)


def test_r03_fires_on_the_tympanometric_path():
    result = R.r03_tm_perforation(type_b(3.0), ctx())
    assert isinstance(result, R.Fired)
    assert result.fired_on["path"] == "tympanometric"
    assert result.fired_on["ear_canal_volume"] == 3.0


def test_r03_silent_at_the_upper_bound_exactly():
    # The bound is exclusive: at the bound the volume is still normal, so this is R02.
    assert R.r03_tm_perforation(type_b(CANAL_VOLUME_BOUNDS[1]), ctx()) is None


def test_r02_and_r03_are_mutually_exclusive_on_a_type_b_trace():
    """Both rules run on every type B ear and are separated only by canal volume.
    Resolving overlaps is a review decision, so the engine must not have created one
    here by accident (docs/DISORDER_RULES.md review step 4)."""
    for volume in (0.7, 1.0, 2.0, 2.4, 3.0):
        subject = type_b(volume)
        fired = [
            r for r in (R.r02_ome(subject, ctx()), R.r03_tm_perforation(subject, ctx()))
            if isinstance(r, R.Fired)
        ]
        assert len(fired) <= 1, f"both fired at canal volume {volume}"


# --- R04 Eustachian tube dysfunction -----------------------------------------


def test_r04_fires_on_type_c_below_the_cutoff():
    subject = ear(tympanogram={"type": "C", "peak_pressure_dapa": -150.0})
    result = R.r04_etd(subject, ctx())
    assert isinstance(result, R.Fired)
    assert result.thresholds_used[0]["threshold"] == "type_c_peak_pressure_dapa"


def test_r04_fires_at_the_cutoff_exactly():
    subject = ear(tympanogram={"type": "C",
                               "peak_pressure_dapa": T.TYPE_C_PRESSURE_DAPA.value})
    assert isinstance(R.r04_etd(subject, ctx()), R.Fired)


def test_r04_silent_above_the_cutoff():
    subject = ear(tympanogram={"type": "C", "peak_pressure_dapa": -50.0})
    assert R.r04_etd(subject, ctx()) is None


def test_r04_reports_missing_pressure():
    subject = ear(tympanogram={"type": "C", "peak_pressure_dapa": None})
    assert missing_inputs(R.r04_etd(subject, ctx())) == ["middle_ear_pressure"]


# --- R09 noise-induced hearing loss ------------------------------------------


def test_r09_needs_both_the_notch_and_the_exposure():
    exposed = ctx(history_noise_exposure=True, noise_exposure_items=["occupational"])
    assert R.r09_nihl(ear(notch=True), exposed) is not None
    assert R.r09_nihl(ear(notch=False), exposed) is None
    assert R.r09_nihl(ear(notch=True), ctx(history_noise_exposure=False)) is None


def test_r09_records_that_medicolegal_criteria_were_applied_out_of_setting():
    """Coles is a medicolegal criterion and this is a cross-sectional screening
    survey. The mismatch is carried on the case rather than left to the reader."""
    exposed = ctx(history_noise_exposure=True, noise_exposure_items=["firearms"])
    result = R.r09_nihl(ear(notch=True), exposed)
    assert result.fired_on["criteria_applied_outside_intended_setting"] is True
    assert result.fired_on["noise_exposure_items"] == ["firearms"]
    assert result.confidence == "low"


def test_r09_reports_an_unevaluable_notch_separately_from_a_negative_one():
    assert missing_inputs(R.r09_nihl(ear(notch=None), ctx(history_noise_exposure=True))) == [
        "notch"
    ]
    assert missing_inputs(R.r09_nihl(ear(notch=True), ctx(history_noise_exposure=None))) == [
        "history_noise_exposure"
    ]


# --- R10 age-related hearing loss --------------------------------------------


def arhl_ctx(**overrides):
    return ctx(**{"age_years": 70.0, "age_band": "70-79",
                  "interaural_pta4_difference": 5.0, **overrides})


def test_r10_fires_on_symmetric_sloping_loss_over_the_age_cutoff():
    result = R.r10_arhl(ear(configuration="sloping"), arhl_ctx())
    assert isinstance(result, R.Fired)
    assert result.disorder_id == "presbycusis"
    assert result.fired_on["age_band"] == "70-79"


@pytest.mark.parametrize(
    "label, ear_overrides, ctx_overrides",
    [
        ("under the age cutoff", {"configuration": "sloping"}, {"age_years": 50.0}),
        ("flat audiogram", {"configuration": "flat"}, {}),
        ("type B tympanogram", {"configuration": "sloping",
                                "tympanogram": {"type": "B"}}, {}),
        # The notch exclusion is what keeps R09 and R10 mutually exclusive.
        ("notched", {"configuration": "sloping", "notch": True}, {}),
        ("asymmetric", {"configuration": "sloping"}, {"interaural_pta4_difference": 40.0}),
    ],
)
def test_r10_silent(label, ear_overrides, ctx_overrides):
    assert R.r10_arhl(ear(**ear_overrides), arhl_ctx(**ctx_overrides)) is None, label


def test_r10_reports_all_missing_inputs():
    subject = ear(configuration=None, notch=None)
    assert missing_inputs(R.r10_arhl(subject, arhl_ctx(age_years=None))) == [
        "age_band",
        "configuration",
        "notch",
    ]


# --- R13 loss-type surrogate -------------------------------------------------


def test_r13_silent_when_hearing_is_not_elevated():
    assert R.r13_loss_type_surrogate(ear(pta4_db=10.0), ctx()) is None


def test_r13_fires_at_the_who_normal_boundary():
    result = R.r13_loss_type_surrogate(ear(pta4_db=T.ELEVATED_PTA4_DB.value), ctx())
    assert isinstance(result, R.Fired)


@pytest.mark.parametrize(
    "tymp_type, reflex, outcome",
    [
        ("B", True, "middle-ear-involvement-likely"),
        ("C", True, "middle-ear-involvement-likely"),
        ("A", False, "middle-ear-involvement-likely"),
        ("A", True, "middle-ear-involvement-unlikely"),
        ("Ad", False, "middle-ear-involvement-likely"),
        ("Ad", True, "indeterminate"),
    ],
)
def test_r13_outcomes(tymp_type, reflex, outcome):
    subject = ear(pta4_db=40.0, tympanogram={"type": tymp_type},
                  acoustic_reflex={"detected": reflex})
    assert R.r13_loss_type_surrogate(subject, ctx()).fired_on["outcome"] == outcome


def test_r13_never_says_conductive_or_sensorineural():
    """This tier has no bone conduction, so it has no air-bone gap, so it may not use
    the vocabulary that term defines. Keeping them distinct is what stops the weaker
    inference reading as the stronger one."""
    for tymp_type in ("A", "As", "Ad", "B", "C"):
        for reflex in (True, False):
            subject = ear(pta4_db=40.0, tympanogram={"type": tymp_type},
                          acoustic_reflex={"detected": reflex})
            outcome = R.r13_loss_type_surrogate(subject, ctx()).fired_on["outcome"]
            assert "conductive" not in outcome
            assert "sensorineural" not in outcome


def test_r13_reports_a_missing_reflex():
    subject = ear(pta4_db=40.0, acoustic_reflex=None)
    assert missing_inputs(R.r13_loss_type_surrogate(subject, ctx())) == ["acoustic_reflex"]


# --- the engine --------------------------------------------------------------


def test_evaluate_records_every_unimplemented_rule_as_unevaluable():
    """Six rules cannot run on this tier. They are recorded with what they were
    missing rather than omitted, which is what stops an absent disorder from reading
    as a negative finding."""
    _, insufficient = R.evaluate(ear(), ctx())
    reported = {result.rule_id for result in insufficient}
    assert set(R.UNIMPLEMENTED_RULES) <= reported
    for rule_id, expected in R.UNIMPLEMENTED_RULES.items():
        entry = next(r for r in insufficient if r.rule_id == rule_id)
        assert entry.missing == list(expected)


def test_an_unimplemented_rule_names_the_implementation_when_its_inputs_are_present():
    """R07 is the one rule left unimplemented. With its input present, the blocker it
    records has to be the real one, not a false claim about the data."""
    results = {r.rule_id: r.missing for r in R.unevaluable(ear(otoscopy={"fungi": True}), ctx())}
    assert results["R07-otomycosis"] == [R.NOT_IMPLEMENTED]


def test_an_unimplemented_rule_reports_only_the_inputs_actually_absent():
    results = {r.rule_id: r.missing for r in R.unevaluable(ear(), ctx())}
    assert results["R07-otomycosis"] == ["otoscopy_fungi"]


# --- clinic rules and the demonstration paths ----------------------------------


def clinic(ear_block, approximate=False, side="right", **ctx_overrides):
    return R.evaluate(ear_block, ctx(**ctx_overrides), source="clinic", side=side,
                      approximate=approximate)


def fired_ids(result):
    return {f.rule_id for f in result[0]}


def missing_for(result, rule_id):
    return next(i.missing for i in result[1] if i.rule_id == rule_id)


def clinic_ear(**overrides):
    """A clinic right ear: no canal volume or pressure, bone conduction at 500 to 4000."""
    base = ear(
        tympanogram={"type": "A", "canal_volume_cm3": None, "peak_pressure_dapa": None},
        bone_conduction_db={"500": 10.0, "1000": 10.0, "2000": 10.0, "4000": 10.0},
        air_bone_gap_db={"500": 0.0, "1000": 0.0, "2000": 0.0, "4000": 0.0},
    )
    for key, value in overrides.items():
        if key in ("tympanogram", "otoscopy", "acoustic_reflex") and isinstance(value, dict):
            base[key] = {**(base[key] or {}), **value}
        else:
            base[key] = value
    return base


def loss(air, bone):
    """An ear with these PTA4 air and bone values flat across 500 to 4000 Hz."""
    freqs = ("500", "1000", "2000", "4000")
    return clinic_ear(
        pta4_db=float(air),
        air_conduction_db={f: float(air) for f in freqs},
        bone_conduction_db={f: float(bone) for f in freqs},
        air_bone_gap_db={f: float(air - bone) for f in freqs},
    )


@pytest.mark.parametrize("air,bone,rule_id", [
    (45, 10, "R12-conductive"),   # 35 dB gap, normal bone
    (50, 45, "R12-sensorineural"),  # 5 dB gap, raised bone
    (70, 40, "R12-mixed"),        # 30 dB gap, raised bone
])
def test_r12_classifies_from_the_air_bone_gap(air, bone, rule_id):
    result = clinic(loss(air, bone))
    assert rule_id in fired_ids(result)
    finding = next(f for f in result[0] if f.rule_id == rule_id)
    assert finding.fired_on["path"] == "computed" and finding.confidence == "moderate"


def test_r12_normal_hearing_is_no_finding():
    assert not {i for i in fired_ids(clinic(loss(15, 5))) if i.startswith("R12")}


def test_r12_gap_at_exactly_the_threshold_counts():
    """15 dB is significant, 14 is not: a hand-worked boundary."""
    assert "R12-conductive" in fired_ids(clinic(loss(25, 10)))
    assert "R12-conductive" not in fired_ids(clinic(loss(24, 10)))


def test_r12_records_agreement_with_the_clinic_record():
    subject = loss(45, 10)
    subject["clinic_record"] = {"loss_type": "sensorineural", "provenance": "test"}
    finding = next(f for f in clinic(subject)[0] if f.rule_id.startswith("R12"))
    assert finding.fired_on["agrees_with_clinic_record"] is False


def test_r12_falls_back_on_the_clinic_record_only_in_approximate_mode():
    subject = clinic_ear(bone_conduction_db=None, air_bone_gap_db=None, pta4_db=50.0)
    subject["clinic_record"] = {"loss_type": "mixed", "provenance": "test"}

    strict = clinic(subject)
    assert not {i for i in fired_ids(strict) if i.startswith("R12")}
    assert "bone_conduction_db" in missing_for(strict, "R12-loss-type")

    approx = clinic(subject, approximate=True)
    finding = next(f for f in approx[0] if f.rule_id == "R12-mixed")
    assert finding.fired_on["path"] == "clinic-recorded"
    assert finding.confidence == "low" and finding.fired_on["approximation"]


def test_r02_and_r04_clinic_paths_need_approximate_mode():
    type_b = clinic_ear(tympanogram={"type": "B", "canal_volume_cm3": None,
                                     "peak_pressure_dapa": None})
    assert "R02-ome" not in fired_ids(clinic(type_b))
    approx = clinic(type_b, approximate=True)
    assert "R02-ome" in fired_ids(approx)
    assert next(f for f in approx[0] if f.rule_id == "R02-ome").confidence == "low"

    type_c = clinic_ear(tympanogram={"type": "C", "canal_volume_cm3": None,
                                     "peak_pressure_dapa": None})
    assert "R04-etd" not in fired_ids(clinic(type_c))
    assert "R04-etd" in fired_ids(clinic(type_c, approximate=True))


def test_r02_clinic_path_refuses_when_a_perforation_is_seen():
    holed = clinic_ear(
        tympanogram={"type": "B", "canal_volume_cm3": None, "peak_pressure_dapa": None},
        otoscopy={"possible_perforation": True},
    )
    result = clinic(holed, approximate=True)
    assert "R02-ome" not in fired_ids(result)
    assert "R03-tm-perforation" in fired_ids(result)


def test_r03_fires_on_the_clinic_tympanogram_perforation_code_in_both_modes():
    coded = clinic_ear(tympanogram={"type": None, "coded_perforation": True})
    for approximate in (False, True):
        finding = next(f for f in clinic(coded, approximate)[0]
                       if f.rule_id == "R03-tm-perforation")
        assert finding.fired_on["path"] == "clinic-tympanogram-code"


def test_r05_needs_bulging_and_pain_on_the_same_ear():
    bulging = clinic_ear(otoscopy={"bulging": True})
    assert "R05-aom" in fired_ids(clinic(bulging, otalgia_sides=["right"]))
    assert "R05-aom" not in fired_ids(clinic(bulging, otalgia_sides=["left"]))
    assert missing_for(clinic(bulging, otalgia_sides=None), "R05-aom") == ["symptom_otalgia"]


def test_r05_records_when_the_patient_is_outside_the_guideline_ages():
    result = clinic(clinic_ear(otoscopy={"bulging": True}), otalgia_sides=["right"],
                    age_years=40.0)
    finding = next(f for f in result[0] if f.rule_id == "R05-aom")
    assert finding.fired_on["outside_guideline_age_range"] is True


def test_r08_is_demonstration_only_and_needs_both_inputs():
    holed = clinic_ear(otoscopy={"possible_perforation": True})
    assert missing_for(clinic(holed, history_chronic_infection=True), "R08-csom") == [
        R.APPROXIMATION_ONLY
    ]
    assert "R08-csom" in fired_ids(clinic(holed, True, history_chronic_infection=True))
    assert "R08-csom" not in fired_ids(clinic(holed, True, history_chronic_infection=False))


def test_r09_uses_the_4_and_6_khz_notch_only_in_approximate_mode():
    """A 4 kHz notch: 10 dB at 500-2000, 35 at 4000, 25 at 6000, 15 at 8000, no 3000."""
    notched = clinic_ear(
        air_conduction_db={"500": 10.0, "1000": 10.0, "2000": 10.0, "3000": None,
                           "4000": 35.0, "6000": 25.0, "8000": 15.0},
        notch=None,
    )
    assert "R09-nihl" not in fired_ids(clinic(notched, history_noise_exposure=True))
    approx = clinic(notched, True, history_noise_exposure=True)
    finding = next(f for f in approx[0] if f.rule_id == "R09-nihl")
    assert "3 kHz" in finding.fired_on["approximation"]


def test_nhanes_evaluation_is_unchanged_by_approximate_mode():
    """The demonstration paths are gated on the clinic source."""
    subject = ear(tympanogram={"type": "C", "peak_pressure_dapa": None})
    strict = R.evaluate(subject, ctx(), source="nhanes")
    approx = R.evaluate(subject, ctx(), source="nhanes", approximate=True)
    assert fired_ids(strict) == fired_ids(approx)
    assert [i.rule_id for i in strict[1]] == [i.rule_id for i in approx[1]]


def recorded(ear_block, side="right", **ctx_overrides):
    return R.evaluate(ear_block, ctx(**ctx_overrides), source="clinic", side=side,
                      mode="recorded")


def test_recorded_mode_runs_the_stand_ins_built_on_the_clinics_own_answers():
    """The middle mode: the clinic's type B and type C labels and the audiologist's
    recorded loss type may stand in, each labelled and at low confidence."""
    type_b = clinic_ear(tympanogram={"type": "B", "canal_volume_cm3": None,
                                     "peak_pressure_dapa": None})
    type_c = clinic_ear(tympanogram={"type": "C", "canal_volume_cm3": None,
                                     "peak_pressure_dapa": None})
    no_bone = clinic_ear(bone_conduction_db=None, air_bone_gap_db=None, pta4_db=50.0)
    no_bone["clinic_record"] = {"loss_type": "sensorineural", "provenance": "test"}

    for subject, rule_id, path in ((type_b, "R02-ome", "clinic-type-b-intact-drum"),
                                   (type_c, "R04-etd", "clinic-type-c-label"),
                                   (no_bone, "R12-sensorineural", "clinic-recorded")):
        finding = next(f for f in recorded(subject)[0] if f.rule_id == rule_id)
        assert finding.fired_on["path"] == path
        assert finding.confidence == "low" and finding.fired_on["approximation"]


def test_recorded_mode_leaves_out_the_inferred_stand_ins():
    """R08's history-based duration, R11's unverified dip and the 4-and-6-kHz notch
    are this code's guesses, not the clinic's answers, so the middle mode refuses them
    and says why."""
    holed = clinic_ear(otoscopy={"possible_perforation": True})
    result = recorded(holed, history_chronic_infection=True)
    assert "R08-csom" not in fired_ids(result)
    assert missing_for(result, "R08-csom") == [R.APPROXIMATION_ONLY]
    assert missing_for(result, "R11-otosclerosis") == [R.APPROXIMATION_ONLY]

    notched = clinic_ear(
        air_conduction_db={"500": 10.0, "1000": 10.0, "2000": 10.0, "3000": None,
                           "4000": 35.0, "6000": 25.0, "8000": 15.0},
        notch=None,
    )
    assert "R09-nihl" not in fired_ids(recorded(notched, history_noise_exposure=True))
    assert "R09-nihl" in fired_ids(clinic(notched, True, history_noise_exposure=True))


def test_recorded_mode_does_not_change_nhanes_evaluation():
    subject = ear(tympanogram={"type": "C", "peak_pressure_dapa": None})
    strict = R.evaluate(subject, ctx(), source="nhanes")
    middle = R.evaluate(subject, ctx(), source="nhanes", mode="recorded")
    assert fired_ids(strict) == fired_ids(middle)


def test_the_mode_is_resolved_from_either_spelling_and_never_guessed():
    assert R.resolve_mode(None) == "strict"
    assert R.resolve_mode(None, approximate=True) == "approximate"
    assert R.resolve_mode("recorded") == "recorded"
    with pytest.raises(ValueError):
        R.resolve_mode("lenient")
    with pytest.raises(ValueError):
        R.resolve_mode("strict", approximate=True)


def test_the_engines_source_gate_matches_the_rule_catalog():
    """Two declarations of the same fact: the engine decides what runs, the catalog
    is what the validator checks against. If they drift, a rule fires on a source the
    contract forbids and nothing notices until validate.py runs over shipped data."""
    import json
    from pathlib import Path

    catalog = json.loads(
        (Path(__file__).resolve().parents[2] / "contract/fixtures/rules.json").read_text()
    )
    declared = {rule["rule_id"]: set(rule["sources"]) for rule in catalog}

    for rule_id, _, sources in R.IMPLEMENTED_RULES:
        assert set(sources) == declared[rule_id], rule_id
        for produced in R.PRODUCES.get(rule_id, ()):
            assert set(sources) == declared[produced], produced
    for rule_id in R.UNIMPLEMENTED_RULES:
        assert rule_id in declared


def test_a_rule_the_source_gate_excludes_does_not_run():
    """R13 is nhanes-only: it is the surrogate for the tier that has no bone
    conduction, so a clinic ear must not get it."""
    elevated = ear(pta4_db=45.0)

    nhanes_fired, _ = R.evaluate(elevated, ctx(), source="nhanes")
    clinic_fired, clinic_missing = R.evaluate(elevated, ctx(), source="clinic")

    assert any(f.rule_id == "R13-loss-type-surrogate" for f in nhanes_fired)
    assert all(f.rule_id != "R13-loss-type-surrogate" for f in clinic_fired)
    assert all(m.rule_id != "R13-loss-type-surrogate" for m in clinic_missing)


def test_evaluate_on_a_normal_ear_fires_nothing():
    fired, _ = R.evaluate(ear(), ctx())
    assert fired == []


def test_evaluate_returns_fired_results_for_a_compound_ear():
    subject = ear(
        pta4_db=45.0,
        otoscopy={"impacted_cerumen": True},
        tympanogram={"type": "B", "canal_volume_cm3": 1.0},
        acoustic_reflex={"detected": False},
    )
    fired, _ = R.evaluate(subject, ctx())
    assert {result.rule_id for result in fired} == {
        "R01-cerumen-impaction",
        "R02-ome",
        "R13-loss-type-surrogate",
    }


def test_every_fired_result_carries_the_values_it_matched_on():
    """A reviewer has to be able to check a decision without rerunning the pipeline."""
    subject = ear(pta4_db=45.0, otoscopy={"impacted_cerumen": True},
                  tympanogram={"type": "C", "peak_pressure_dapa": -200.0},
                  acoustic_reflex={"detected": False})
    fired, _ = R.evaluate(subject, ctx())
    assert fired
    for result in fired:
        assert result.fired_on, result.rule_id
        assert result.confidence in ("high", "moderate", "low")
