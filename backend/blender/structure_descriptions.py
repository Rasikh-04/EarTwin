"""What each part of the ear model is and does, in plain words, with its source.

Read by `ear_selection.structure_records()`, which writes these into `structures.json` as
`normal_function_description` and `description_source`. Keyed by the side-less structure id
template, so the left and right part always carry the same text.

Every entry was written from the wording of the cited page, read on 2026-12-08. A part with no
checked source stays NEEDS_SOURCE, which the UI shows as a visible gap rather than text this
project made up (golden rule 1). The sentences that start "In this 3D model" describe the atlas,
not anatomy; they come from docs/ATLAS_COVERAGE.md.

Each source is listed with its date in docs/DISORDER_RULES.md, "Plain-language descriptions".
Everything here is pending ENT review, and a clinician can correct any of it in the app.
"""

from __future__ import annotations

NEEDS_SOURCE = "NEEDS_SOURCE"

NIDCD_HEARING = "URL:https://www.nidcd.nih.gov/health/how-do-we-hear"
NIDCD_BALANCE = "URL:https://www.nidcd.nih.gov/health/balance-disorders"
MEDLINEPLUS_BAROTRAUMA = "URL:https://medlineplus.gov/ency/article/001064.htm"
# Gray's Anatomy (1918, public domain), as transcribed by UNSW Embryology.
GRAYS_AURICLE = "URL:https://embryology.med.unsw.edu.au/embryology/index.php/File:Gray0904.jpg"
GRAYS_CARTILAGE = "URL:https://embryology.med.unsw.edu.au/embryology/index.php/File:Gray0905.jpg"
WIKIPEDIA_AURICLE = "URL:https://en.wikipedia.org/wiki/Auricle_(anatomy)"
WIKIPEDIA_EARLOBE = "URL:https://en.wikipedia.org/wiki/Earlobe"
WIKIPEDIA_CHORDA_TYMPANI = "URL:https://en.wikipedia.org/wiki/Chorda_tympani"
WIKIPEDIA_VIII = "URL:https://en.wikipedia.org/wiki/Vestibulocochlear_nerve"
WIKIPEDIA_TEMPORAL_BONE = "URL:https://en.wikipedia.org/wiki/Temporal_bone"
Z_ANATOMY = "URL:https://github.com/LluisV/Z-Anatomy"

_OSSICLES = (
    "one of the three tiny bones of the middle ear (malleus, incus and stapes). Together they "
    "pick up the eardrum's vibrations, amplify them and pass them to the cochlea in the inner ear."
)

