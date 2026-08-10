"""The contract validator, exercised against data engineered to break it.

The shipped data is clean, so running the validator over it only proves the checks
do not false-positive. These tests prove they actually fire. Check 8 gets the most
attention: it is the one that protects the tier separation, and a silent failure
there is the failure mode the whole two-tier design exists to prevent.
"""

from pathlib import Path

import pytest

import validate as V


@pytest.fixture
def report() -> V.Report:
    return V.Report()


def public_case(**overrides) -> dict:
    """A minimal, valid public NHANES case."""
    case = {
        "case_id": "nhanes-1",
        "source_dataset": "NHANES 2017-2020 pre-pandemic",
        "source": "nhanes",
        "tier": "public",
        "anonymized_meta": {"age_band": "40-49", "sex": "F"},
        "measurements": {
            "right": {"bone_conduction_db": None, "air_bone_gap_db": None},
            "left": {"bone_conduction_db": None, "air_bone_gap_db": None},
        },
        "derived": [],
        "insufficient_input": [],
        "structure_mappings": [],
        "review_status": "pending",
    }
    case.update(overrides)
    return case


def as_cases(case: dict) -> dict:
    return {case["case_id"]: (case, Path(f"{case['case_id']}.json"))}


def run_cases(case: dict, report: V.Report, *, rules=None, structure_ids=frozenset()) -> V.Report:
    rules = rules or []
    V.check_cases(as_cases(case), set(structure_ids), {r["rule_id"] for r in rules},
                  rules, report)
    return report


def errors_for(report: V.Report, check: str) -> list[str]:
    return [e for e in report.errors if e.startswith(f"[{check}]")]


# --- check 8: the tier separation --------------------------------------------


@pytest.mark.parametrize("field", sorted(V.IDENTIFIER_DENYLIST))
def test_check8_rejects_every_denylisted_field_at_the_top_level(field, report):
    run_cases(public_case(**{field: "anything"}), report)
    assert errors_for(report, "tier-separation"), f"{field} passed through"


def test_check8_finds_a_denylisted_field_nested_arbitrarily_deep():
    """Structural, not by inspection — an identifier smuggled into a nested block is
    the realistic accident, not one added at the top level."""
    report = V.Report()
    case = public_case()
    case["derived"] = [{"rule_id": "R01-x", "notes": {"context": {"full_name": "A B"}}}]
    run_cases(case, report)
    assert any("full_name" in e for e in errors_for(report, "tier-separation"))


def test_check8_finds_a_denylisted_field_inside_a_list():
    report = V.Report()
    case = public_case()
    case["structure_mappings"] = [{"structure_id": "ear-r-auricle", "rule_id": "R01-x",
                                   "city": "Peshawar"}]
    run_cases(case, report, structure_ids={"ear-r-auricle"},
              rules=[{"rule_id": "R01-x", "disorder_id": "d", "sources": ["nhanes"]}])
    assert any("'city'" in e for e in errors_for(report, "tier-separation"))


def test_check8_does_not_scan_clinic_tier_cases(report):
    """The clinic tier is where identified data is allowed to exist. Scanning it would
    make the check meaningless rather than stricter."""
    run_cases(public_case(tier="clinic", full_name="A B"), report)
    assert errors_for(report, "tier-separation") == []


def test_check8_passes_a_clean_public_case(report):
    run_cases(public_case(), report)
    assert report.errors == []


def test_denylist_covers_every_identity_field_the_contract_defines():
    """The denylist and the identity shape have to move together. If a field is added
    to Identity without being denied here, it can reach a public case unnoticed."""
    identity_fields = {
        "full_name", "date_of_birth", "address", "city", "facility",
        "telephoneno", "mobileno", "mother_name", "father_name",
        "presenting_complaint", "comment",
    }
    assert identity_fields <= V.IDENTIFIER_DENYLIST


# --- check 9: NHANES has no bone conduction ----------------------------------


@pytest.mark.parametrize("field", ["bone_conduction_db", "air_bone_gap_db"])
@pytest.mark.parametrize("side", ["right", "left"])
def test_check9_rejects_bone_conduction_on_an_nhanes_case(field, side, report):
    case = public_case()
    case["measurements"][side][field] = 15.0
    run_cases(case, report)
    assert any(field in e and side in e for e in errors_for(report, "cases"))


