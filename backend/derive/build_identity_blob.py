"""Encrypt an identity table into the blob the app decrypts at request time.

This is the producer for `EARTWIN_IDENTITY_BLOB`. It is deliberately a separate
script from the public tier build: the two outputs of the clinic projection go to
different places and must never be produced by the same write, so that a mistake
in one cannot put identities into the other.

Nothing here writes into the repository tree. The blob and the key are printed for
an operator to paste into deployment configuration, and the input file is expected
to live outside the repo. Golden rule 6: nothing identified reaches the public tier.

Usage
-----

    # Generate a key once. Keep it in the deployment's secret store, not in a file.
    python backend/derive/build_identity_blob.py --new-key

    # Encrypt an identity table under that key.
    python backend/derive/build_identity_blob.py \\
        --identities ~/eartwin-private/identities.json \\
        --key "$EARTWIN_IDENTITY_KEY"

The input is a JSON object keyed by `case_id`, one entry per clinic case, matching
the Identity shape in docs/DATA_CONTRACT.md:

    {
      "efp-001": {
        "case_id": "efp-001",
        "full_name": "...", "date_of_birth": "1985-04-02", "sex": "F",
        "address": "...", "city": "...", "province": "...", "facility": "...",
        "telephoneno": "...", "mobileno": "...",
        "mother_name": "...", "father_name": "...",
        "presenting_complaint": "...", "comment": "..."
      }
    }

An identity entry carries no clinical measurements. Identity and findings are joined
in the browser after authentication and never in a stored artifact, which is what
stops the two tiers from being rejoinable by anyone who obtains one of them.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import secrets
import sys
from pathlib import Path

# AES-256-GCM. Blob layout is iv(12) || ciphertext || tag(16), base64 encoded — this
# must match frontend/lib/identity.ts, which is the only reader.
KEY_BYTES = 32
IV_BYTES = 12

IDENTITY_FIELDS = {
    "case_id", "full_name", "date_of_birth", "sex", "address", "city", "province",
    "facility", "telephoneno", "mobileno", "mother_name", "father_name",
    "presenting_complaint", "comment",
}

# Anything that would make the blob a second copy of the case set rather than a
# lookup table. An identity entry that carried measurements could be joined to a
# public case without authenticating at all.
CLINICAL_FIELDS = {
    "measurements", "derived", "insufficient_input", "structure_mappings",
    "air_conduction_db", "bone_conduction_db", "tympanogram", "otoscopy",
    "acoustic_reflex", "pta4_db", "who_grade",
}

# NHANES participants have no identity entry, by design: the route 404s for them
# regardless of session, and putting one here would contradict that.
PUBLIC_SOURCE_PREFIX = "nhanes-"


def fail(message: str) -> None:
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(1)


def new_key() -> str:
    return base64.b64encode(secrets.token_bytes(KEY_BYTES)).decode()


def load_key(raw: str | None) -> bytes:
    raw = raw or os.environ.get("EARTWIN_IDENTITY_KEY")
    if not raw:
        fail("no key: pass --key or set EARTWIN_IDENTITY_KEY (--new-key generates one)")
    try:
        key = base64.b64decode(raw, validate=True)
    except Exception:
        fail("key is not valid base64")
    if len(key) != KEY_BYTES:
        fail(f"key must decode to {KEY_BYTES} bytes, got {len(key)}")
    return key


def validate(table: dict) -> None:
    """Refuse to encrypt anything that is not an identity lookup table.

    Every check here is a refusal rather than a repair. A blob that was silently
    corrected would differ from what the operator reviewed.
    """
    if not isinstance(table, dict):
        fail("identity file must be a JSON object keyed by case_id")
    if not table:
        fail("identity file is empty")

    for case_id, entry in table.items():
        where = f"{case_id}"
        if not isinstance(entry, dict):
            fail(f"{where}: entry must be an object")
        if case_id.startswith(PUBLIC_SOURCE_PREFIX):
            fail(
                f"{where}: NHANES participants have no identity. The identity route "
                "returns 404 for them regardless of session, and an entry here would "
                "contradict that."
            )
        if entry.get("case_id") != case_id:
            fail(f"{where}: entry case_id is {entry.get('case_id')!r}, not the key")

        unknown = set(entry) - IDENTITY_FIELDS
        clinical = unknown & CLINICAL_FIELDS
        if clinical:
            fail(
                f"{where}: identity entries carry no clinical data, found "
                f"{sorted(clinical)}. Findings and identity are joined in the browser "
                "after auth, never in a stored artifact."
            )
        if unknown:
            fail(f"{where}: unknown field(s) {sorted(unknown)}")


def encrypt(table: dict, key: bytes) -> str:
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError:
        fail("pip install cryptography (see backend/requirements-dev.txt)")

    iv = secrets.token_bytes(IV_BYTES)
    plaintext = json.dumps(table, separators=(",", ":")).encode()
    # AESGCM.encrypt appends the 16-byte tag to the ciphertext, which is the layout
    # frontend/lib/identity.ts splits off the end.
    sealed = AESGCM(key).encrypt(iv, plaintext, None)
    return base64.b64encode(iv + sealed).decode()


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--identities", type=Path, help="JSON identity table, outside the repo")
    parser.add_argument("--key", help="base64 32-byte key; defaults to $EARTWIN_IDENTITY_KEY")
    parser.add_argument("--new-key", action="store_true", help="print a fresh key and exit")
    args = parser.parse_args()

    if args.new_key:
        print(new_key())
        return 0

    if not args.identities:
        parser.error("--identities is required (or use --new-key)")
    if not args.identities.exists():
        fail(f"{args.identities} does not exist")

    repo_root = Path(__file__).resolve().parents[2]
    if repo_root in args.identities.resolve().parents:
        fail(
            f"{args.identities} is inside the repository. Identity data lives outside "
            "the tree so it cannot be committed by accident."
        )

    table = json.loads(args.identities.read_text())
    validate(table)
    blob = encrypt(table, load_key(args.key))

    print(f"{len(table)} identities encrypted.\n", file=sys.stderr)
    print("EARTWIN_IDENTITY_BLOB=" + blob)
    print(
        "\nPaste into deployment configuration alongside its key. Neither belongs in "
        "a file in this repository.",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
