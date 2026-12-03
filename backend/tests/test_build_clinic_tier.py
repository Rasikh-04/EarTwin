"""The clinic projection, tested on the property it exists to guarantee.

A clinic record is one object holding both halves of the thing the whole design
keeps apart. The projection is the only place they are separated, so a defect here
is not a wrong number on a page — it is an identified patient in a public file.
These tests are written against that failure, not against the happy path.
"""

import json
from pathlib import Path

import pytest

import build_clinic_tier as B

REPO_ROOT = Path(__file__).resolve().parents[2]
DEMO_EXPORT = REPO_ROOT / "backend/derive/fixtures/clinic-demo-export.json"


@pytest.fixture(scope="module")
def demo_records() -> list[dict]:
    export = json.loads(DEMO_EXPORT.read_text())
    return sorted(export["records"], key=lambda r: r["record_id"])


@pytest.fixture(scope="module")
def projected(demo_records) -> list[dict]:
    return [
        B.build_case(record, f"efp-{n:03d}", "test")
        for n, record in enumerate(demo_records, start=1)
    ]


# --- the tier separation ------------------------------------------------------


def test_no_identifier_field_survives_the_projection(projected):
    for case in projected:
        found = [key for _, key in B.walk_keys(case) if key in B.IDENTIFIER_DENYLIST]
        assert found == [], f"{case['case_id']} leaked {found}"


def test_no_identity_value_survives_the_projection(projected, demo_records):
    """Stronger than the field check: a name copied into a differently-named field
    would pass the denylist and still be an identified case."""
    serialized = json.dumps(projected)
    for record in demo_records:
        for field, value in record["identity"].items():
            if field == "sex":
                continue  # sex is published as anonymized_meta.sex, by contract.
            assert str(value) not in serialized, f"{field} value reached the public case"


def test_the_projection_publishes_a_band_and_never_an_age_or_a_date(projected):
    """The raw age is computed — R10 needs it — but it stays in the evaluation
    context. What the case file carries is the band."""
    for case in projected:
        assert case["anonymized_meta"]["age_band"] in ("60-69", "30-39")
        keys = {key for _, key in B.walk_keys(case)}
        assert "age_years" not in keys
        assert "exam_date" not in keys


def test_assert_deidentified_aborts_rather_than_stripping(projected):
    """The response to a leak is to stop. Stripping the field and continuing would
    make the projection silently lossy in exactly the case that matters."""
    leaky = json.loads(json.dumps(projected[0]))
    leaky["measurements"]["right"]["otoscopy"]["comment"] = "seen with Dr X at home"

    with pytest.raises(SystemExit):
        B.assert_deidentified(leaky)


def test_the_identity_half_carries_no_clinical_value(demo_records):
    entry = B.identity_entry(demo_records[0], "efp-001")

    assert entry["case_id"] == "efp-001"
    assert entry["full_name"].startswith("DEMO PATIENT ONE")
    for clinical in ("measurements", "derived", "pta4_db", "air_conduction_db"):
        assert clinical not in entry


def test_the_two_halves_share_only_the_case_id(projected, demo_records):
    entry = B.identity_entry(demo_records[0], "efp-001")
    case = projected[0]

    shared = set(entry) & set(case)
    assert shared == {"case_id"}


# --- the derivation -----------------------------------------------------------


def test_clinic_cases_do_not_run_the_public_tier_surrogate(projected):
    """R13 is nhanes-only in the contract. It infers middle ear involvement from
    mechanics because the public tier has no bone conduction; running it on a record
    that has an air-bone gap would apply the weaker proxy over the real measurement."""
    for case in projected:
        assert all(d["rule_id"] != "R13-loss-type-surrogate" for d in case["derived"])


def test_a_rule_the_source_excludes_is_not_recorded_as_missing_an_input(projected):
    reported = {e["rule_id"] for case in projected for e in case["insufficient_input"]}
    assert "R13-loss-type-surrogate" not in reported


def test_demonstration_only_rules_say_so_in_strict_mode(projected):
    """R08 and R11 only run with --approximate. In strict mode they must name that as
    the reason, not claim an input is missing that the case plainly carries."""
    for case in projected:
        assert case["evaluation_mode"] == "strict"
        for entry in case["insufficient_input"]:
            if entry["rule_id"] in ("R08-csom", "R11-otosclerosis"):
                assert entry["missing"] == ["runs-only-in-demonstration-mode"]


def test_strict_mode_never_produces_an_approximated_finding(projected):
    for case in projected:
        for finding in case["derived"]:
            assert "approximation" not in finding["fired_on"], finding["rule_id"]


