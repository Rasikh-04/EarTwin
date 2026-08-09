"""Where a disorder's anatomical claim names a structure the atlas cannot draw.

`docs/ATLAS_COVERAGE.md` lists the structures Z-Anatomy has no geometry for. Four
of them are the primary site of a disorder in the catalog, so the highlight has to
land somewhere else or not at all. Neither silently dropping the claim nor silently
moving it is acceptable, so each substitution is declared here with its reason, and
every substituted entry carries `substituted_for` into `disorders.json` and from
there into each case's `structure_mappings`.

The anatomical claim in the catalog does not change. What changes is which surface
the UI lights up, and the case file says so.
"""

SUBSTITUTIONS = {
    "ear-{s}-external-acoustic-meatus": {
        "use": "ear-{s}-auricle",
        "reason": (
            "The ear canal is a lumen and Z-Anatomy models no surface for it. The "
            "auricle is the nearest exported structure and is the surface a clinician "
            "looks through to see the canal. The highlight is less specific than the "
            "claim and the case records that."
        ),
    },
    "ear-{s}-tympanic-cavity": {
        "use": "ear-{s}-tympanic-membrane",
        "reason": (
            "The middle ear cleft is a space with no modelled surface. The tympanic "
            "membrane is its lateral wall and is what tympanometry actually measures, "
            "so it carries the highlight for effusion and for acute otitis media."
        ),
    },
    "ear-{s}-stapes-base": {
        "use": "ear-{s}-stapes",
        "reason": (
            "The footplate is a label anchor, not geometry. The whole stapes carries "
            "the highlight, which over-states the extent of a fixation but does not "
            "move it to a different bone."
        ),
    },
}


def apply(structure_id: str) -> tuple[str, str | None, str | None]:
    """Return (structure_id_to_draw, substituted_for, reason).

    Works on concrete sided ids, so the templates are matched with the side removed
    and put back afterwards.
    """
    for template, rule in SUBSTITUTIONS.items():
        for side in ("l", "r"):
            if structure_id == template.format(s=side):
                return rule["use"].format(s=side), structure_id, rule["reason"]
    return structure_id, None, None
