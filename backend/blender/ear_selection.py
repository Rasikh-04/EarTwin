"""Which Z-Anatomy objects become which EarTwin atlas layer, and the frame they land in.

Pure data plus pure functions. No `bpy` import, so it can be read and tested with a
normal Python interpreter while `export_atlas.py` runs it inside Blender and
`build_structures.py` runs it outside.

The single load-bearing agreement in this file is that every exported glb node
name equals a `structure_id` in `structures.json`. The frontend raycasts to a node
and looks the name up; a mismatch is a contract violation. See docs/DATA_CONTRACT.md.

Every entry below was written against `inventory/*.json`, produced by
`inventory_zanatomy.py` from the FBX files themselves. Nothing here is a guess at
what Z-Anatomy contains, and structures the atlas does not carry are recorded in
ABSENT rather than invented. See docs/ATLAS_COVERAGE.md.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
FBX_DIR = Path(
    "/home/rasikh/Projects/BrainTwin/backend/assets_raw/Z-Anatomy/Resources/Models/FBX"
)

# Three sources, because the ear is split across three Z-Anatomy systems: the
# ossicles and the otic capsule are modelled as bone, the tympanic membrane and
# membranous labyrinth sit with the vestibulocochlear nerve, and the auricle is a
# set of skin surface regions rather than an organ.
SOURCES = {
    "skeletal": FBX_DIR / "SkeletalSystem100.fbx",
    "nervous": FBX_DIR / "NervousSystem100.fbx",
    "regions": FBX_DIR / "Regions of human body100.fbx",
}

# Z-Anatomy is a whole standing body in metres, +X left, +Y posterior, +Z superior.
# EarTwin atlas glbs are millimetres, +X right, +Y anterior, +Z superior, matching
# BrainTwin. Conversion is a 180 degree rotation about Z (negate X and Y) then
# scale 1000, then a translation that puts the origin at the interaural centre.
# Scale is exactly 1000 because Z-Anatomy is modelled at true anatomical size.
# Recorded in memory as `braintwin-zanatomy-alignment`.
SCALE = 1000.0

# The origin is derived at export time from the combined bounding box of the two
# temporal bones, not hardcoded, so it stays correct if the source is updated. The
# export manifest records the value that was actually used.
ORIGIN_FROM = ("skeletal", "Temporal bone")

# Label leader lines carry real anatomical names and only a handful of vertices, so
# a name filter alone exports them as if they were anatomy. Z-Anatomy suffixes them
# .g/.i/.j/.s/.t, sometimes with a numeric duplicate counter after that.
LABEL_SUFFIXES = frozenset({"g", "i", "j", "s", "t"})
MIN_VERTS = 16

SIDES = ("l", "r")
SIDE_NAME = {"l": "Left", "r": "Right"}
SIDE_FULL = {"l": "left", "r": "right"}

LAYER_FILES = {
    "head-shell": "head-shell.glb",
    "temporal-bone": "temporal-bone.glb",
    "ear-outer": "ear-outer.glb",
    "ear-middle": "ear-middle.glb",
    "ear-inner": "ear-inner.glb",
}

# Paired structures. `object` gets `.l` or `.r` appended; `structure_id` and `name`
# get the side substituted. Z-Anatomy's `.l` is anatomical left: `Temporal bone.l`
# sits at positive X and Z-Anatomy's +X is left, so the suffix maps straight across.
#
# Fields: source, object base name, structure_id template, display name template,
# layer, region, and parent structure_id template or None.
PAIRED = (
    # --- outer ear -------------------------------------------------------------
    # The auricle in Z-Anatomy is a set of skin surface patches, not a cartilage
    # solid. They tile the pinna, so every patch has to ship or the surface has a
    # hole in it. That is why the list is longer than the clinically interesting
    # subset. See docs/ATLAS_COVERAGE.md.
    ("regions", "Auricular region", "ear-{s}-auricle", "{S} auricle", "ear-outer", "outer", None),
    ("regions", "Helix", "ear-{s}-helix", "{S} helix", "ear-outer", "outer", "ear-{s}-auricle"),
    ("regions", "Antihelix", "ear-{s}-antihelix", "{S} antihelix", "ear-outer", "outer", "ear-{s}-auricle"),
    ("regions", "Crura of antihelix", "ear-{s}-antihelix-crura", "{S} crura of antihelix", "ear-outer", "outer", "ear-{s}-antihelix"),
    ("regions", "Fossa antihelica", "ear-{s}-fossa-antihelica", "{S} fossa antihelica", "ear-outer", "outer", "ear-{s}-antihelix"),
    ("regions", "Tragus", "ear-{s}-tragus", "{S} tragus", "ear-outer", "outer", "ear-{s}-auricle"),
    ("regions", "Antitragus", "ear-{s}-antitragus", "{S} antitragus", "ear-outer", "outer", "ear-{s}-auricle"),
    ("regions", "Intertragic incisure", "ear-{s}-intertragic-incisure", "{S} intertragic incisure", "ear-outer", "outer", "ear-{s}-auricle"),
    ("regions", "Concha of auricle", "ear-{s}-concha", "{S} concha of auricle", "ear-outer", "outer", "ear-{s}-auricle"),
    ("regions", "Cavity of concha", "ear-{s}-concha-cavity", "{S} cavity of concha", "ear-outer", "outer", "ear-{s}-concha"),
    ("regions", "Cymba conchae", "ear-{s}-cymba-conchae", "{S} cymba conchae", "ear-outer", "outer", "ear-{s}-concha"),
    ("regions", "Eminentia conchae", "ear-{s}-eminentia-conchae", "{S} eminentia conchae", "ear-outer", "outer", "ear-{s}-concha"),
    ("regions", "Scapha", "ear-{s}-scapha", "{S} scapha", "ear-outer", "outer", "ear-{s}-auricle"),
    ("regions", "Eminentia scaphae", "ear-{s}-eminentia-scaphae", "{S} eminentia scaphae", "ear-outer", "outer", "ear-{s}-scapha"),
    ("regions", "Triangular fossa", "ear-{s}-triangular-fossa", "{S} triangular fossa", "ear-outer", "outer", "ear-{s}-auricle"),
    ("regions", "Eminentia fossae triangularis", "ear-{s}-eminentia-fossae-triangularis", "{S} eminentia fossae triangularis", "ear-outer", "outer", "ear-{s}-triangular-fossa"),
    ("regions", "Lobule of auricle", "ear-{s}-lobule", "{S} lobule of auricle", "ear-outer", "outer", "ear-{s}-auricle"),
    ("regions", "Anterior notch of auricle", "ear-{s}-anterior-notch", "{S} anterior notch of auricle", "ear-outer", "outer", "ear-{s}-auricle"),
    ("regions", "Apex of auricle", "ear-{s}-apex", "{S} apex of auricle", "ear-outer", "outer", "ear-{s}-auricle"),
    ("regions", "Auricular tubercle", "ear-{s}-auricular-tubercle", "{S} auricular tubercle", "ear-outer", "outer", "ear-{s}-auricle"),
    ("regions", "Posterior auricular groove", "ear-{s}-posterior-auricular-groove", "{S} posterior auricular groove", "ear-outer", "outer", "ear-{s}-auricle"),
    # --- middle ear ------------------------------------------------------------
    ("nervous", "Tympanic membrane", "ear-{s}-tympanic-membrane", "{S} tympanic membrane", "ear-middle", "middle", None),
    ("skeletal", "Malleus", "ear-{s}-malleus", "{S} malleus", "ear-middle", "middle", None),
    ("skeletal", "Incus", "ear-{s}-incus", "{S} incus", "ear-middle", "middle", None),
    ("skeletal", "Stapes", "ear-{s}-stapes", "{S} stapes", "ear-middle", "middle", None),
    ("nervous", "Auditory tube", "ear-{s}-auditory-tube", "{S} auditory (Eustachian) tube", "ear-middle", "middle", None),
    ("nervous", "Chorda tympani", "ear-{s}-chorda-tympani", "{S} chorda tympani", "ear-middle", "middle", None),
    # --- inner ear -------------------------------------------------------------
    ("nervous", "Cochlea", "ear-{s}-cochlea", "{S} cochlea", "ear-inner", "inner", None),
    ("nervous", "Vestibule", "ear-{s}-vestibule", "{S} vestibule", "ear-inner", "inner", None),
    ("nervous", "Vestibulocochlear nerve (VIII)", "ear-{s}-vestibulocochlear-nerve", "{S} vestibulocochlear nerve (VIII)", "ear-inner", "inner", None),
    # --- skeletal --------------------------------------------------------------
    ("skeletal", "Temporal bone", "bone-{s}-temporal", "{S} temporal bone", "temporal-bone", "skeletal", None),
)

# The head shell is one node. Z-Anatomy has no single skin mesh; the surface is
# tiled by named region patches, so the shell is those patches joined. Any patch
# left out is a hole in the head, which is why the list is exhaustive over the
# head and neck rather than curated.
HEAD_SHELL_STRUCTURE_ID = "head-skin"
HEAD_SHELL_NAME = "Head surface"
HEAD_SHELL_SOURCE = "regions"
HEAD_SHELL_PATCHES = (
    "Frontal region", "Parietal region", "Occipital region", "Temporal region",
    "Mastoid region", "Orbital region", "Infra-orbital region", "Eyebrow",
    "Nasal region", "Oral region", "Buccal region", "Zygomatic region",
    "Parotideomasseteric region", "Mental region", "Mentolabial sulcus",
    "Nasolabial sulcus", "Philtrum", "Labial commissure", "Angle of mouth",
    "Tubercle of upper lip", "Submandibular triangle", "Submental triangle",
    "Carotid triangle",
)

# Present in the source but deliberately excluded from the head shell: hair cards
# render as opaque shells without their original shader and read as a helmet.
HEAD_SHELL_EXCLUDE = ("Hairs of head", "Hairs of eyebrow", "Eyelashes")

# Structures the contract fixtures originally listed that Z-Anatomy does not carry
# as geometry. Verified against inventory/*.json: each of these exists in the atlas
# only as a label leader line (8 vertices, `.j` or `.t` suffixed), which is a text
# anchor and not a surface. They are recorded rather than approximated, per golden
# rule 1. See docs/ATLAS_COVERAGE.md.
ABSENT = {
    "ear-{s}-external-acoustic-meatus": "No canal geometry. The external acoustic meatus is a lumen through the temporal bone and Z-Anatomy does not model it as a surface.",
    "ear-{s}-tympanic-cavity": "No cavity geometry. The middle ear cleft is a space, not a modelled surface.",
    "ear-{s}-stapes-base": "Label only. `Base of stapes` exists as an 8-vertex leader line; the stapes ships as one mesh.",
    "ear-{s}-stapes-anterior-limb": "Label only. Ships as part of `ear-{s}-stapes`.",
    "ear-{s}-stapes-posterior-limb": "Label only. Ships as part of `ear-{s}-stapes`.",
    "ear-{s}-incus-short-limb": "Label only. Ships as part of `ear-{s}-incus`.",
    "ear-{s}-semicircular-canals": "Label only. The three canal labels anchor on the `Vestibule` mesh, which spans 12.9 mm and is the bony labyrinth as a single body, so the canals ship inside `ear-{s}-vestibule`. TODO(ent-review) on whether that node should be renamed.",
    "ear-{s}-foramen-singulare": "Label only. A foramen is a hole in the petrous bone and has no surface of its own.",
    "ear-{s}-cochlear-nerve": "Excluded, not absent. `Cochlear nerve.l` (468 verts) has no `.r` partner; the unsuffixed `Cochlear nerve` (881 verts) sits on the right but is not a mirror of the left one, so which object is the right cochlear nerve cannot be established from the source. The parent `ear-{s}-vestibulocochlear-nerve` is cleanly paired and ships instead.",
    "ear-{s}-vestibular-nerve": "Excluded for symmetry with the cochlear nerve. `Vestibular nerve.l/.r` are cleanly paired, but shipping the vestibular branch without the cochlear branch would misrepresent the auditory pathway in an ear application.",
}


def is_label(name):
    """True for label leader lines and text anchors, which are not anatomy."""
    parts = name.lower().split(".")
    return any(part in LABEL_SUFFIXES for part in parts[1:])


def sided(template, side):
    return template.format(s=side, S=SIDE_NAME[side])


def source_object_name(base, side):
    return f"{base}.{side}"


def expected_nodes():
    """Every glb node name the export must produce, keyed by layer."""
    nodes = {layer: [] for layer in LAYER_FILES}
    nodes["head-shell"].append(HEAD_SHELL_STRUCTURE_ID)
    for _source, _obj, sid, _name, layer, _region, _parent in PAIRED:
        for side in SIDES:
            nodes[layer].append(sided(sid, side))
    return nodes


def structure_records():
    """The `structures.json` catalog, generated from the same map the export uses.

    Descriptions come from `structure_descriptions.py`, each with its source. A part with
    no checked source stays `NEEDS_SOURCE`: a normal-function description is a clinical
    claim and gets written only with a citation, per golden rule 1.
    """
    from structure_descriptions import description_for

    head_text, head_source = description_for(HEAD_SHELL_STRUCTURE_ID)
    records = [
        {
            "structure_id": HEAD_SHELL_STRUCTURE_ID,
            "name": HEAD_SHELL_NAME,
            "atlas_source": "z-anatomy",
            "side": "none",
            "region": "surface",
            "mesh_ref": f"/assets/atlas/{LAYER_FILES['head-shell']}",
            # Verified rather than TODO(mesh-check): build_structures.py reads the
            # node names back out of the exported glb and refuses to write this file
            # unless they match in both directions.
            "mesh_status": "verified",
            "parent_structure_id": None,
            "normal_function_description": head_text,
            "description_source": head_source,
            "review_status": "pending",
        }
    ]
    for _source, _obj, sid, name, layer, region, parent in PAIRED:
        text, source = description_for(sid)
        for side in SIDES:
            records.append(
                {
                    "structure_id": sided(sid, side),
                    "name": sided(name, side),
                    "atlas_source": "z-anatomy",
                    "side": SIDE_FULL[side],
                    "region": region,
                    "mesh_ref": f"/assets/atlas/{LAYER_FILES[layer]}",
                    "mesh_status": "verified",
                    "parent_structure_id": sided(parent, side) if parent else None,
                    "normal_function_description": text,
                    "description_source": source,
                    "review_status": "pending",
                }
            )
    return records
