"""Inventory the Z-Anatomy FBX sources that feed the EarTwin atlas export.

    blender --background --python backend/blender/inventory_zanatomy.py

Imports each source FBX, bakes transforms so vertex coordinates are world
coordinates, and writes one JSON per file listing every mesh object with its
vertex count and world bounding box. Nothing is exported; this exists so the
selection map in `ear_selection.py` is written against what the atlas actually
contains rather than against guessed names.

Output: backend/blender/inventory/<source>.json

Offline precompute, per golden rule 5 in docs/ARCHITECTURE.md.
"""

import json
import sys
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ear_selection import SOURCES  # noqa: E402

OUT_DIR = Path(__file__).resolve().parent / "inventory"


def flatten_transforms():
    """Bake object transforms into vertex data so mesh coords are world coords.

    Both steps are load-bearing and both were learned the expensive way on
    BrainTwin. Z-Anatomy parents anatomy under system-level empties that carry
    real transform, so parents are cleared with CLEAR_KEEP_TRANSFORM first.
    Z-Anatomy also mirrors left to right by sharing one mesh datablock between
    the .l and .r objects; transform_apply refuses multi-user data and aborts
    the whole operation with only a warning, leaving every object holding
    untransformed coordinates. make_single_user runs first for that reason.
    """
    bpy.ops.object.select_all(action="SELECT")
    bpy.context.view_layer.objects.active = bpy.data.objects[0]
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")

    bpy.ops.object.select_all(action="DESELECT")
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    if not meshes:
        return
    for obj in meshes:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.make_single_user(object=True, obdata=True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)


def describe(obj):
    coords = [v.co for v in obj.data.vertices]
    if not coords:
        return {"name": obj.name, "verts": 0, "min": None, "max": None}
    lo = [min(c[i] for c in coords) for i in range(3)]
    hi = [max(c[i] for c in coords) for i in range(3)]
    return {
        "name": obj.name,
        "verts": len(coords),
        "tris": sum(len(p.vertices) - 2 for p in obj.data.polygons),
        "min": [round(v, 5) for v in lo],
        "max": [round(v, 5) for v in hi],
    }


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for key, path in SOURCES.items():
        if not path.exists():
            raise SystemExit(f"fatal: missing source FBX {path}")
        bpy.ops.wm.read_factory_settings(use_empty=True)
        print(f"[import] {key}: {path.name}", flush=True)
        bpy.ops.import_scene.fbx(filepath=str(path))
        flatten_transforms()

        entries = [
            describe(o)
            for o in bpy.data.objects
            if o.type == "MESH" and o.data is not None
        ]
        entries.sort(key=lambda e: e["name"])
        out = OUT_DIR / f"{key}.json"
        out.write_text(json.dumps(entries, indent=1) + "\n")
        print(f"[wrote]  {out}  ({len(entries)} mesh objects)", flush=True)


main()
