#!/usr/bin/env python3
"""Contract validator for EarTwin.

Runs the checks listed in docs/DATA_CONTRACT.md. A red validator blocks merge.

Usage:
    python contract/validate.py                      # validate the fixtures
    python contract/validate.py --data frontend/public/data --assets frontend/public/assets
    python contract/validate.py --shipping           # also fail on NEEDS_SOURCE

JSON Schema validation runs only if `jsonschema` is installed. The structural and
cross-reference checks below run regardless, and they are the ones that carry the
safety properties, so the validator is useful without the dependency.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

CONTRACT_DIR = Path(__file__).resolve().parent
REPO_ROOT = CONTRACT_DIR.parent

# Fields that must never appear anywhere inside a public-tier case file.
# This is the check that protects the tier separation. See docs/ARCHITECTURE.md.
IDENTIFIER_DENYLIST = {
    "full_name", "name", "mother_name", "father_name",
    "address", "city", "facility",
    "telephoneno", "mobileno", "telephone", "mobile", "phone",
    "date_of_birth", "dateofbirth", "dob",
    "presenting_complaint", "comment",
}

MEASUREMENT_VOCABULARY = {
    "air_conduction_db", "bone_conduction_db", "air_bone_gap_db",
    "pta4_db", "high_frequency_average_db", "configuration",
    "notch", "who_grade", "age_band",
    "tympanogram_type", "ear_canal_volume", "middle_ear_pressure",
    "tympanometric_width", "static_compliance", "acoustic_reflex",
    "otoscopy_impacted_cerumen", "otoscopy_excessive_cerumen", "otoscopy_perforation",
    "otoscopy_bulging", "otoscopy_inflammation", "otoscopy_fungi",
    "otoscopy_discharge", "symptom_otalgia", "symptom_tinnitus",
    "symptom_vertigo", "history_noise_exposure", "history_chronic_infection",
    "tympanogram_coded_perforation", "otoscopy_dullness", "clinic_loss_type",
}

NEEDS_SOURCE = "NEEDS_SOURCE"


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, check: str, message: str) -> None:
        self.errors.append(f"[{check}] {message}")

    def warn(self, check: str, message: str) -> None:
        self.warnings.append(f"[{check}] {message}")

    @property
    def ok(self) -> bool:
        return not self.errors


def flag_needs_source(report: Report, check: str, message: str, shipping: bool) -> None:
    """NEEDS_SOURCE is a warning on a working branch and an error in front of a reviewer."""
    if shipping:
        report.error(check, message)
    else:
        report.warn(check, message)


def summarize_ids(ids: list[str], limit: int = 8) -> str:
    """Names a few offenders and counts the rest. Dumping all 63 unsourced structures
    on every run trains a reader to skip the line, which defeats the point of it."""
    ordered = sorted(ids)
    suffix = f" and {len(ordered) - limit} more" if len(ordered) > limit else ""
    return ", ".join(ordered[:limit]) + suffix


def load_json(path: Path):
    with path.open() as handle:
        return json.load(handle)


def walk_keys(node, path="$"):
    """Yield (json_path, key) for every object key in a nested structure."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield f"{path}.{key}", key
            yield from walk_keys(value, f"{path}.{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from walk_keys(value, f"{path}[{index}]")


def check_schemas(data_dir: Path, cases: dict, report: Report) -> None:
    try:
        import jsonschema
    except ImportError:
        report.warn("schema", "jsonschema not installed, skipping JSON Schema validation")
        return

    pairs = [
        ("structure.schema.json", data_dir / "structures.json"),
        ("disorder.schema.json", data_dir / "disorders.json"),
        ("rule.schema.json", data_dir / "rules.json"),
        ("threshold.schema.json", data_dir / "thresholds.json"),
    ]
    for schema_name, doc_path in pairs:
        if not doc_path.exists():
            continue
        schema = load_json(CONTRACT_DIR / "schema" / schema_name)
        try:
            jsonschema.validate(load_json(doc_path), schema)
        except jsonschema.ValidationError as exc:
            report.error("schema", f"{doc_path.name}: {exc.message} at {list(exc.absolute_path)}")

    case_schema_path = CONTRACT_DIR / "schema" / "case.schema.json"
    if case_schema_path.exists():
        case_schema = load_json(case_schema_path)
        for case_id, (case, path) in cases.items():
            try:
                jsonschema.validate(case, case_schema)
            except jsonschema.ValidationError as exc:
                report.error("schema", f"{path.name}: {exc.message} at {list(exc.absolute_path)}")


def check_structures(structures: list, report: Report, shipping: bool) -> set[str]:
    """Checks 1, 2 and 11: identity, parent resolution, no cycles, sourced prose."""
    ids = set()
    for structure in structures:
        sid = structure["structure_id"]
        if sid in ids:
            report.error("structures", f"duplicate structure_id {sid}")
        ids.add(sid)

    by_id = {s["structure_id"]: s for s in structures}
    for structure in structures:
        parent = structure.get("parent_structure_id")
        if parent is not None and parent not in by_id:
            report.error(
                "structures",
                f"{structure['structure_id']} parent_structure_id {parent} does not resolve",
            )

    # Cycle detection over the parent graph.
    for structure in structures:
        seen = set()
        node = structure["structure_id"]
        while node is not None:
            if node in seen:
                report.error("structures", f"cycle in parent graph at {structure['structure_id']}")
                break
            seen.add(node)
            node = by_id.get(node, {}).get("parent_structure_id")

    unverified = [s["structure_id"] for s in structures if s.get("mesh_status") != "verified"]
    if unverified:
        report.warn(
            "structures",
            f"{len(unverified)} structure(s) not confirmed present in the source meshes: "
            + ", ".join(sorted(unverified)),
        )

    # Check 11 for structures. Aggregated rather than one line per structure: this is
    # a single body of work for one reviewer, and 63 identical lines would bury the
    # rest of the report. A filled description without a source is a different fault
    # and stays an error in every mode.
    unsourced: list[str] = []
    for structure in structures:
        sid = structure["structure_id"]
        if structure.get("normal_function_description", NEEDS_SOURCE) == NEEDS_SOURCE:
            unsourced.append(sid)
        elif not structure.get("description_source"):
            report.error(
                "structures",
                f"{sid} has a normal_function_description but description_source is null",
            )
    if unsourced:
        flag_needs_source(
            report,
            "structures",
            f"{len(unsourced)} structure(s) have a {NEEDS_SOURCE} normal_function_description: "
            + summarize_ids(unsourced),
            shipping,
        )
    return ids


def check_meshes(structures: list, assets_dir: Path | None, report: Report) -> None:
    """Check 1, mesh side: every node name has a catalog entry and vice versa.

    Requires a node-name manifest emitted by the Blender export, at
    <assets>/atlas/node-manifest.json, shaped {"<glb filename>": ["<node>", ...]}.
    Parsing glb directly is deliberately not done here; the exporter knows the
    node names already and writing them out is cheaper and less brittle.
    """
    if assets_dir is None:
        report.warn("meshes", "no --assets given, skipping mesh node cross-check")
        return

    manifest_path = assets_dir / "atlas" / "node-manifest.json"
    if not manifest_path.exists():
        report.warn("meshes", f"{manifest_path} not found, skipping mesh node cross-check")
        return

    manifest = load_json(manifest_path)
    mesh_nodes = {node for nodes in manifest.values() for node in nodes}
    catalog_ids = {s["structure_id"] for s in structures}

    for missing in sorted(catalog_ids - mesh_nodes):
        report.error("meshes", f"structures.json has {missing} but no glb node carries that name")
    for orphan in sorted(mesh_nodes - catalog_ids):
        report.error("meshes", f"glb node {orphan} has no structures.json entry")

    # Check 10: referenced asset paths exist.
    for structure in structures:
        ref = structure["mesh_ref"]
        path = assets_dir / ref.removeprefix("/assets/")
        if not path.exists():
            report.error("meshes", f"{structure['structure_id']} mesh_ref {ref} does not exist")


def check_rules(rules: list, disorders: list, report: Report, shipping: bool) -> set[str]:
    """Checks 4 and 6."""
    rule_ids = set()
    disorder_ids = {d["disorder_id"] for d in disorders}

    for rule in rules:
        rid = rule["rule_id"]
        if rid in rule_ids:
            report.error("rules", f"duplicate rule_id {rid}")
        rule_ids.add(rid)

        if rule["disorder_id"] not in disorder_ids:
            report.error("rules", f"{rid} names disorder {rule['disorder_id']} which is not in the catalog")

        for name in rule["required_inputs"]:
            if name not in MEASUREMENT_VOCABULARY:
                report.error("rules", f"{rid} required_input {name!r} is not in the measurement vocabulary")

        if not rule["citations"]:
            report.error("rules", f"{rid} has no citations")
        elif NEEDS_SOURCE in rule["citations"]:
            flag_needs_source(report, "rules", f"{rid} is blocked on {NEEDS_SOURCE}", shipping)

    # Check 4, the reverse direction.
    for disorder in disorders:
        for rid in disorder["derived_by_rules"]:
            if rid not in rule_ids:
                report.error(
                    "rules",
                    f"disorder {disorder['disorder_id']} lists rule {rid} which does not exist",
                )
            else:
                rule = next(r for r in rules if r["rule_id"] == rid)
                if rule["disorder_id"] != disorder["disorder_id"]:
                    report.error(
                        "rules",
                        f"disorder {disorder['disorder_id']} lists {rid} but that rule "
                        f"produces {rule['disorder_id']}",
                    )
    return rule_ids


def check_disorders(disorders: list, structure_ids: set[str], report: Report, shipping: bool) -> None:
    """Checks 5, 7 and 11 for the disorder catalog."""
    unsourced: list[str] = []
    for disorder in disorders:
        did = disorder["disorder_id"]
        for entry in disorder["affected_structures"]:
            if entry["structure_id"] not in structure_ids:
                report.error(
                    "disorders",
                    f"{did} affected_structures references unknown structure {entry['structure_id']}",
                )
            source = entry.get("source")
            if not source:
                report.error("disorders", f"{did} affected_structures entry has no source")
            elif source == NEEDS_SOURCE:
                flag_needs_source(
                    report,
                    "disorders",
                    f"{did} affected_structures entry for {entry['structure_id']} is {NEEDS_SOURCE}",
                    shipping,
                )

        # Check 11: a filled description must carry a source, and an unfilled one is
        # review debt the gate has to name rather than pass over in silence.
        if disorder["description"] == NEEDS_SOURCE:
            unsourced.append(did)
        elif not disorder["description_source"]:
            report.error("disorders", f"{did} has a description but description_source is null")

    if unsourced:
        flag_needs_source(
            report,
            "disorders",
            f"{len(unsourced)} disorder(s) have a {NEEDS_SOURCE} description: "
            + summarize_ids(unsourced),
            shipping,
        )


def check_cases(
    cases: dict,
    structure_ids: set[str],
    rule_ids: set[str],
    rules: list,
    report: Report,
) -> None:
    """Checks 3, 5, 8 and 9."""
    rules_by_id = {r["rule_id"]: r for r in rules}

    for case_id, (case, path) in cases.items():
        if case["case_id"] != case_id:
            report.error("cases", f"{path.name}: case_id {case['case_id']} does not match filename")

        # Check 8: the tier separation. This is the one that fails loudly.
        if case["tier"] == "public":
            for json_path, key in walk_keys(case):
                if key in IDENTIFIER_DENYLIST:
                    report.error(
                        "tier-separation",
                        f"{path.name}: public case contains denylisted identifier field "
                        f"{key!r} at {json_path}",
                    )

        # Check 9: NHANES has no bone conduction, so nothing derived from it may claim one.
        if case["source"] == "nhanes":
            for side in ("right", "left"):
                ear = case["measurements"].get(side) or {}
                for field in ("bone_conduction_db", "air_bone_gap_db"):
                    if ear.get(field) is not None:
                        report.error(
                            "cases",
                            f"{path.name}: {side} ear has non-null {field}, but NHANES "
                            "performs air conduction only in every cycle from 1999 to 2020",
                        )

        # Check 3: derived entries resolve, and the disorder matches the rule.
        for entry in case["derived"]:
            rid = entry["rule_id"]
            if rid not in rule_ids:
                report.error("cases", f"{path.name}: derived rule_id {rid} does not exist")
                continue
            rule = rules_by_id[rid]
            if rule["disorder_id"] != entry["disorder_id"]:
                report.error(
                    "cases",
                    f"{path.name}: {rid} produces {rule['disorder_id']} but the case "
                    f"records {entry['disorder_id']}",
                )
            if case["source"] not in rule["sources"]:
                report.error(
                    "cases",
                    f"{path.name}: {rid} cannot run on {case['source']} data, "
                    f"it requires one of {rule['sources']}",
                )

        for entry in case["insufficient_input"]:
            if entry["rule_id"] not in rule_ids:
                report.error(
                    "cases", f"{path.name}: insufficient_input rule_id {entry['rule_id']} does not exist"
                )

        # Check 5: structure mappings resolve.
        for mapping in case["structure_mappings"]:
            if mapping["structure_id"] not in structure_ids:
                report.error(
                    "cases",
                    f"{path.name}: structure_mappings references unknown structure "
                    f"{mapping['structure_id']}",
                )
            if mapping["rule_id"] not in rule_ids:
                report.error(
                    "cases", f"{path.name}: structure_mappings rule_id {mapping['rule_id']} does not exist"
                )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--data",
        type=Path,
        default=CONTRACT_DIR / "fixtures",
        help="directory holding structures.json, disorders.json, rules.json and cases/",
    )
    parser.add_argument("--assets", type=Path, default=None, help="directory holding atlas/*.glb")
    parser.add_argument(
        "--shipping",
        action="store_true",
        help="treat NEEDS_SOURCE as an error, for the build that goes in front of a reviewer",
    )
    args = parser.parse_args()

    data_dir: Path = args.data
    report = Report()

    for required in ("structures.json", "disorders.json", "rules.json"):
        if not (data_dir / required).exists():
            print(f"fatal: {data_dir / required} not found", file=sys.stderr)
            return 2

    structures = load_json(data_dir / "structures.json")
    disorders = load_json(data_dir / "disorders.json")
    rules = load_json(data_dir / "rules.json")

    cases: dict = {}
    cases_dir = data_dir / "cases"
    if cases_dir.is_dir():
        for path in sorted(cases_dir.glob("*.json")):
            if path.name == "index.json":
                continue
            case = load_json(path)
            cases[case.get("case_id", path.stem)] = (case, path)

    structure_ids = check_structures(structures, report, args.shipping)
    check_meshes(structures, args.assets, report)
    rule_ids = check_rules(rules, disorders, report, args.shipping)
    check_disorders(disorders, structure_ids, report, args.shipping)
    check_cases(cases, structure_ids, rule_ids, rules, report)
    check_schemas(data_dir, cases, report)

    for warning in report.warnings:
        print(f"warn  {warning}")
    for error in report.errors:
        print(f"ERROR {error}")

    print()
    print(
        f"{len(structures)} structures, {len(disorders)} disorders, "
        f"{len(rules)} rules, {len(cases)} cases"
    )
    if report.ok:
        print(f"contract OK ({len(report.warnings)} warning(s))")
        return 0
    print(f"contract FAILED: {len(report.errors)} error(s), {len(report.warnings)} warning(s)")
    return 1


if __name__ == "__main__":
    sys.exit(main())
