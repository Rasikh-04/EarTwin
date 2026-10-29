"""The Audimed adapter: reading decisions, and the guarantee nothing identifying rides along."""

import sys
from collections import Counter
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "audimed"))

import pytest

import build_clinic_tier as B
import to_export as X

AS_OF = date(2026, 9, 26)


def row(**overrides):
    base = {
        "id": 7, "name": "Test Person", "dateofbirth": "1950-01-01 00:00:00", "gender": "male",
        "city": "Somewhere", "mobileno": "0300", "presenting_complaint": "ringing",
        "pta_ac_r_fivehundred": "20", "pta_ac_r_onek": "25", "pta_ac_r_twok": "35",
        "pta_ac_r_fourk": "50", "pta_ac_r_eightk": "NR", "pta_ac_r_sixk": "NA.",
        "pta_bc_r_fivehundred": "10", "pta_bc_r_sixk": "0",
        "impedence_audiometry_r_typea": "Type A", "ear_drum_perforation_r": "Normal",
        "acoustic_reflex_r_present": "Present", "loud_noise_exposure": "Occupational",
    }
    return {**base, **overrides}


@pytest.mark.parametrize("cell,expected", [
    ("25", 25.0), (" 25. ", 25.0), ("NA", None), ("na.", None), (".", None),
    ("NR", None), ("", None), (None, None), ("999", None),
])
def test_threshold_cells(cell, expected):
    assert X.threshold(cell) == expected


def test_no_response_is_counted_not_guessed():
    tally = Counter()
    X.threshold("NR.", tally)
    assert tally["no_response"] == 1


def test_bone_conduction_ignores_the_zero_placeholder_above_4k():
    bone = X.ear(row(), "r", Counter())["bone_conduction_db"]
    assert "6000" not in bone and bone["500"] == 10.0


def test_perforation_state_sets_the_flag_the_rule_engine_reads():
    scope = X.otoscopy(row(ear_drum_perforation_r="Perforation"), "r")
    assert scope["possible_perforation"] is True and scope["normal"] is False


def test_not_seen_drum_leaves_findings_unknown_not_false():
    scope = X.otoscopy(row(ear_drum_perforation_r="Not seen"), "r")
    assert scope["possible_perforation"] is None and scope["normal"] is None


def test_implausible_birth_date_is_excluded_and_listed():
    records, excluded, _ = X.convert([row(), row(id=8, dateofbirth="1800-01-01 00:00:00")],
                                     AS_OF, "salt")
    assert len(records) == 1 and excluded[0]["id"] == 8


def test_record_id_is_salted_so_case_order_is_not_clinic_order():
    assert X.opaque_record_id(7, "a") != X.opaque_record_id(7, "b")
    assert "7" != X.opaque_record_id(7, "a")


def test_projected_case_carries_no_identifier_and_derives_findings():
    record = X.to_record(row(), AS_OF, "salt", Counter())
    case = B.build_case(record, "efp-001", "test")
    B.assert_deidentified(case)
    assert case["anonymized_meta"] == {"age_band": "70-79", "sex": "M"}
    assert "Test Person" not in str(case) and "ringing" not in str(case)
