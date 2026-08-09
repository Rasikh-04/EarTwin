#!/usr/bin/env python3
"""Build the public tier: run the rules over NHANES and emit contract-shaped JSON.

    python backend/derive/build_public_tier.py
    python backend/derive/build_public_tier.py --per-disorder 20

Reads the tidy tables from `backend/nhanes/fetch_nhanes.py`, computes the per-ear
measurement blocks, runs the derivation rules, curates a case set, and writes

    frontend/public/data/rules.json
    frontend/public/data/disorders.json
    frontend/public/data/cases/index.json
    frontend/public/data/cases/<case_id>.json

`structures.json` is written by `backend/blender/build_structures.py`, because it
is generated from the atlas selection map rather than from the survey.

Nothing here runs on a request. Golden rule 5.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import structure_substitutions
import thresholds as T
from nhanes_measurements import age_band, clean, ear_block, sex, yes_no
from rule_engine import Fired, Insufficient, evaluate

ROOT = Path(__file__).resolve().parent.parent.parent
TIDY_DIR = ROOT / "backend/nhanes/data/tidy"
FIXTURES = ROOT / "contract/fixtures"
DATA_DIR = ROOT / "frontend/public/data"
CASES_DIR = DATA_DIR / "cases"

SOURCE_DATASET = "NHANES 2017-2020 pre-pandemic"

# Coles R2, a potentially hazardous amount of noise exposure. Every item here was
# read off the P_AUQ codebook rather than inferred from the variable name.
NOISE_EXPOSURE_ITEMS = {
    "AUQ330": "ever had a job with loud sounds 4+ hours a day, several days a week",
    "AUQ350": "exposed at work to very loud noise (shouting to be understood at 3 feet)",
    "AUQ370": "outside a job, exposed to very loud noise or music 10+ hours a week",
    "AUQ460": "youth: exposed to very loud noise or music 10+ hours a week for 3 months or longer",
}

# How many cases to ship per disorder. The catalog's counts are bounded by how rare
# the finding is in the survey; a disorder with five candidates ships as five cases
# and is not padded. See docs/DISORDER_RULES.md.
DEFAULT_PER_DISORDER = 12
NORMAL_CONTROLS = 6


def load_tidy():
    import pandas as pd

    paths = {
        "audiometry": TIDY_DIR / "audiometry.csv",
        "reflex": TIDY_DIR / "acoustic_reflex.csv",
        "questionnaire": TIDY_DIR / "questionnaire.csv",
    }
    for name, path in paths.items():
        if not path.exists():
            raise SystemExit(
                f"fatal: {path} missing. Run backend/nhanes/fetch_nhanes.py first."
            )
    return {name: pd.read_csv(path) for name, path in paths.items()}


def canal_volume_bounds(audiometry):
    """Provisional normal canal volume ranges, from this dataset's own distribution.

    Computed over ears with a type A tympanogram only, because a normal range taken
    from all ears would include the flat and perforated ones the rules are trying to
    separate. Descriptive, not normative, and the first thing a reviewer replaces.
    See thresholds.py.
    """
    import numpy as np

    bounds = {}
    for group, mask in (
        ("child", audiometry["RIDAGEYR"] <= T.CANAL_VOLUME_CHILD_MAX_AGE),
        ("adult", audiometry["RIDAGEYR"] > T.CANAL_VOLUME_CHILD_MAX_AGE),
    ):
        values = []
        for type_col, volume_col in (("AUATYMTR", "AUXTPVR"), ("AUATYMTL", "AUXTPVL")):
            subset = audiometry[mask & (audiometry[type_col] == "Type A")][volume_col]
            values.extend(v for v in subset.tolist() if clean(v) is not None)
        if len(values) < 100:
            bounds[group] = (None, None)
            continue
        low, high = np.percentile(values, T.CANAL_VOLUME_PERCENTILES)
        bounds[group] = (float(low), float(high))
        print(
            f"  canal volume normal range, {group}: {low:.3f} to {high:.3f} cm3 "
            f"(n={len(values)} type A ears)"
        )
    return bounds


def reflex_by_participant(reflex):
    """{SEQN: {ear: {detected, levels_tested, levels_detected, provenance}}}.

    A reflex is called present when it was detected at any tested level, and the
    case records how many levels were tested so a reviewer can see how thin that is.
    """
    out: dict[int, dict[str, dict]] = defaultdict(dict)
    ear_of = {1.0: "right", 2.0: "left"}
    grouped = reflex.groupby(["SEQN", "RFXSEAR"])
    for (seqn, ear_code), rows in grouped:
        ear = ear_of.get(float(ear_code))
        if ear is None:
            continue
        detected = [clean(v) == 1.0 for v in rows["RFXRFXDC"].tolist()]
        out[int(seqn)][ear] = {
            "detected": any(detected),
            "levels_tested": len(detected),
            "levels_detected": sum(detected),
            "provenance": f"P_AUXAR RFXRFXDC, {sum(detected)} of {len(detected)} stimulus levels",
        }
    return out


def noise_exposure(row):
    """Coles R2. True if any verified item is yes, False if all present items are no,
    None if none of the items were asked of this participant."""
    positives = []
    asked = 0
    for variable, description in NOISE_EXPOSURE_ITEMS.items():
        answer = yes_no(row.get(variable))
        if answer is None:
            continue
        asked += 1
        if answer:
            positives.append({"variable": variable, "question": description})
    if asked == 0:
        return None, []
    return bool(positives), positives


def build_case(seqn, row, questionnaire_row, reflex, bounds):
    age = clean(row.get("RIDAGEYR"))
    band = age_band(age)
    group = "child" if age is not None and age <= T.CANAL_VOLUME_CHILD_MAX_AGE else "adult"
    volume_bounds = bounds.get(group, (None, None))
    volume_bounds = volume_bounds if volume_bounds[0] is not None else None

    exposure, exposure_items = (None, [])
    if questionnaire_row is not None:
        exposure, exposure_items = noise_exposure(questionnaire_row)

    participant_reflex = reflex.get(seqn, {})
    measurements = {
        ear: ear_block(row, ear, participant_reflex.get(ear))
        for ear in ("right", "left")
    }

    pta_right = measurements["right"]["pta4_db"]
    pta_left = measurements["left"]["pta4_db"]
    difference = (
        abs(pta_right - pta_left) if pta_right is not None and pta_left is not None else None
    )

    ctx = {
        "age_years": age,
        "age_band": band,
        "canal_volume_bounds": volume_bounds,
        "canal_volume_threshold": T.canal_volume_threshold(
            *(volume_bounds or (0.0, 0.0)), group, 0
        ),
        "history_noise_exposure": exposure,
        "noise_exposure_items": exposure_items,
        "interaural_pta4_difference": difference,
    }

    derived = []
    insufficient = []
    for ear in ("right", "left"):
        fired, missing = evaluate(measurements[ear], ctx)
        for result in fired:
            derived.append(
                {
                    "rule_id": result.rule_id,
                    "disorder_id": result.disorder_id,
                    "side": ear,
                    "confidence": result.confidence,
                    "fired_on": result.fired_on,
                    "thresholds_used": result.thresholds_used,
                    "provenance": f"computed: rule {result.rule_id} over P_AUX SEQN {seqn}, {ear} ear",
                }
            )
        for result in missing:
            insufficient.append(
                {"rule_id": result.rule_id, "side": ear, "missing": result.missing}
            )

    case = {
        "case_id": f"nhanes-{seqn}",
        "source_dataset": SOURCE_DATASET,
        "source": "nhanes",
        "tier": "public",
        # Demographics only. Which questionnaire items established noise exposure is
        # rule provenance, so it lives in R09's fired_on rather than here.
        "anonymized_meta": {"age_band": band, "sex": sex(row.get("RIAGENDR"))},
        "measurements": measurements,
        "derived": derived,
        "insufficient_input": insufficient,
        "structure_mappings": [],
        "review_status": "pending",
    }
    return case


def structure_mappings(case, disorders_by_id):
    """Join each fired rule's disorder to that disorder's affected structures.

    Never authored per case. The side of the finding selects the side of the
    structure, so a right-ear rule does not light up the left cochlea.
    """
    mappings = []
    seen = set()
    for entry in case["derived"]:
        disorder = disorders_by_id.get(entry["disorder_id"])
        if disorder is None:
            continue
        side_letter = entry["side"][0]
        for affected in disorder["affected_structures"]:
            structure_id = affected["structure_id"]
            if not structure_id.startswith(f"ear-{side_letter}-"):
                continue
            key = (structure_id, entry["rule_id"])
            if key in seen:
                continue
            seen.add(key)
            mapping = {
                "structure_id": structure_id,
                "role": affected["role"],
                "evidence_type": "derived_rule",
                "rule_id": entry["rule_id"],
                "provenance": (
                    f"joined: disorder {disorder['disorder_id']} affected_structures, "
                    f"cited {affected['source']}"
                ),
                "notes": affected.get("note", ""),
            }
            if affected.get("substituted_for"):
                mapping["substituted_for"] = affected["substituted_for"]
                mapping["notes"] = (
                    f"{mapping['notes']} Highlight substituted: the anatomical claim names "
                    f"{affected['substituted_for']}, which the atlas does not carry."
                ).strip()
            mappings.append(mapping)
    return mappings


def build_disorders():
    """Read the disorder catalog fixture and resolve it against the real atlas."""
    disorders = json.loads((FIXTURES / "disorders.json").read_text())
    for disorder in disorders:
        resolved = []
        for affected in disorder["affected_structures"]:
            use, substituted_for, reason = structure_substitutions.apply(
                affected["structure_id"]
            )
            entry = dict(affected)
            entry["structure_id"] = use
            if substituted_for:
                entry["substituted_for"] = substituted_for
                entry["note"] = f"{affected.get('note', '')} {reason}".strip()
            resolved.append(entry)
        disorder["affected_structures"] = resolved
        disorder["case_ids"] = []
        disorder["cases"] = []
    return disorders


def case_label(case, disorder_id):
    """A short picker label, derived from computed values and never hand written."""
    sides = [d["side"] for d in case["derived"] if d["disorder_id"] == disorder_id]
    both = "both ears" if len(set(sides)) == 2 else f"{sides[0]} ear"
    band = case["anonymized_meta"]["age_band"] or "age unknown"
    grades = {
        case["measurements"][side]["who_grade"]
        for side in ("right", "left")
        if case["measurements"][side]["who_grade"]
    }
    grade = f", {'/'.join(sorted(grades))}" if grades else ""
    return f"{both}, age {band}{grade}"


def curate(cases, per_disorder):
    """Choose which cases ship. Deterministic: sorted by case id, capped per disorder.

    Cases with a rare finding are taken first and in full, because there are only a
    handful of them and dropping one is more distorting than shipping all of them.
    """
    by_disorder = defaultdict(list)
    for case in cases:
        for disorder_id in {d["disorder_id"] for d in case["derived"]}:
            by_disorder[disorder_id].append(case)

    selected: dict[str, dict] = {}
    for disorder_id in sorted(by_disorder, key=lambda k: len(by_disorder[k])):
        candidates = sorted(by_disorder[disorder_id], key=lambda c: c["case_id"])
        for case in candidates[:per_disorder]:
            selected[case["case_id"]] = case

    normals = [
        case
        for case in sorted(cases, key=lambda c: c["case_id"])
        if not case["derived"]
        and case["measurements"]["right"]["who_grade"] == "normal"
        and case["measurements"]["left"]["who_grade"] == "normal"
        and case["measurements"]["right"]["otoscopy"]["normal"]
    ]
    for case in normals[:NORMAL_CONTROLS]:
        selected[case["case_id"]] = case

    return [selected[key] for key in sorted(selected)], by_disorder


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--per-disorder", type=int, default=DEFAULT_PER_DISORDER)
    args = parser.parse_args()

    frames = load_tidy()
    audiometry = frames["audiometry"]
    print(f"NHANES {SOURCE_DATASET}: {len(audiometry):,} examined participants\n")

    bounds = canal_volume_bounds(audiometry)
    reflex = reflex_by_participant(frames["reflex"])
    questionnaire = frames["questionnaire"].set_index("SEQN").to_dict("index")

    cases = []
    for row in audiometry.to_dict("records"):
        seqn = int(row["SEQN"])
        cases.append(build_case(seqn, row, questionnaire.get(seqn), reflex, bounds))

    fired_total = sum(len(c["derived"]) for c in cases)
    print(f"\nevaluated {len(cases):,} cases, {fired_total:,} rule firings")

    shipped, by_disorder = curate(cases, args.per_disorder)
    print(f"\ncandidates per disorder across the whole survey:")
    for disorder_id in sorted(by_disorder, key=lambda k: -len(by_disorder[k])):
        print(f"  {disorder_id:<30} {len(by_disorder[disorder_id]):>5} cases")
    print(f"\nshipping {len(shipped)} cases")

    disorders = build_disorders()
    disorders_by_id = {d["disorder_id"]: d for d in disorders}
    for case in shipped:
        case["structure_mappings"] = structure_mappings(case, disorders_by_id)
        for disorder_id in sorted({d["disorder_id"] for d in case["derived"]}):
            disorder = disorders_by_id[disorder_id]
            disorder["case_ids"].append(case["case_id"])
            disorder["cases"].append(
                {"case_id": case["case_id"], "label": case_label(case, disorder_id)}
            )

    CASES_DIR.mkdir(parents=True, exist_ok=True)
    for case in shipped:
        (CASES_DIR / f"{case['case_id']}.json").write_text(json.dumps(case, indent=2) + "\n")

    index = [
        {
            "case_id": case["case_id"],
            "source": case["source"],
            "tier": case["tier"],
            "age_band": case["anonymized_meta"]["age_band"],
            "sex": case["anonymized_meta"]["sex"],
            "disorder_ids": sorted({d["disorder_id"] for d in case["derived"]}),
            "who_grade": {
                side: case["measurements"][side]["who_grade"] for side in ("right", "left")
            },
            "review_status": case["review_status"],
        }
        for case in shipped
    ]
    (CASES_DIR / "index.json").write_text(json.dumps(index, indent=2) + "\n")

    (DATA_DIR / "disorders.json").write_text(json.dumps(disorders, indent=2) + "\n")
    (DATA_DIR / "rules.json").write_text((FIXTURES / "rules.json").read_text())
    (DATA_DIR / "thresholds.json").write_text(
        json.dumps([t.as_provenance() | {"note": t.note} for t in T.ALL], indent=2) + "\n"
    )

    print(f"\nwrote {len(shipped)} case files, index.json, disorders.json, rules.json")
    print(f"     {DATA_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