def test_check9_rejects_a_zero_air_bone_gap():
    """Zero is the dangerous value: it reads as "no conductive component measured"
    when in fact nothing was measured at all."""
    report = V.Report()
    case = public_case()
    case["measurements"]["right"]["air_bone_gap_db"] = 0.0
    run_cases(case, report)
    assert errors_for(report, "cases")


def test_check9_allows_bone_conduction_on_a_clinic_source_case(report):
    """A de-identified clinic case is tier public but source clinic, and it legitimately
    carries bone conduction. Conflating tier with source is the mistake this guards."""
    case = public_case(source="clinic", case_id="efp-001")
    case["measurements"]["right"]["bone_conduction_db"] = 15.0
    run_cases(case, report)
    assert errors_for(report, "cases") == []


# --- check 3: derived entries resolve ----------------------------------------


RULE = {"rule_id": "R01-cerumen-impaction", "disorder_id": "cerumen-impaction",
        "sources": ["nhanes"]}
CLINIC_RULE = {"rule_id": "R11-otosclerosis", "disorder_id": "otosclerosis",
               "sources": ["clinic"]}


def test_check3_rejects_an_unknown_rule_id(report):
    case = public_case(derived=[{"rule_id": "R99-invented", "disorder_id": "x"}])
    run_cases(case, report, rules=[RULE])
    assert any("R99-invented" in e for e in errors_for(report, "cases"))


def test_check3_rejects_a_disorder_the_rule_does_not_produce(report):
    case = public_case(derived=[{"rule_id": RULE["rule_id"], "disorder_id": "otosclerosis"}])
    run_cases(case, report, rules=[RULE])
    assert any("produces" in e for e in errors_for(report, "cases"))


def test_check3_rejects_a_clinic_only_rule_firing_on_nhanes_data(report):
    """R11 needs bone conduction. If it ever appears on an NHANES case, either the
    rule ran on data it does not have or the case is mislabelled."""
    case = public_case(derived=[{"rule_id": CLINIC_RULE["rule_id"],
                                 "disorder_id": "otosclerosis"}])
    run_cases(case, report, rules=[RULE, CLINIC_RULE])
    assert any("cannot run on nhanes" in e for e in errors_for(report, "cases"))


def test_check3_rejects_an_unknown_insufficient_input_rule(report):
    case = public_case(insufficient_input=[{"rule_id": "R99-invented", "missing": []}])
    run_cases(case, report, rules=[RULE])
    assert any("R99-invented" in e for e in errors_for(report, "cases"))


def test_case_id_must_match_its_filename(report):
    case = public_case()
    V.check_cases({"nhanes-2": (case, Path("nhanes-2.json"))}, set(), set(), [], report)
    assert any("does not match filename" in e for e in report.errors)


# --- check 5: structure mappings resolve -------------------------------------


def test_check5_rejects_an_unknown_structure(report):
    case = public_case(structure_mappings=[
        {"structure_id": "ear-r-invented", "rule_id": RULE["rule_id"]}
    ])
    run_cases(case, report, rules=[RULE], structure_ids={"ear-r-auricle"})
    assert any("ear-r-invented" in e for e in errors_for(report, "cases"))


# --- checks 1 and 2: structure identity and the parent graph ------------------


def structure(sid: str, parent: str | None = None) -> dict:
    return {"structure_id": sid, "name": sid, "parent_structure_id": parent,
            "mesh_status": "verified"}


def test_check2_rejects_an_unresolvable_parent(report):
    V.check_structures([structure("ear-r-stapes", parent="ear-r-ossicles")], report, False)
    assert any("does not resolve" in e for e in report.errors)


def test_check2_rejects_a_cycle_in_the_parent_graph(report):
    V.check_structures(
        [structure("a", parent="b"), structure("b", parent="a")], report, False
    )
    assert any("cycle" in e.lower() for e in report.errors)


def test_check1_rejects_a_duplicate_structure_id(report):
    V.check_structures([structure("ear-r-auricle"), structure("ear-r-auricle")], report, False)
    assert any("duplicate" in e for e in report.errors)


