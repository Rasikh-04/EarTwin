#!/usr/bin/env python3
"""Project a clinic export into its two halves: a public case and an identity entry.

    python backend/derive/build_clinic_tier.py \\
        --export backend/derive/fixtures/clinic-demo-export.json \\
        --identities-out ~/eartwin-private/identities.json

The two outputs of this projection go to different places and must never be joined
again in a stored artifact. That is the whole point of the tier split, so this
script enforces it three ways:

1. The public case is built by *whitelist*. Every field is placed deliberately from
   the measurement block; the source record is never copied and pruned. A field
   nobody thought about therefore cannot leak, because nothing copies it.
2. The finished case is scanned against the same identifier denylist
   `contract/validate.py` check 8 uses, and the script aborts on a hit. Belt over
   braces: the whitelist is what makes it safe, this is what proves it.
3. The identity table is refused any path inside the repository tree, so it cannot
   be committed by accident. It is an input to `build_identity_blob.py` and lives
   wherever the operator keeps secrets.

Nothing here derives a clinical value the rule engine does not. PTA4, the
configuration, the notch and the WHO grade all come from the same functions the
NHANES build uses, and the findings come from `rule_engine.evaluate`. The only
thing this file knows that the public build does not is how to read a clinic
record and how to throw the identity away.

Export shape
------------

A JSON array, one object per encounter:

    [
      {
        "record_id": "clinic's own key, never published",
        "exam_date": "2026-03-14",
        "identity": {"full_name": ..., "date_of_birth": "1971-02-09", "sex": "F",
                     "address": ..., "city": ..., "province": ..., "facility": ...,
                     "telephoneno": ..., "mobileno": ..., "mother_name": ...,
                     "father_name": ..., "presenting_complaint": ..., "comment": ...},
        "history": {"noise_exposure": true},
        "measurements": {
          "right": {"air_conduction_db": {"500": 40, ...},
                    "bone_conduction_db": {"500": 10, ...},
                    "tympanogram": {...}, "acoustic_reflex": {...}, "otoscopy": {...}},
          "left":  {...}
        }
      }
    ]

`presenting_complaint` and `comment` are free text and stay in the identity half.
They are also where a clinic records otalgia, which is why R05 and R06 remain
unevaluable on clinic cases: see `rule_engine._has_input`. Coding that text into
structured symptom fields is TODO(deid-review) work and a human has to do it.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import thresholds as T
from build_public_tier import FIXTURES, build_disorders, case_label, structure_mappings
from nhanes_measurements import (
    FREQUENCIES,
    HIGH_FREQUENCIES,
    PTA4_FREQUENCIES,
    age_band,
    configuration,
    mean_of,
    notch,
)
from rule_engine import MODES, evaluate, resolve_mode

ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = ROOT / "frontend/public/data"
CASES_DIR = DATA_DIR / "cases"

CASE_ID_PREFIX = "efp"

# The identity half. Mirrors IDENTITY_FIELDS in build_identity_blob.py, which is the
# only consumer, and docs/DATA_CONTRACT.md, "Identity shape".
IDENTITY_FIELDS = (
    "full_name", "date_of_birth", "sex", "address", "city", "province", "facility",
    "telephoneno", "mobileno", "mother_name", "father_name",
    "presenting_complaint", "comment",
)

# Kept in step with IDENTIFIER_DENYLIST in contract/validate.py. Duplicated rather
# than imported because contract/ is the gate and backend/ is the thing being gated;
# a shared constant would let one edit silently move both.
IDENTIFIER_DENYLIST = {
    "full_name", "name", "mother_name", "father_name",
    "address", "city", "facility",
    "telephoneno", "mobileno", "telephone", "mobile", "phone",
    "date_of_birth", "dateofbirth", "dob",
    "presenting_complaint", "comment",
}


def fail(message: str) -> None:
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(1)


def walk_keys(node, path="$"):
    """Every key in a nested structure, as (json path, key) pairs."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield f"{path}.{key}", key
            yield from walk_keys(value, f"{path}.{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from walk_keys(value, f"{path}[{index}]")


def years_between(born: str, examined: str) -> float | None:
    try:
        start, end = date.fromisoformat(born), date.fromisoformat(examined)
    except (TypeError, ValueError):
        return None
    return (end - start).days / 365.25


def threshold_set(raw: dict | None) -> dict[str, float | None] | None:
    """Normalise one audiogram to the contract's frequency keys.

    A frequency the clinic did not test is absent, and absent means not measured.
    It is never filled with a neighbour and never with zero.
    """
    if not raw:
        return None
    return {str(f): _number(raw.get(str(f))) for f in FREQUENCIES}


def _number(value) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def air_bone_gap(air: dict | None, bone: dict | None) -> dict[str, float | None] | None:
    """Per frequency, air minus bone. Null wherever either side was not measured.

    A gap is only meaningful where both were measured at the same frequency, and
    NHANES cases carry null here precisely because bone conduction was never done.
    """
    if air is None or bone is None:
        return None
    gaps = {}
    for frequency in FREQUENCIES:
        key = str(frequency)
        a, b = air.get(key), bone.get(key)
        gaps[key] = round(a - b, 1) if a is not None and b is not None else None
    return gaps


def ear_block(raw: dict) -> dict:
    """One ear, computed. Every derived number comes from the shared helpers."""
    air = threshold_set(raw.get("air_conduction_db"))
    bone = threshold_set(raw.get("bone_conduction_db"))
    pta4 = mean_of([air[str(f)] for f in PTA4_FREQUENCIES]) if air else None

    tympanogram = raw.get("tympanogram")
    otoscopy = raw.get("otoscopy")
    block = {
        "air_conduction_db": air,
        "bone_conduction_db": bone,
        "air_bone_gap_db": air_bone_gap(air, bone),
        "pta4_db": pta4,
        "high_frequency_average_db": (
            mean_of([air[str(f)] for f in HIGH_FREQUENCIES]) if air else None
        ),
        "who_grade": T.who_grade(pta4),
        "configuration": configuration(air) if air else None,
        "notch": notch(air) if air else None,
        "tympanogram": tympanogram,
        "acoustic_reflex": raw.get("acoustic_reflex"),
        "otoscopy": otoscopy,
    }
    # The audiologist's own recorded conclusions, when the export carries them. Kept
    # beside the measurements, never merged into them.
    if raw.get("clinic_record"):
        block["clinic_record"] = raw["clinic_record"]
    return block


def build_case(
    record: dict,
    case_id: str,
    source_dataset: str,
    approximate: bool = False,
    mode: str | None = None,
) -> dict:
    """One public clinic case. `mode` is a rule_engine.MODES entry; `approximate=True`
    is the older spelling of mode="approximate"."""
    mode = resolve_mode(mode, approximate)
    identity = record.get("identity") or {}
    age = years_between(identity.get("date_of_birth"), record.get("exam_date"))
    history = record.get("history") or {}

    measurements = {side: ear_block(record["measurements"][side]) for side in ("right", "left")}
    pta = [measurements[side]["pta4_db"] for side in ("right", "left")]
    difference = abs(pta[0] - pta[1]) if all(v is not None for v in pta) else None

    ctx = {
        "age_years": age,
        "age_band": age_band(age),
        # The canal volume bounds are a property of the NHANES distribution and do
        # not transfer to a clinic population. Absent, so R02 and R03 record
        # insufficient input rather than comparing against a borrowed range.
        "canal_volume_bounds": None,
        "canal_volume_threshold": None,
        "history_noise_exposure": history.get("noise_exposure"),
        "noise_exposure_items": history.get("noise_exposure_items", []),
        "history_chronic_infection": history.get("chronic_infection"),
        "history_glue_ear": history.get("glue_ear"),
        "otalgia_sides": history.get("otalgia_sides"),
        "interaural_pta4_difference": difference,
    }

    derived, insufficient = [], []
    for side in ("right", "left"):
        fired, missing = evaluate(
            measurements[side], ctx, source="clinic", side=side, mode=mode
        )
        for result in fired:
            derived.append({
                "rule_id": result.rule_id,
                "disorder_id": result.disorder_id,
                "side": side,
                "confidence": result.confidence,
                "fired_on": result.fired_on,
                "thresholds_used": result.thresholds_used,
                "provenance": (
                    f"computed: rule {result.rule_id} over clinic record "
                    f"{record['record_id']}, {side} ear"
                ),
            })
        for result in missing:
            insufficient.append({"rule_id": result.rule_id, "side": side, "missing": result.missing})

    return {
        "case_id": case_id,
        "source_dataset": source_dataset,
        "source": "clinic",
        # source clinic, tier public: this is the de-identified projection. The
        # identity half never becomes a case file of any tier.
        "tier": "public",
        "anonymized_meta": {"age_band": age_band(age), "sex": identity.get("sex") or "unknown"},
        "measurements": measurements,
        "derived": derived,
        "insufficient_input": insufficient,
        "structure_mappings": [],
        "evaluation_mode": mode,
        "review_status": "pending",
    }


def identity_entry(record: dict, case_id: str) -> dict:
    entry = {"case_id": case_id}
    for field in IDENTITY_FIELDS:
        value = (record.get("identity") or {}).get(field)
        if value not in (None, ""):
            entry[field] = value
    return entry


def assert_deidentified(case: dict) -> None:
    """Check 8, run here rather than only in CI, because by CI it is already committed."""
    for json_path, key in walk_keys(case):
        if key in IDENTIFIER_DENYLIST:
            fail(
                f"{case['case_id']}: identifier field {key!r} reached the public case at "
                f"{json_path}. Refusing to write. This is a bug in the projection, not "
                "something to strip and continue."
            )


def merge_index(cases: list[dict], clinic_only: bool = False) -> list[dict]:
    """Add the clinic cases to the existing index without rebuilding the NHANES half.

    With `clinic_only` the index is these cases and nothing else: no NHANES case and no
    clinic case left over from an earlier, larger run.
    """
    index_path = CASES_DIR / "index.json"
    index = json.loads(index_path.read_text()) if index_path.exists() and not clinic_only else []
    entries = {entry["case_id"]: entry for entry in index}
    for case in cases:
        entries[case["case_id"]] = {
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
    return [entries[key] for key in sorted(entries)]


def refreshed_catalog(keep_links: bool = True) -> list[dict]:
    """The disorder catalog rebuilt from the contract fixture, keeping existing case links.

    The published `disorders.json` carries the NHANES case links the public build made,
    and that build needs the raw NHANES files, so it cannot be rerun everywhere. The
    anatomy, sources and new disorders come from the fixture; the links are carried over
    unless `keep_links` is false, which starts every disorder with no cases.
    """
    published_path = DATA_DIR / "disorders.json"
    published = (
        json.loads(published_path.read_text()) if published_path.exists() and keep_links else []
    )
    links = {d["disorder_id"]: (d.get("case_ids", []), d.get("cases", [])) for d in published}
    disorders = build_disorders()
    for disorder in disorders:
        case_ids, cases = links.get(disorder["disorder_id"], ([], []))
        disorder["case_ids"] = list(case_ids)
        disorder["cases"] = list(cases)
    return disorders


def merge_disorders(cases: list[dict], clinic_only: bool = False) -> list[dict]:
    """Link each clinic case from the disorders its rules fired on. With `clinic_only`,
    these cases are the only links."""
    disorders = refreshed_catalog(keep_links=not clinic_only)
    by_id = {d["disorder_id"]: d for d in disorders}

    for case in cases:
        for disorder_id in sorted({d["disorder_id"] for d in case["derived"]}):
            disorder = by_id.get(disorder_id)
            if disorder is None:
                continue
            if case["case_id"] in disorder["case_ids"]:
                continue
            disorder["case_ids"].append(case["case_id"])
            disorder["cases"].append(
                {"case_id": case["case_id"], "label": case_label(case, disorder_id)}
            )
    return disorders


def stale_case_files(cases: list[dict]) -> list[Path]:
    """Published case files that a clinic-only build leaves unlisted: every NHANES case,
    and any clinic case from an earlier run that this export no longer produces. The
    frontend builds a page for every file in the cases folder, so an unlisted file would
    still be reachable by address."""
    keep = {f"{case['case_id']}.json" for case in cases} | {"index.json"}
    return sorted(path for path in CASES_DIR.glob("*.json") if path.name not in keep)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--export", type=Path, required=True,
                        help="clinic export JSON, in the shape documented above")
    parser.add_argument("--identities-out", type=Path, required=True,
                        help="where to write the identity table. Must be outside the repo.")
    parser.add_argument("--source-dataset", default=None,
                        help="overrides the export's own source_dataset label")
    parser.add_argument("--dry-run", action="store_true",
                        help="project and report, write nothing")
    parser.add_argument(
        "--mode", choices=MODES, default=None,
        help="strict: the rules as written. recorded: also the stand-ins that rest on an "
             "answer the clinic recorded (R02 type B with an intact drum, R04 type C, "
             "R12 the audiologist's loss type). approximate: also the inferred stand-ins "
             "(R08, R11, the 4 and 6 kHz notch). See the rule_engine module docstring. "
             "Every stand-in finding says what it stood in for. Default strict.",
    )
    parser.add_argument(
        "--approximate", action="store_true",
        help="the older spelling of --mode approximate",
    )
    parser.add_argument(
        "--clinic-only", action="store_true",
        help="publish these clinic cases and nothing else: remove every other case file "
             "from the published cases folder and every other case from the index and "
             "the disorder links. The NHANES cases can be rebuilt with build_public_tier.py.",
    )
    args = parser.parse_args()
    try:
        mode = resolve_mode(args.mode, args.approximate)
    except ValueError as error:
        fail(str(error))

    identities_out = args.identities_out.expanduser().resolve()
    if identities_out.is_relative_to(ROOT):
        fail(
            f"--identities-out {identities_out} is inside the repository. The identity "
            "table is a secret-store input and must not be writable into the tree."
        )

    if not args.export.exists():
        fail(f"{args.export} not found")
    export = json.loads(args.export.read_text())
    records = export["records"] if isinstance(export, dict) else export
    source_dataset = args.source_dataset or (
        export.get("source_dataset") if isinstance(export, dict) else None
    )
    if not source_dataset:
        fail("no source_dataset: give --source-dataset or put one in the export")

    cases, identities = [], {}
    for position, record in enumerate(sorted(records, key=lambda r: str(r["record_id"])), start=1):
        case_id = f"{CASE_ID_PREFIX}-{position:03d}"
        case = build_case(record, case_id, source_dataset, mode=mode)
        assert_deidentified(case)
        cases.append(case)
        identities[case_id] = identity_entry(record, case_id)
        print(
            f"{case_id}  <- record {record['record_id']}  "
            f"age {case['anonymized_meta']['age_band']}  "
            f"{len(case['derived'])} finding(s), {len(case['insufficient_input'])} unevaluable"
        )

    disorders = merge_disorders(cases, clinic_only=args.clinic_only)
    disorders_by_id = {d["disorder_id"]: d for d in disorders}
    for case in cases:
        case["structure_mappings"] = structure_mappings(case, disorders_by_id)

    stale = stale_case_files(cases) if args.clinic_only else []

    if args.dry_run:
        print(f"\ndry run: {len(cases)} case(s) projected in {mode} mode, nothing written")
        if stale:
            print(f"--clinic-only would remove {len(stale)} other case file(s)")
        return 0

    for case in cases:
        (CASES_DIR / f"{case['case_id']}.json").write_text(json.dumps(case, indent=2) + "\n")
    for path in stale:
        path.unlink()
    index = merge_index(cases, clinic_only=args.clinic_only)
    (CASES_DIR / "index.json").write_text(json.dumps(index, indent=2) + "\n")
    (DATA_DIR / "disorders.json").write_text(json.dumps(disorders, indent=2) + "\n")
    # The frontend looks rules up by id, so the catalog it reads must carry the rules
    # these cases were derived with.
    (DATA_DIR / "rules.json").write_text((FIXTURES / "rules.json").read_text())

    identities_out.parent.mkdir(parents=True, exist_ok=True)
    identities_out.write_text(json.dumps(identities, indent=2) + "\n")
    identities_out.chmod(0o600)

    print(f"\nwrote {len(cases)} case file(s), {mode} mode, and the index to {CASES_DIR}")
    if stale:
        print(f"removed {len(stale)} other case file(s): the site now lists clinic cases only")
    print(f"wrote the identity table to {identities_out} (mode 600, outside the repo)")
    print("\nnext:")
    print(f"  python backend/derive/build_identity_blob.py --identities {identities_out} \\")
    print("      --key \"$EARTWIN_IDENTITY_KEY\"")
    return 0


if __name__ == "__main__":
    sys.exit(main())