def test_approximate_mode_labels_every_approximated_finding(demo_records):
    """Each demonstration path writes a plain statement of what it stood in for."""
    cases = [
        B.build_case(record, f"efp-{n:03d}", "test", approximate=True)
        for n, record in enumerate(demo_records, start=1)
    ]
    for case in cases:
        assert case["evaluation_mode"] == "approximate"
        for finding in case["derived"]:
            approx = finding["fired_on"].get("approximation")
            if approx is not None:
                assert len(approx) > 40 and finding["confidence"] in ("low", "moderate")


def test_recorded_mode_keeps_only_the_stand_ins_the_clinic_recorded(demo_records):
    """The middle mode records itself on the case and never carries an inferred
    stand-in: no R08, no R11, no 4-and-6-kHz notch."""
    cases = [
        B.build_case(record, f"efp-{n:03d}", "test", mode="recorded")
        for n, record in enumerate(demo_records, start=1)
    ]
    for case in cases:
        assert case["evaluation_mode"] == "recorded"
        for finding in case["derived"]:
            assert finding["rule_id"] not in ("R08-csom", "R11-otosclerosis")
            assert "3 kHz" not in finding["fired_on"].get("approximation", "")


def test_clinic_only_lists_and_links_these_cases_and_nothing_else(
    projected, tmp_path, monkeypatch
):
    cases_dir = tmp_path / "cases"
    cases_dir.mkdir()
    monkeypatch.setattr(B, "CASES_DIR", cases_dir)
    monkeypatch.setattr(B, "DATA_DIR", tmp_path)
    (cases_dir / "index.json").write_text(json.dumps([{"case_id": "nhanes-1"}]))
    for name in ("nhanes-1.json", "efp-001.json", "efp-099.json"):
        (cases_dir / name).write_text("{}")
    catalog = B.refreshed_catalog()
    for disorder in catalog:
        disorder["case_ids"], disorder["cases"] = ["nhanes-1"], [{"case_id": "nhanes-1"}]
    (tmp_path / "disorders.json").write_text(json.dumps(catalog))

    ids = {case["case_id"] for case in projected}
    assert {entry["case_id"] for entry in B.merge_index(projected, clinic_only=True)} == ids
    assert "nhanes-1" in {e["case_id"] for e in B.merge_index(projected)}

    linked = {i for d in B.merge_disorders(projected, clinic_only=True) for i in d["case_ids"]}
    assert linked <= ids

    # efp-001 is rebuilt this run; efp-099 is left over from a larger earlier one.
    assert [p.name for p in B.stale_case_files(projected)] == ["efp-099.json", "nhanes-1.json"]


def test_canal_volume_rules_report_the_missing_range_rather_than_borrowing_one(projected):
    """The NHANES percentile bounds are a property of that survey's distribution.
    R02 and R03 record that they had no range rather than comparing against it."""
    for case in projected:
        for entry in case["insufficient_input"]:
            if entry["rule_id"] in ("R02-ome", "R03-tm-perforation"):
                assert "ear_canal_volume_normal_range" in entry["missing"]


def test_air_bone_gap_is_null_where_either_side_was_not_measured(projected):
    right = projected[0]["measurements"]["right"]

    assert right["air_bone_gap_db"]["500"] == 0.0
    # Bone conduction is not tested at 6 and 8 kHz, so there is no gap there.
    assert right["air_bone_gap_db"]["6000"] is None
    assert right["air_bone_gap_db"]["8000"] is None


def test_air_bone_gap_is_null_when_bone_conduction_was_never_done():
    assert B.air_bone_gap({"500": 40.0}, None) is None


def test_a_frequency_the_clinic_did_not_test_is_null_not_absent():
    """A missing frequency must round-trip as measured-nothing, never as omitted,
    because the audiogram component plots what it is given."""
    partial = B.threshold_set({"500": 20, "1000": 25})

    assert partial["4000"] is None
    assert set(partial) == {"500", "1000", "2000", "3000", "4000", "6000", "8000"}


def test_derived_findings_carry_clinic_provenance(projected):
    for case in projected:
        for entry in case["derived"]:
            assert "clinic record DEMO-" in entry["provenance"]


# --- identifiers and shape ----------------------------------------------------


def test_case_ids_are_assigned_from_the_sorted_record_order(projected):
    assert [c["case_id"] for c in projected] == ["efp-001", "efp-002"]


def test_a_projected_case_is_source_clinic_and_tier_public(projected):
    for case in projected:
        assert case["source"] == "clinic"
        assert case["tier"] == "public"
        assert case["review_status"] == "pending"


def test_years_between_returns_none_for_an_unparseable_date():
    assert B.years_between(None, "2026-03-14") is None
    assert B.years_between("not-a-date", "2026-03-14") is None


def test_the_denylist_matches_the_one_the_contract_enforces():
    """These are deliberately two constants. If they drift, the projection can write
    something the gate then rejects — or worse, stop checking something the gate does."""
    import validate as V

    assert B.IDENTIFIER_DENYLIST == V.IDENTIFIER_DENYLIST
