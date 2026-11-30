"""Project Audimed `patients` rows into the clinic export shape `build_clinic_tier.py` reads.

    python backend/audimed/to_export.py --rows ~/eartwin-private/audimed-patients.json \\
        --as-of 2026-09-26 --out ~/eartwin-private/clinic-export.json

`--rows` is either the JSON written by `fetch_audimed.py` or a `.sql` dump.

Everything here is a reading decision about the Audimed form, so each one is named:

* The form records no exam date, so age is age at `--as-of` (the export date). It is
  an approximation for old records and the age band is the only place it surfaces.
* A threshold cell is a number or it is null. `NA`, `NR`, `.`, blanks and values with
  a trailing dot all become null. `NR` (no response at the audiometer limit) is a real
  finding the contract has no way to hold, so it is counted in the report, not guessed.
* Bone conduction is read at 500-4000 Hz only. The 6 and 8 kHz bone columns hold a
  `0` placeholder on 93 rows and bone conduction is not tested there in practice.
* The tympanogram type comes from the `impedence_audiometry_*_typea` columns, which
  hold the type despite the name. Only the type exists; no pressure, volume or
  compliance, so R02 and R04 record insufficient input rather than guessing.
* Wax and fungi columns are empty in the data, so those otoscopy inputs stay null.
* The tympanogram type list on the form has a "perforation" option (90 ears). It is kept
  as `coded_perforation`, not forced into a Jerger type, because it is the clinician's
  reading of the trace rather than a type.
* The drum field's "dullness" option (505 ears) becomes `otoscopy.dullness`.
* `ear_pain` is structured (normal, right, left, both), so it gives otalgia per ear.
* The clinic's own conclusions, `hearing_loss_*` (conductive, sensorineural, mixed,
  normal), `result_ear_*` (degree) and `screening_refer_*` (pass, refer), are kept per
  ear under `clinic_record`. They are the audiologist's recorded conclusions: rules may
  compare against them, and R12 may fall back on the loss type in approximate mode, but
  nothing presents them as computed.
* Records whose date of birth does not give a plausible age cannot be given an age
  band, so they are excluded and listed rather than published with a made-up band.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import secrets
import sys
from collections import Counter
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dump_reader

ROOT = Path(__file__).resolve().parent.parent.parent
MAX_PLAUSIBLE_AGE_YEARS = 110
DB_RANGE = (-10, 120)

AC_COLUMN = {500: "fivehundred", 1000: "onek", 2000: "twok", 4000: "fourk",
             6000: "sixk", 8000: "eightk"}
BC_FREQUENCIES = (500, 1000, 2000, 4000)
TYMP_TYPE = {"type a": "A", "type b": "B", "type c": "C", "type as": "As", "type ad": "Ad"}
SEX = {"male": "M", "female": "F"}
NOISE_YES = {"occupational", "recreational"}
LOSS_TYPES = {"conductive", "sensorineural", "mixed", "normal"}
_NUMBER = re.compile(r"^-?\d+(\.\d+)?\.?$")


def threshold(cell, tally: Counter | None = None) -> float | None:
    """One audiogram cell to a number, or None. Counts why a cell was dropped."""
    text = str(cell).strip() if cell is not None else ""
    if not text:
        return None
    if text.upper().rstrip(".") == "NR":
        if tally is not None:
            tally["no_response"] += 1
        return None
    if not _NUMBER.match(text):
        return None
    value = float(text.rstrip("."))
    if not DB_RANGE[0] <= value <= DB_RANGE[1]:
        if tally is not None:
            tally["out_of_range"] += 1
        return None
    return value


def _cells(row: dict, kind: str, side: str, frequencies, tally) -> dict | None:
    values = {
        str(f): threshold(row.get(f"pta_{kind}_{side}_{AC_COLUMN[f]}"), tally)
        for f in frequencies
    }
    return values if any(v is not None for v in values.values()) else None


def tympanogram(row: dict, side: str) -> dict | None:
    state = str(row.get(f"impedence_audiometry_{side}_typea") or "").strip().lower()
    if not state:
        return None
    block = {
        "type": TYMP_TYPE.get(state),
        "provenance": f"clinic form field impedence_audiometry_{side}_typea",
    }
    if state == "perforation":
        block["coded_perforation"] = True
    return block


def acoustic_reflex(row: dict, side: str) -> dict | None:
    state = str(row.get(f"acoustic_reflex_{side}_present") or "").strip().lower()
    if state not in ("present", "absent"):
        return None
    return {
        "detected": state == "present",
        "provenance": f"clinic form field acoustic_reflex_{side}_present",
    }


def otoscopy(row: dict, side: str) -> dict:
    state = str(row.get(f"ear_drum_perforation_{side}") or "").strip().lower()
    seen = state not in ("", "not seen")
    flag = lambda column: None if not seen else bool(row.get(column))  # noqa: E731
    return {
        "performed": seen,
        "normal": (state == "normal") if seen else None,
        "excessive_cerumen": None,
        "impacted_cerumen": None,
        "collapsing_canal": None,
        "other_abnormality": (state not in ("normal", "perforation")) if seen else None,
        "abnormality_code": state or None,
        "possible_perforation": (state == "perforation") if seen else None,
        "bulging": (state == "red/bulging") if seen else None,
        "dullness": (state == "dullness") if seen else None,
        "inflammation": flag(f"external_ear_inflammation_{side}"),
        "discharge": flag(f"external_ear_otorrhoea_{side}"),
        "provenance": f"clinic form field ear_drum_perforation_{side}",
    }


def clinic_record(row: dict, side: str) -> dict | None:
    """The audiologist's own recorded conclusions for one ear, normalised, or None."""
    def cell(column):
        value = str(row.get(f"{column}_{side}") or "").strip().lower()
        return None if value in ("", "n/a", "na") else value

    loss = cell("hearing_loss")
    degree = cell("result_ear")
    screening = cell("screening_refer")
    record = {
        "loss_type": loss if loss in LOSS_TYPES else None,
        "degree": degree.removesuffix(" hl").replace(" ", "-") if degree else None,
        "screening": screening if screening in ("pass", "refer") else None,
    }
    if all(v is None for v in record.values()):
        return None
    record["provenance"] = (
        f"clinic form fields hearing_loss_{side}, result_ear_{side}, screening_refer_{side}: "
        "the clinic audiologist's recorded conclusions"
    )
    return record


