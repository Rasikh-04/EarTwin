"""Measurement derivation.

The property under test throughout is the one the contract rests on: a value NHANES
did not measure comes out as None, and None never degrades into zero, into normal, or
into a partial average.
"""

import pytest

import nhanes_measurements as M


# --- clean: the sentinel and denormal handling -------------------------------


@pytest.mark.parametrize(
    "raw, expected",
    [
        (25.0, 25.0),
        (0.0, 0.0),
        # pandas decodes the SAS transport form of 0 dB as a denormal, which would
        # otherwise compare as a tiny positive number and pass tests it should fail.
        (5.4e-79, 0.0),
        (-1e-12, 0.0),
        (666.0, None),  # could not obtain a threshold at maximum output
        (888.0, None),  # could not test
        (999.0, None),
        (None, None),
        (float("nan"), None),
        ("not a number", None),
    ],
)
def test_clean_normalises_sentinels_and_denormals(raw, expected):
    assert M.clean(raw) == expected


def test_clean_keeps_real_values_that_resemble_sentinels():
    # 66.6 dB is a real threshold; only the exact sentinel codes are dropped.
    assert M.clean(66.6) == 66.6


@pytest.mark.parametrize(
    "raw, expected", [(1.0, True), (2.0, False), (9.0, None), (None, None), (888.0, None)]
)
def test_yes_no(raw, expected):
    assert M.yes_no(raw) is expected


# --- mean_of: partial averages are not comparable ----------------------------


def test_mean_of_rejects_partial_input():
    assert M.mean_of([10.0, 20.0, None, 30.0]) is None


def test_mean_of_rejects_empty():
    assert M.mean_of([]) is None


def test_mean_of_rounds_to_two_places():
    assert M.mean_of([10.0, 15.0, 20.0]) == 15.0
    assert M.mean_of([10.0, 10.0, 15.0]) == 11.67


# --- configuration -----------------------------------------------------------


def thresholds(overrides: dict | None = None) -> dict:
    """A flat 10 dB audiogram, overridable per frequency in Hz."""
    base = {str(f): 10.0 for f in M.FREQUENCIES}
    base.update({str(hz): value for hz, value in (overrides or {}).items()})
    return base


def test_configuration_flat():
    assert M.configuration(thresholds()) == "flat"


def test_configuration_sloping_at_the_boundary():
    # Low average 10, high average 25: delta is exactly the 15 dB boundary, which
    # the rule includes.
    audiogram = thresholds({4000: 25.0, 6000: 25.0, 8000: 25.0})
    assert M.configuration(audiogram) == "sloping"


def test_configuration_just_below_the_boundary_is_flat():
    audiogram = thresholds({4000: 24.0, 6000: 25.0, 8000: 25.0})
    assert M.configuration(audiogram) == "flat"


def test_configuration_rising():
    audiogram = thresholds({500: 40.0, 1000: 40.0, 2000: 40.0})
    assert M.configuration(audiogram) == "rising"


def test_configuration_is_none_when_a_frequency_is_missing():
    audiogram = thresholds({8000: None})
    assert M.configuration(audiogram) is None


# --- notch: Coles R3 ---------------------------------------------------------


def test_notch_detected_with_recovery_at_8k():
    # 4 kHz is 30 dB worse than the best preceding frequency and 8 kHz recovers.
    audiogram = thresholds({4000: 40.0, 8000: 15.0})
    assert M.notch(audiogram) is True


def test_no_notch_without_recovery_at_8k():
    # Same dip at 4 kHz, but 8 kHz is worse still: that is a slope, not a notch.
    audiogram = thresholds({4000: 40.0, 6000: 45.0, 8000: 50.0})
    assert M.notch(audiogram) is False


def test_no_notch_when_the_dip_is_shallower_than_the_depth():
    # 9 dB down, one short of the 10 dB Coles depth.
    audiogram = thresholds({4000: 19.0, 8000: 10.0})
    assert M.notch(audiogram) is False


def test_notch_at_the_exact_depth_boundary():
    audiogram = thresholds({4000: 20.0, 8000: 10.0})
    assert M.notch(audiogram) is True


def test_notch_is_none_when_an_input_frequency_is_missing():
    """An unevaluable criterion is not a negative one — this is the distinction the
    whole insufficient_input mechanism exists to preserve."""
    audiogram = thresholds({3000: None, 4000: 40.0, 8000: 15.0})
    assert M.notch(audiogram) is None


