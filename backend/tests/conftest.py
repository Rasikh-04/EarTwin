"""The derive modules import each other flatly (`import thresholds as T`), which is
what lets them run as plain scripts. Tests join that same path rather than adding
package machinery the pipeline does not use."""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

for candidate in (REPO_ROOT / "backend" / "derive", REPO_ROOT / "contract"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))