def ear(row: dict, side: str, tally: Counter) -> dict:
    block = {
        "air_conduction_db": _cells(row, "ac", side, AC_COLUMN, tally),
        "bone_conduction_db": _cells(row, "bc", side, BC_FREQUENCIES, tally),
        "tympanogram": tympanogram(row, side),
        "acoustic_reflex": acoustic_reflex(row, side),
        "otoscopy": otoscopy(row, side),
    }
    record = clinic_record(row, side)
    if record is not None:
        block["clinic_record"] = record
    return block


def otalgia_sides(row: dict) -> list[str] | None:
    """Ear pain per side from the structured `ear_pain` field, or None if not recorded."""
    value = str(row.get("ear_pain") or "").strip().lower()
    return {"normal": [], "right": ["right"], "left": ["left"],
            "both": ["right", "left"]}.get(value)


def history(row: dict) -> dict:
    noise = str(row.get("loud_noise_exposure") or "").strip().lower()
    chronic = str(row.get("chronic_ear_infections") or "").strip().lower()
    glue = str(row.get("glue_ear_ome") or "").strip().lower()
    return {
        "noise_exposure": True if noise in NOISE_YES else False if noise == "no" else None,
        "noise_exposure_items": [noise] if noise in NOISE_YES else [],
        "chronic_infection": True if chronic.startswith("yes") else False if chronic == "no" else None,
        "otalgia_sides": otalgia_sides(row),
        "glue_ear": True if glue == "yes" else False if glue == "no" else None,
    }


def identity(row: dict) -> dict:
    return {
        "full_name": row.get("name"),
        "date_of_birth": str(row.get("dateofbirth") or "")[:10] or None,
        "sex": SEX.get(str(row.get("gender") or "").strip().lower(), "unknown"),
        "address": row.get("address"), "city": row.get("city"), "province": row.get("province"),
        "facility": None,
        "telephoneno": row.get("telephoneno"), "mobileno": row.get("mobileno"),
        "mother_name": row.get("mother_name"), "father_name": row.get("father_name"),
        "presenting_complaint": row.get("presenting_complaint"), "comment": row.get("comment"),
    }


def age_years(dob: str | None, as_of: date) -> float | None:
    try:
        years = (as_of - date.fromisoformat(dob)).days / 365.25
    except (TypeError, ValueError):
        return None
    return years if 0 <= years <= MAX_PLAUSIBLE_AGE_YEARS else None


def opaque_record_id(row_id, salt: str) -> str:
    """Sort key for case numbering. Salted so `efp-NNN` is not the clinic's id order."""
    return hashlib.sha256(f"{salt}:{row_id}".encode()).hexdigest()[:16]


def to_record(row: dict, as_of: date, salt: str, tally: Counter) -> dict:
    return {
        "record_id": opaque_record_id(row["id"], salt),
        "exam_date": as_of.isoformat(),
        "identity": identity(row),
        "history": history(row),
        "measurements": {"right": ear(row, "r", tally), "left": ear(row, "l", tally)},
    }


def convert(rows: list[dict], as_of: date, salt: str) -> tuple[list[dict], list[dict], Counter]:
    """Records, exclusions, and a tally of cells dropped. Exclusions carry the row id so
    the operator can look them up, and are written only to the private output."""
    tally: Counter = Counter()
    records, excluded = [], []
    for row in rows:
        if age_years(str(row.get("dateofbirth") or "")[:10], as_of) is None:
            excluded.append({"id": row["id"], "reason": "date of birth gives no plausible age"})
            continue
        records.append(to_record(row, as_of, salt, tally))
    return records, excluded, tally


def load_rows(path: Path) -> list[dict]:
    path = path.expanduser()
    if path.suffix == ".sql":
        return dump_reader.read_patients(path)
    payload = json.loads(path.read_text())
    return payload["rows"] if isinstance(payload, dict) else payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rows", type=Path, required=True)
    parser.add_argument("--as-of", type=date.fromisoformat, required=True,
                        help="export date; ages are computed at this date")
    parser.add_argument("--out", type=Path, required=True, help="must be outside the repo")
    parser.add_argument("--source-dataset", default="Audimed clinic records (de-identified)")
    args = parser.parse_args()

    out = args.out.expanduser().resolve()
    if out.is_relative_to(ROOT):
        print(f"error: --out {out} is inside the repository", file=sys.stderr)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)

    salt_file = out.parent / ".record-id-salt"
    if not salt_file.exists():
        salt_file.write_text(secrets.token_hex(16))
        salt_file.chmod(0o600)

    rows = load_rows(args.rows)
    records, excluded, tally = convert(rows, args.as_of, salt_file.read_text())
    out.write_text(json.dumps({"source_dataset": args.source_dataset, "records": records,
                               "excluded": excluded}, indent=1) + "\n")
    out.chmod(0o600)
    print(f"{len(rows)} rows -> {len(records)} records, {len(excluded)} excluded")
    print(f"cells dropped: {dict(tally)}")
    print(f"wrote {out} (mode 600)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
