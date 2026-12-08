"""The plain-language text doctors read: every sentence sourced, none of it developer notation.

The descriptions and anatomy notes are what a clinician reads in the structure panel and on
the disorder pages. Two failures matter. A description with no source would be the app making
up a medical statement (golden rule 1). A note still carrying `TODO(ent-review)` or a raw id
would put developer notation in front of a doctor; review status has its own field and badge.
"""

import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "backend" / "blender"))

import structure_descriptions as SD  # noqa: E402
from ear_selection import HEAD_SHELL_STRUCTURE_ID, PAIRED  # noqa: E402

CITATION = re.compile(r"^(URL:https://\S+|PMID:\d+|DOI:10\.\S+)$")
DEVELOPER_NOTATION = re.compile(r"TODO\(|NEEDS_SOURCE|ear-[lr{]|\bBLOCKED\b")

# Surface landmarks for which no checkable source was found on 2026-12-08. They stay visibly
# unsourced until one is supplied; docs/DISORDER_RULES.md lists where to look.
KNOWN_GAPS = {
    "ear-{s}-fossa-antihelica",
    "ear-{s}-eminentia-scaphae",
    "ear-{s}-anterior-notch",
    "ear-{s}-apex",
}

DISORDERS = json.loads((REPO_ROOT / "contract/fixtures/disorders.json").read_text(encoding="utf-8"))
RULES = json.loads((REPO_ROOT / "contract/fixtures/rules.json").read_text(encoding="utf-8"))


def test_every_atlas_part_has_a_description_entry():
    templates = {HEAD_SHELL_STRUCTURE_ID} | {sid for _, _, sid, *_ in PAIRED}
    assert templates == set(SD.DESCRIPTIONS)


def test_every_written_description_carries_a_real_citation():
    for template, (text, source) in SD.DESCRIPTIONS.items():
        if template in KNOWN_GAPS:
            assert SD.description_for(template) == (SD.NEEDS_SOURCE, None)
            continue
        assert CITATION.match(source), f"{template}: {source!r} is not a citation"
        assert len(text) > 20 and not DEVELOPER_NOTATION.search(text), template


def test_a_gap_is_never_filled_with_a_guess():
    assert SD.description_for("ear-{s}-not-a-part") == (SD.NEEDS_SOURCE, None)


def test_every_disorder_reads_in_plain_language_with_a_source():
    for disorder in DISORDERS:
        assert CITATION.match(disorder["description_source"]), disorder["disorder_id"]
        assert not DEVELOPER_NOTATION.search(disorder["description"]), disorder["disorder_id"]
        for entry in disorder["affected_structures"]:
            assert CITATION.match(entry["source"]), (disorder["disorder_id"], entry)
            assert not DEVELOPER_NOTATION.search(entry["note"]), (disorder["disorder_id"], entry)
            assert entry["note"].endswith("."), "a note joins its substitution reason as prose"


def test_sensorineural_losses_mark_the_hearing_nerve_as_possibly_affected():
    """CDC: sensorineural loss is 'a problem in the way the inner ear or hearing nerve works'.
    The atlas draws the vestibulocochlear nerve, so the old 'no hearing nerve' note was wrong."""
    for disorder_id in ("sensorineural-hearing-loss", "mixed-hearing-loss"):
        disorder = next(d for d in DISORDERS if d["disorder_id"] == disorder_id)
        nerve = [e for e in disorder["affected_structures"] if "vestibulocochlear-nerve" in e["structure_id"]]
        assert {e["structure_id"] for e in nerve} == {
            "ear-r-vestibulocochlear-nerve", "ear-l-vestibulocochlear-nerve"
        }
        assert all(e["role"] == "secondary" for e in nerve)


def test_rule_caveats_read_as_plain_language():
    """Each caveat is shown to doctors as "Limits of this finding", so it may not carry
    review markers, engine vocabulary or script names. Review status has its own badge."""
    notation = re.compile(DEVELOPER_NOTATION.pattern + r"|INSUFFICIENT_INPUT|\.py\b|\bR\d\d\b")
    for rule in RULES:
        assert not notation.search(rule["caveat"]), rule["rule_id"]
