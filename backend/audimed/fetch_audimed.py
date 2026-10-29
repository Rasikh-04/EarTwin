#!/usr/bin/env python3
"""Download every patient row from a running Audimed API into a private file.

    python backend/audimed/fetch_audimed.py --base-url https://<api-host> \\
        --user <userName> --out ~/eartwin-private/audimed-patients.json

The password is prompted for, never taken from an argument or echoed. The token stays in
memory. Uses the API's own full-download endpoint (`?view=sync`, id order, 200 per page),
so it is read-only. The output is raw patient data with identity intact: it must live
outside the repository and is written mode 600.

Paths default to the production ones; pass --patient-path/--user-path for a test deploy.
"""

from __future__ import annotations

import argparse
import getpass
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
PAGE_SIZE = 200


def call(url: str, body: dict | None = None, token: str | None = None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--user", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--patient-path", default="/api/patient")
    parser.add_argument("--user-path", default="/api/user")
    args = parser.parse_args()

    out = args.out.expanduser().resolve()
    if out.is_relative_to(ROOT):
        print(f"error: --out {out} is inside the repository", file=sys.stderr)
        return 1

    base = args.base_url.rstrip("/")
    login = call(f"{base}{args.user_path}/authenticate",
                 {"userName": args.user, "password": getpass.getpass("Audimed password: ")})
    token = login["token"]

    rows, after_id = [], 0
    while True:
        page = call(f"{base}{args.patient_path}/?view=sync&after_id={after_id}&limit={PAGE_SIZE}",
                    token=token)
        rows.extend(page["data"])
        print(f"{len(rows)} / {page.get('total', '?')}", file=sys.stderr)
        if page["done"]:
            break
        after_id = page["next_after_id"]

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"rows": rows}, indent=1) + "\n")
    out.chmod(0o600)
    print(f"wrote {len(rows)} rows to {out} (mode 600)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
