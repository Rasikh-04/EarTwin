#!/usr/bin/env python3
"""Fetch and stage the NHANES 2017 to 2020 pre-pandemic audiometry files.

This is step one of the EarTwin public-tier pipeline. It downloads the SAS
transport files from CDC, records a provenance manifest, parses them, and emits
tidy tables that the derivation rule engine consumes. It does not run any rules.

Everything here is offline preprocessing. Nothing in this file runs on a request.
See docs/ARCHITECTURE.md.

Usage:
    python backend/nhanes/fetch_nhanes.py                  # download, verify, parse, emit
    python backend/nhanes/fetch_nhanes.py --download-only
    python backend/nhanes/fetch_nhanes.py --verify         # re-check cached files against the manifest
    python backend/nhanes/fetch_nhanes.py --inventory      # report variable availability, no output files

Licence note: NHANES is US federal government public-use data. There is no data
use agreement and no redistribution restriction, which is why the public tier is
the critical path. See docs/DISORDER_RULES.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA_DIR = HERE / "data"
RAW_DIR = DATA_DIR / "raw"
OUT_DIR = DATA_DIR / "tidy"
MANIFEST_PATH = DATA_DIR / "manifest.json"

# The 2017 to 2020 pre-pandemic files live under the 2017 year directory.
# URL pattern confirmed against wwwn.cdc.gov, and every URL below returns 206 to
# a range request as of the last run. See backend/nhanes/README.md for why this
# cycle was chosen over the others.
BASE_URL = "https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2017/DataFiles"
USER_AGENT = "EarTwin-preprocessing/0.1 (academic POC; contact via repo)"
CHUNK = 1 << 16


@dataclass(frozen=True)
class NhanesFile:
    code: str
    description: str
    # Variables the derivation rules need. Absence is reported, never silently tolerated.
    required: tuple[str, ...] = ()
    optional: tuple[str, ...] = ()

    @property
    def url(self) -> str:
        return f"{BASE_URL}/{self.code}.xpt"

    @property
    def doc_url(self) -> str:
        return f"{BASE_URL}/{self.code}.htm"

    @property
    def path(self) -> Path:
        return RAW_DIR / f"{self.code}.xpt"


AIR_CONDUCTION = tuple(
    f"AUXU{freq}{side}"
    for side in ("R", "L")
    for freq in ("500", "1K1", "1K2", "2K", "3K", "4K", "6K", "8K")
)
TYMPANOMETRY = (
    "AUXTMEPR", "AUXTPVR", "AUXTWIDR", "AUXTCOMR",
    "AUXTMEPL", "AUXTPVL", "AUXTWIDL", "AUXTCOML",
)
TYMPANOGRAM_TYPE = ("AUATYMTR", "AUATYMTL")
OTOSCOPY = (
    "AUXROTSP", "AUXROEXC", "AUXROIMC", "AUXROCOL", "AUXROABN", "AUDROABC",
    "AUXOTSPL", "AUXLOEXC", "AUXLOIMC", "AUXLOCOL", "AUXLOABN", "AUDLOABC",
)

FILES = (
    NhanesFile(
        code="P_AUX",
        description="Audiometry: air conduction, tympanometry summary, tympanogram type, otoscopy",
        required=("SEQN",) + AIR_CONDUCTION + TYMPANOMETRY + TYMPANOGRAM_TYPE + OTOSCOPY,
        optional=("AUAEXSTS", "AUAMODE", "AUAEAR", "AUAREQC", "AUALEQC"),
    ),
    NhanesFile(
        code="P_AUXAR",
        description="Acoustic reflex, per ear per stimulus level",
        required=("SEQN", "RFXSEAR", "RFXLEVEL", "RFXRFXDC"),
    ),
    NhanesFile(
        code="P_AUXTYM",
        description="Tympanometry raw pressure and admittance arrays (256 points per ear)",
        required=("SEQN", "TYXPEAR"),
    ),
    NhanesFile(
        code="P_AUQ",
        description="Audiometry questionnaire: tinnitus, noise exposure, hearing difficulty",
        required=("SEQN",),
    ),
    NhanesFile(
        code="P_DEMO",
        description="Demographics: age, sex, survey design variables",
        required=("SEQN", "RIDAGEYR", "RIAGENDR"),
        optional=("RIDRETH3", "WTMECPRP", "SDMVPSU", "SDMVSTRA"),
    ),
)

# Guard for the claim in docs/DISORDER_RULES.md that NHANES has no bone
# conduction. If CDC ever adds it, this fires and the rule set can be widened.
BONE_CONDUCTION_PATTERN = re.compile(r"^AUX?B|BONE", re.IGNORECASE)


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def download(spec: NhanesFile, force: bool = False) -> tuple[bool, str]:
    """Download one file if it is not already cached. Returns (downloaded, sha256)."""
    if spec.path.exists() and not force:
        return False, sha256_of(spec.path)

    spec.path.parent.mkdir(parents=True, exist_ok=True)
    tmp = spec.path.with_suffix(".xpt.part")
    request = urllib.request.Request(spec.url, headers={"User-Agent": USER_AGENT})

    try:
        with urllib.request.urlopen(request, timeout=120) as response, tmp.open("wb") as out:
            total = response.headers.get("Content-Length")
            total_n = int(total) if total else None
            written = 0
            while True:
                block = response.read(CHUNK)
                if not block:
                    break
                out.write(block)
                written += len(block)
                if total_n:
                    pct = 100 * written / total_n
                    print(f"\r  {spec.code}: {written / 1e6:6.1f} MB ({pct:5.1f}%)", end="", flush=True)
                else:
                    print(f"\r  {spec.code}: {written / 1e6:6.1f} MB", end="", flush=True)
        print()
    except (urllib.error.URLError, urllib.error.HTTPError) as exc:
        tmp.unlink(missing_ok=True)
        raise SystemExit(f"fatal: could not download {spec.url}: {exc}") from exc

    tmp.replace(spec.path)
    return True, sha256_of(spec.path)


def read_xpt(path: Path):
    try:
        import pandas as pd
    except ImportError:
        raise SystemExit(
            "fatal: pandas is required to parse the transport files.\n"
            "       pip install -r backend/requirements.txt"
        )
    # NHANES ships SAS v5 transport. pandas reads it without SAS installed.
    return pd.read_sas(path, format="xport", encoding="latin-1")


def report_variables(spec: NhanesFile, frame) -> list[str]:
    """Report which required variables are present. Returns the missing ones."""
    columns = set(frame.columns)
    missing = [name for name in spec.required if name not in columns]
    present_optional = [name for name in spec.optional if name in columns]

    print(f"\n{spec.code}: {len(frame):,} rows, {len(columns)} variables")
    print(f"  {spec.description}")
    print(f"  required present: {len(spec.required) - len(missing)}/{len(spec.required)}")
    if missing:
        print(f"  MISSING REQUIRED: {', '.join(missing)}")
    if spec.optional:
        print(f"  optional present: {', '.join(present_optional) or 'none'}")

    bone = sorted(c for c in columns if BONE_CONDUCTION_PATTERN.search(c))
    if bone:
        print(
            f"  NOTE: variables matching the bone conduction pattern found: {', '.join(bone)}.\n"
            "        docs/DISORDER_RULES.md states NHANES has none. Verify against the\n"
            "        codebook and widen the rule set if this is genuinely bone conduction."
        )
    return missing


def emit_tidy(frames: dict, out_dir: Path) -> None:
    """Write the tables the rule engine consumes. One row per participant per file."""
    import pandas as pd

    out_dir.mkdir(parents=True, exist_ok=True)

    aux = frames.get("P_AUX")
    demo = frames.get("P_DEMO")
    if aux is None or demo is None:
        print("skipping tidy output: P_AUX or P_DEMO missing")
        return

    demo_cols = [c for c in ("SEQN", "RIDAGEYR", "RIAGENDR", "RIDRETH3", "WTMECPRP", "SDMVPSU", "SDMVSTRA")
                 if c in demo.columns]
    merged = aux.merge(demo[demo_cols], on="SEQN", how="left")

    audiometry_path = out_dir / "audiometry.csv"
    merged.to_csv(audiometry_path, index=False)
    print(f"wrote {audiometry_path} ({len(merged):,} rows, {len(merged.columns)} columns)")

    reflex = frames.get("P_AUXAR")
    if reflex is not None:
        # Keep the summary columns only. The 340 array columns are for plotting a
        # single case on demand, not for the rule engine, so they stay in the raw file.
        summary_cols = [c for c in ("SEQN", "RFXSEAR", "RFXLEVEL", "RFXRFXDC") if c in reflex.columns]
        reflex_path = out_dir / "acoustic_reflex.csv"
        reflex[summary_cols].to_csv(reflex_path, index=False)
        print(f"wrote {reflex_path} ({len(reflex):,} rows)")

    auq = frames.get("P_AUQ")
    if auq is not None:
        auq_path = out_dir / "questionnaire.csv"
        auq.to_csv(auq_path, index=False)
        print(f"wrote {auq_path} ({len(auq):,} rows, {len(auq.columns)} columns)")


def write_manifest(entries: list[dict]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "cycle": "NHANES 2017-2020 pre-pandemic",
        "base_url": BASE_URL,
        "licence": "US federal government public-use data, no data use agreement",
        "files": entries,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"\nmanifest: {MANIFEST_PATH}")


def verify_against_manifest() -> int:
    if not MANIFEST_PATH.exists():
        print(f"fatal: no manifest at {MANIFEST_PATH}, run without --verify first", file=sys.stderr)
        return 2

    manifest = json.loads(MANIFEST_PATH.read_text())
    failures = 0
    for entry in manifest["files"]:
        path = RAW_DIR / f"{entry['code']}.xpt"
        if not path.exists():
            print(f"MISSING  {entry['code']}")
            failures += 1
            continue
        actual = sha256_of(path)
        if actual != entry["sha256"]:
            print(f"MISMATCH {entry['code']}\n  manifest {entry['sha256']}\n  on disk  {actual}")
            failures += 1
        else:
            print(f"ok       {entry['code']}  {entry['bytes'] / 1e6:.1f} MB")

    print()
    if failures:
        print(f"{failures} file(s) failed verification")
        return 1
    print("all files match the manifest")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--download-only", action="store_true", help="fetch and manifest, do not parse")
    parser.add_argument("--inventory", action="store_true", help="report variable availability, emit nothing")
    parser.add_argument("--verify", action="store_true", help="re-check cached files against the manifest")
    parser.add_argument("--force", action="store_true", help="re-download even if cached")
    parser.add_argument("--out", type=Path, default=OUT_DIR, help="tidy output directory")
    args = parser.parse_args()

    if args.verify:
        return verify_against_manifest()

    print(f"NHANES 2017-2020 pre-pandemic, {len(FILES)} files")
    print(f"cache: {RAW_DIR}\n")

    entries = []
    for spec in FILES:
        downloaded, digest = download(spec, force=args.force)
        size = spec.path.stat().st_size
        if not downloaded:
            print(f"  {spec.code}: cached, {size / 1e6:.1f} MB")
        entries.append(
            {
                "code": spec.code,
                "description": spec.description,
                "url": spec.url,
                "doc_url": spec.doc_url,
                "bytes": size,
                "sha256": digest,
                "fetched_at": datetime.now(timezone.utc).isoformat(),
            }
        )

    write_manifest(entries)

    if args.download_only:
        return 0

    frames = {}
    missing_total = 0
    for spec in FILES:
        frame = read_xpt(spec.path)
        frames[spec.code] = frame
        missing_total += len(report_variables(spec, frame))

    if missing_total:
        print(
            f"\n{missing_total} required variable(s) missing across the file set.\n"
            "The rule engine will emit INSUFFICIENT_INPUT for anything that depends on them.\n"
            "Check the codebooks before assuming this is a bug: NHANES variable names\n"
            "do change between cycles."
        )

    if args.inventory:
        return 0

    print()
    emit_tidy(frames, args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
