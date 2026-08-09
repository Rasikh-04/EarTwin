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


def test_evaluate_records_every_clinic_only_rule_as_unevaluable():
    """Six rules cannot run on this tier. They are recorded with what they were
    missing rather than omitted, which is what stops an absent disorder from reading
    as a negative finding."""
    _, insufficient = R.evaluate(ear(), ctx())
    reported = {result.rule_id for result in insufficient}
    assert set(R.CLINIC_ONLY_MISSING) <= reported
    for rule_id, expected in R.CLINIC_ONLY_MISSING.items():
        entry = next(r for r in insufficient if r.rule_id == rule_id)
        assert entry.missing == expected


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