DESCRIPTIONS: dict[str, tuple[str, str]] = {
    "head-skin": (
        "The skin surface of the head, shown so the ear can be found and turned to. It is not "
        "part of any finding.",
        Z_ANATOMY,
    ),
    # --- outer ear -------------------------------------------------------------------------
    "ear-{s}-auricle": (
        "The visible part of the outer ear. Sound waves enter the outer ear and travel along "
        "the ear canal to the eardrum. In this 3D model the auricle also stands in for the ear "
        "canal, which the atlas does not draw.",
        NIDCD_HEARING,
    ),
    "ear-{s}-helix": ("The prominent outer rim of the auricle.", GRAYS_AURICLE),
    "ear-{s}-antihelix": (
        "A curved ridge of the auricle that runs parallel with, and in front of, the helix.",
        GRAYS_AURICLE,
    ),
    "ear-{s}-antihelix-crura": (
        "The two branches the antihelix divides into at its upper end. The triangular fossa "
        "lies between them.",
        GRAYS_AURICLE,
    ),
    "ear-{s}-fossa-antihelica": ("NEEDS_SOURCE", ""),
    "ear-{s}-tragus": (
        "A small pointed flap in front of the concha that projects backward over the opening "
        "of the ear canal.",
        GRAYS_AURICLE,
    ),
    "ear-{s}-antitragus": (
        "A small bump opposite the tragus, separated from it by the intertragic notch.",
        GRAYS_AURICLE,
    ),
    "ear-{s}-intertragic-incisure": (
        "The notch between the tragus and the antitragus.",
        GRAYS_AURICLE,
    ),
    "ear-{s}-concha": (
        "The deep, roomy hollow of the auricle that the antihelix curves around. Its upper part "
        "is the cymba conchae and its lower part the cavum conchae.",
        GRAYS_AURICLE,
    ),
    "ear-{s}-concha-cavity": ("The lower part of the concha (cavum conchae).", GRAYS_AURICLE),
    "ear-{s}-cymba-conchae": ("The upper part of the concha.", GRAYS_AURICLE),
    "ear-{s}-eminentia-conchae": (
        "A raised area on the back (head side) of the auricle's cartilage, separated from the "
        "eminentia triangularis by a transverse groove.",
        GRAYS_CARTILAGE,
    ),
    "ear-{s}-scapha": (
        "The narrow curved groove between the helix and the antihelix.",
        GRAYS_AURICLE,
    ),
    "ear-{s}-eminentia-scaphae": ("NEEDS_SOURCE", ""),
    "ear-{s}-triangular-fossa": (
        "The triangular hollow between the two crura of the antihelix.",
        GRAYS_AURICLE,
    ),
    "ear-{s}-eminentia-fossae-triangularis": (
        "A raised area on the back (head side) of the auricle's cartilage, separated from the "
        "eminentia conchae by a transverse groove.",
        GRAYS_CARTILAGE,
    ),
    "ear-{s}-lobule": (
        "The earlobe: the soft lower part of the outer ear, made of tough fibrous and fatty "
        "tissue with no cartilage.",
        WIKIPEDIA_EARLOBE,
    ),
    "ear-{s}-anterior-notch": ("NEEDS_SOURCE", ""),
    "ear-{s}-apex": ("NEEDS_SOURCE", ""),
    "ear-{s}-auricular-tubercle": (
        "Darwin's tubercle: a small bump often seen on the helix where it turns downward at "
        "the back.",
        GRAYS_AURICLE,
    ),
    "ear-{s}-posterior-auricular-groove": (
        "The groove behind the ear, where the back of the auricle meets the side of the head.",
        WIKIPEDIA_AURICLE,
    ),
    # --- middle ear ------------------------------------------------------------------------
    "ear-{s}-tympanic-membrane": (
        "The eardrum. It vibrates when sound waves reach it and passes the vibrations to the "
        "three tiny bones of the middle ear.",
        NIDCD_HEARING,
    ),
    "ear-{s}-malleus": (f"The malleus is {_OSSICLES}", NIDCD_HEARING),
    "ear-{s}-incus": (f"The incus is {_OSSICLES}", NIDCD_HEARING),
    "ear-{s}-stapes": (f"The stapes is {_OSSICLES}", NIDCD_HEARING),
    "ear-{s}-auditory-tube": (
        "The Eustachian tube connects the middle ear to the back of the nose and upper throat. "
        "Swallowing or yawning opens it, letting air into or out of the middle ear so the "
        "pressure on both sides of the eardrum stays equal.",
        MEDLINEPLUS_BAROTRAUMA,
    ),
    "ear-{s}-chorda-tympani": (
        "A branch of the facial nerve. It carries taste from the front two-thirds of the "
        "tongue and nerve supply to two salivary glands, and on its way it runs across the "
        "eardrum, close to the malleus.",
        WIKIPEDIA_CHORDA_TYMPANI,
    ),
    # --- inner ear -------------------------------------------------------------------------
    "ear-{s}-cochlea": (
        "A snail-shaped structure in the inner ear, filled with fluid. Sound vibrations make "
        "the fluid ripple, the hair cells inside respond, and the auditory nerve carries the "
        "signal to the brain.",
        NIDCD_HEARING,
    ),
    "ear-{s}-vestibule": (
        "Part of the inner ear's balance system (the labyrinth). Its fluid-filled pouches, the "
        "utricle and saccule, tell the brain the position of the head with respect to "
        "gravity. In this 3D model the vestibule and the three semicircular canals are one "
        "shape.",
        NIDCD_BALANCE,
    ),
    "ear-{s}-vestibulocochlear-nerve": (
        "The eighth cranial nerve. It carries sound and balance information from the inner "
        "ear to the brain through its two divisions: the cochlear nerve (hearing) and the "
        "vestibular nerve (balance).",
        WIKIPEDIA_VIII,
    ),
    # --- skeletal --------------------------------------------------------------------------
    "bone-{s}-temporal": (
        "A paired bone at the side and base of the skull. It houses the structures of the ear.",
        WIKIPEDIA_TEMPORAL_BONE,
    ),
}


def description_for(template: str) -> tuple[str, str | None]:
    """(normal_function_description, description_source) for a side-less id template.

    A template with no entry, or an entry still waiting on a source, gets NEEDS_SOURCE and no
    source, never a guess.
    """
    text, source = DESCRIPTIONS.get(template, (NEEDS_SOURCE, ""))
    if text == NEEDS_SOURCE or not source:
        return NEEDS_SOURCE, None
    return text, source