def test_check2_accepts_a_valid_chain(report):
    V.check_structures(
        [structure("ear-r-ossicles"), structure("ear-r-stapes", parent="ear-r-ossicles")],
        report,
        False,
    )
    assert report.errors == []


# --- check 6: the measurement vocabulary is closed ---------------------------


def rule(**overrides) -> dict:
    base = {"rule_id": "R01-cerumen-impaction", "disorder_id": "cerumen-impaction",
            "sources": ["nhanes"], "required_inputs": ["otoscopy_impacted_cerumen"],
            "citations": ["PMID:1"], "review_status": "pending"}
    base.update(overrides)
    return base


DISORDER = {"disorder_id": "cerumen-impaction", "name": "Cerumen impaction",
            "derived_by_rules": ["R01-cerumen-impaction"], "description": "x",
            "description_source": "PMID:1", "affected_structures": []}


def test_check6_rejects_an_input_outside_the_vocabulary(report):
    """A typo here silently disables a rule, which is why the vocabulary is closed."""
    V.check_rules([rule(required_inputs=["otoscopy_impacted_cerumin"])], [DISORDER],
                  report, False)
    assert any("otoscopy_impacted_cerumin" in e for e in report.errors)


def test_check4_rejects_a_rule_whose_disorder_does_not_exist(report):
    V.check_rules([rule(disorder_id="invented")], [DISORDER], report, False)
    assert report.errors


# --- the shipping gate -------------------------------------------------------


def test_needs_source_is_a_warning_on_a_working_branch_and_an_error_when_shipping():
    working, shipping = V.Report(), V.Report()
    blocked = rule(citations=[V.NEEDS_SOURCE])
    V.check_rules([blocked], [DISORDER], working, False)
    V.check_rules([blocked], [DISORDER], shipping, True)

    assert working.errors == [] and working.warnings
    assert shipping.errors


# --- check 11: unsourced prose is visible debt, not silence -------------------


def described_structure(sid: str, description: str, source: str | None) -> dict:
    return {"structure_id": sid, "name": sid, "parent_structure_id": None,
            "mesh_status": "verified", "normal_function_description": description,
            "description_source": source}


def test_check11_counts_unsourced_structure_descriptions_and_blocks_shipping():
    """These 63 fields were invisible to the gate before: not flagged even under
    --shipping, so the debt did not appear anywhere CI could see it."""
    working, shipping = V.Report(), V.Report()
    structures = [described_structure("ear-r-cochlea", V.NEEDS_SOURCE, None)]
    V.check_structures(structures, working, False)
    V.check_structures(structures, shipping, True)

    assert working.errors == []
    assert any("normal_function_description" in w for w in working.warnings)
    assert any("normal_function_description" in e for e in shipping.errors)


def test_check11_rejects_a_structure_description_with_no_source_in_every_mode():
    """A filled description without a citation is worse than an empty one: it reads
    as reviewed. That is an error whether or not the build is shipping."""
    report = V.Report()
    V.check_structures(
        [described_structure("ear-r-cochlea", "Transduces sound into neural firing.", None)],
        report, False,
    )
    assert any("description_source is null" in e for e in errors_for(report, "structures"))


def test_check11_accepts_a_sourced_structure_description(report):
    V.check_structures(
        [described_structure("ear-r-cochlea", "Transduces sound.", "PMID:1")], report, False
    )
    assert report.errors == [] and report.warnings == []


def test_check11_counts_unsourced_disorder_descriptions_and_blocks_shipping():
    working, shipping = V.Report(), V.Report()
    disorders = [dict(DISORDER, description=V.NEEDS_SOURCE, description_source=None)]
    V.check_disorders(disorders, set(), working, False)
    V.check_disorders(disorders, set(), shipping, True)

    assert working.errors == []
    assert any("NEEDS_SOURCE description" in w for w in working.warnings)
    assert any("NEEDS_SOURCE description" in e for e in shipping.errors)


def test_summarize_ids_caps_the_listing_but_never_the_count():
    summary = V.summarize_ids([f"s{n:02d}" for n in range(20)], limit=3)
    assert summary == "s00, s01, s02 and 17 more"