# --- age_band: no raw age ever reaches a public case -------------------------


@pytest.mark.parametrize(
    "age, band",
    [
        (0.0, "0-9"),
        (9.9, "0-9"),
        (10.0, "10-19"),
        (59.0, "50-59"),
        (79.0, "70-79"),
        # NHANES top-codes age at 80, so the last band is open ended by construction.
        (80.0, "80+"),
        (85.0, "80+"),
        (None, None),
    ],
)
def test_age_band(age, band):
    assert M.age_band(age) == band


@pytest.mark.parametrize("code, expected", [(1.0, "M"), (2.0, "F"), (3.0, None), (None, None)])
def test_sex(code, expected):
    assert M.sex(code) == expected


# --- ear_block ---------------------------------------------------------------


def nhanes_row(**overrides) -> dict:
    """A right-ear row with a flat 10 dB audiogram and a type A tympanogram."""
    row = {M.FREQUENCY_COLUMN[f].format(E="R"): 10.0 for f in M.FREQUENCIES}
    row["AUATYMTR"] = "Type A"
    row.update({template.format(E="R"): 1.0 for template in M.TYMPANOMETRY_COLUMNS.values()})
    row.update({column: 2.0 for column in M.OTOSCOPY_COLUMNS["right"].values()})
    row["AUXROTSP"] = 1.0  # otoscopy performed
    row["AUDROABC"] = None  # no abnormality code
    row.update(overrides)
    return row


def test_ear_block_never_reports_bone_conduction():
    """NHANES performs air conduction only in every cycle 1999-2020. Null here is
    what makes the air-bone gap uncomputable rather than zero, and contract check 9
    fails the build if it is ever populated on an NHANES case."""
    block = M.ear_block(nhanes_row(), "right", None)
    assert block["bone_conduction_db"] is None
    assert block["air_bone_gap_db"] is None


def test_ear_block_computes_pta4_over_the_four_defined_frequencies():
    row = nhanes_row(**{M.FREQUENCY_COLUMN[4000].format(E="R"): 50.0})
    block = M.ear_block(row, "right", None)
    # (10 + 10 + 10 + 50) / 4. 3 kHz, 6 kHz and 8 kHz are not in PTA4.
    assert block["pta4_db"] == 20.0
    assert block["who_grade"] == "mild"


def test_ear_block_pta4_is_none_when_a_pta4_frequency_is_missing():
    row = nhanes_row(**{M.FREQUENCY_COLUMN[2000].format(E="R"): 888.0})
    block = M.ear_block(row, "right", None)
    assert block["pta4_db"] is None
    assert block["who_grade"] is None


def test_ear_block_otoscopy_normal_requires_the_exam_to_have_happened():
    block = M.ear_block(nhanes_row(), "right", None)
    assert block["otoscopy"]["normal"] is True

    not_performed = M.ear_block(nhanes_row(AUXROTSP=2.0), "right", None)
    assert not_performed["otoscopy"]["normal"] is False


def test_ear_block_flags_the_possible_perforation_code():
    row = nhanes_row(AUXROABN=1.0, AUDROABC=M.ABNORMALITY_POSSIBLE_PERFORATION)
    block = M.ear_block(row, "right", None)
    assert block["otoscopy"]["possible_perforation"] is True
    assert block["otoscopy"]["normal"] is False


def test_ear_block_other_abnormality_codes_are_not_perforations():
    row = nhanes_row(AUXROABN=1.0, AUDROABC=4.0)
    assert M.ear_block(row, "right", None)["otoscopy"]["possible_perforation"] is False


def test_ear_block_maps_tympanogram_type_and_carries_provenance():
    block = M.ear_block(nhanes_row(AUATYMTR="Type AS"), "right", None)
    assert block["tympanogram"]["type"] == "As"
    assert block["tympanogram"]["provenance"].startswith("P_AUX ")


def test_ear_block_unknown_tympanogram_type_is_none_not_a_guess():
    block = M.ear_block(nhanes_row(AUATYMTR="Could not obtain"), "right", None)
    assert block["tympanogram"]["type"] is None


def test_ear_block_reads_the_requested_ear_only():
    """The left columns are absent from this row, so a left block must come back
    empty rather than silently reading the right ear's values."""
    block = M.ear_block(nhanes_row(), "left", None)
    assert all(value is None for value in block["air_conduction_db"].values())
    assert block["pta4_db"] is None
