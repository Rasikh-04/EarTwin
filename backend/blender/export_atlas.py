"""Export the EarTwin atlas layers from Z-Anatomy.

    blender --background --python backend/blender/export_atlas.py

Reads the three Z-Anatomy FBX sources named in `ear_selection.py`, keeps only the
objects that map to a `structure_id`, converts them into the atlas frame, and
writes five glbs into `frontend/public/assets/atlas/`, plus a manifest recording
exactly which source object produced each node.

Every exported node name equals a `structure_id`. That agreement is what lets the
frontend raycast to a node and look it up, and it is checked here rather than
being left to the validator: a wanted object that the source does not contain is a
hard failure, not a warning, because a silently missing structure looks the same
in the UI as a structure with nothing wrong with it.

Everything here is offline precompute, per golden rule 5 in docs/ARCHITECTURE.md.
"""

import json
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ear_selection import (  # noqa: E402
    HEAD_SHELL_EXCLUDE,
    HEAD_SHELL_NAME,
    HEAD_SHELL_PATCHES,
    HEAD_SHELL_SOURCE,
    HEAD_SHELL_STRUCTURE_ID,
    LAYER_FILES,
    MIN_VERTS,
    ORIGIN_FROM,
    PAIRED,
    ROOT,
    SCALE,
    SIDES,
    SOURCES,
    is_label,
    sided,
    source_object_name,
)

OUT_DIR = ROOT / "frontend/public/assets/atlas"
MANIFEST_PATH = OUT_DIR / "manifest.json"

# Combined triangle budget across all five layers, from docs/ARCHITECTURE.md.
TRIANGLE_BUDGET = 150_000


def wanted_by_source():
    """{source: {z_anatomy_object_name: structure_id}} for the paired structures."""
    plan = {key: {} for key in SOURCES}
    for source, obj, sid, _name, _layer, _region, _parent in PAIRED:
        for side in SIDES:
            plan[source][source_object_name(obj, side)] = sided(sid, side)
    return plan


def head_shell_objects():
    """Z-Anatomy object names that tile the head and neck surface."""
    names = set()
    for patch in HEAD_SHELL_PATCHES:
        for side in SIDES:
            names.add(f"{patch}.{side}")
        names.add(patch)
    return names


def flatten_new(new_objects):
    """Bake transforms into vertex data for the objects a single import produced.

    Both steps are load-bearing and both were learned the expensive way on
    BrainTwin. Z-Anatomy parents anatomy under system-level empties that carry real
    transform, so parents are cleared with CLEAR_KEEP_TRANSFORM before the empties
    are deleted; clearing them the other way round silently teleports the whole
    selection. Z-Anatomy also mirrors left to right by sharing one mesh datablock
    between the `.l` and `.r` objects, and `transform_apply` refuses multi-user data
    and aborts the entire operation with only a warning, leaving every object
    holding untransformed coordinates. `make_single_user` runs first for that reason.
    """
    bpy.ops.object.select_all(action="DESELECT")
    for obj in new_objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = next(iter(new_objects))
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")

    bpy.ops.object.select_all(action="DESELECT")
    meshes = [o for o in new_objects if o.type == "MESH"]
    if not meshes:
        return
    for obj in meshes:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.make_single_user(object=True, obdata=True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)


def delete(objects):
    if not objects:
        return
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.ops.object.delete()


def usable_mesh(obj):
    return (
        obj.type == "MESH"
        and obj.data is not None
        and len(obj.data.vertices) >= MIN_VERTS
        and not is_label(obj.name)
    )


def bounds(objects):
    """World-space min/max over a set of objects whose transforms are baked."""
    lo = [float("inf")] * 3
    hi = [float("-inf")] * 3
    for obj in objects:
        for vert in obj.data.vertices:
            for axis in range(3):
                lo[axis] = min(lo[axis], vert.co[axis])
                hi[axis] = max(hi[axis], vert.co[axis])
    return lo, hi


def import_and_keep(source, wanted, shell_names):
    """Import one FBX, keep the wanted objects renamed, delete everything else.

    Returns (renamed, shell_objects, missing).
    """
    path = SOURCES[source]
    if not path.exists():
        raise SystemExit(f"fatal: missing source FBX {path}")

    before = set(bpy.data.objects)
    print(f"[import] {source}: {path.name}", flush=True)
    bpy.ops.import_scene.fbx(filepath=str(path))
    new = [o for o in bpy.data.objects if o not in before]
    flatten_new(new)

    by_name = {o.name: o for o in new}
    renamed = {}
    keep = []

    for object_name, structure_id in wanted.items():
        obj = by_name.get(object_name)
        if obj is None or not usable_mesh(obj):
            continue
        obj.name = structure_id
        obj.data.name = structure_id
        renamed[structure_id] = object_name
        keep.append(obj)

    shell = []
    if source == HEAD_SHELL_SOURCE:
        for object_name in sorted(shell_names):
            obj = by_name.get(object_name)
            if obj is None or obj.name in HEAD_SHELL_EXCLUDE:
                continue
            if obj.type != "MESH" or obj.data is None or is_label(obj.name):
                continue
            shell.append(obj)
        keep.extend(shell)

    missing = sorted(set(wanted.values()) - set(renamed))
    delete([o for o in new if o not in keep])
    print(f"[keep]   {source}: {len(renamed)} structures, {len(shell)} shell patches", flush=True)
    return renamed, shell, missing


def join_shell(shell):
    """Join the head and neck surface patches into the single `head-skin` node."""
    if not shell:
        raise SystemExit("fatal: no head shell patches found; head-shell.glb would be empty")
    bpy.ops.object.select_all(action="DESELECT")
    for obj in shell:
        obj.select_set(True)
    target = shell[0]
    bpy.context.view_layer.objects.active = target
    bpy.ops.object.join()
    target.name = HEAD_SHELL_STRUCTURE_ID
    target.data.name = HEAD_SHELL_STRUCTURE_ID
    return target


def to_atlas_frame(objects, origin):
    """Rotate 180 degrees about Z, scale to millimetres, recentre on the origin.

    Two negative scale factors are a rotation, not a mirror, so winding and normals
    are unaffected and no recalculate pass is needed.
    """
    flip_scale = Matrix.Diagonal((-SCALE, -SCALE, SCALE, 1.0)).to_4x4()
    target_origin = flip_scale @ Vector(origin)
    move = Matrix.Translation(-target_origin)

    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.matrix_world = move @ flip_scale @ obj.matrix_world
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return [round(v, 4) for v in target_origin]


def strip_materials(objects):
    """Drop source materials. The frontend highlights by material swap, so it owns
    appearance entirely, and the Z-Anatomy shaders do not survive glTF usefully."""
    for obj in objects:
        obj.data.materials.clear()


def triangles(obj):
    return sum(len(p.vertices) - 2 for p in obj.data.polygons)


def export_layer(layer, objects):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / LAYER_FILES[layer]
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.export_scene.gltf(
        filepath=str(out_path),
        export_format="GLB",
        use_selection=True,
        export_apply=True,
        # The atlas glbs store raw Z-up coordinates and the canvas applies the
        # Z-up to Y-up rotation once for all layers; letting the exporter also
        # convert rotates twice. Draco is off because this Blender has no libdraco.
        export_yup=False,
        export_draco_mesh_compression_enable=False,
        export_cameras=False,
        export_lights=False,
    )
    return out_path


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    plan = wanted_by_source()
    shell_names = head_shell_objects()

    provenance = {}
    shell_objects = []
    missing = []
    for source in SOURCES:
        renamed, shell, absent = import_and_keep(source, plan[source], shell_names)
        for structure_id, object_name in renamed.items():
            provenance[structure_id] = {"source": source, "object": object_name}
        shell_objects.extend(shell)
        missing.extend(absent)

    if missing:
        raise SystemExit(
            "fatal: the source atlas does not contain these wanted structures:\n  "
            + "\n  ".join(missing)
            + "\nEither the object name in ear_selection.PAIRED is wrong or the source"
            "\nchanged. Do not approximate the geometry; record it in ABSENT instead."
        )

    shell_patch_names = sorted(o.name for o in shell_objects)
    head = join_shell(shell_objects)
    provenance[HEAD_SHELL_STRUCTURE_ID] = {
        "source": HEAD_SHELL_SOURCE,
        "object": f"{len(shell_patch_names)} region patches joined",
        "patches": shell_patch_names,
    }

    origin_objects = [
        bpy.data.objects[sided(sid, side)]
        for _source, obj, sid, _name, _layer, _region, _parent in PAIRED
        for side in SIDES
        if (_source, obj) == ORIGIN_FROM
    ]
    lo, hi = bounds(origin_objects)
    origin = ((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2)
    print(f"[frame]  source origin (metres): {[round(v, 5) for v in origin]}", flush=True)

    everything = [o for o in bpy.data.objects if o.type == "MESH"]
    target_origin = to_atlas_frame(everything, origin)
    strip_materials(everything)
    print(f"[frame]  atlas origin (mm, pre-recentre): {target_origin}", flush=True)

    layers = {layer: [] for layer in LAYER_FILES}
    layers["head-shell"].append(head)
    for _source, _obj, sid, _name, layer, _region, _parent in PAIRED:
        for side in SIDES:
            layers[layer].append(bpy.data.objects[sided(sid, side)])

    manifest_layers = {}
    total_tris = 0
    for layer, objects in layers.items():
        path = export_layer(layer, objects)
        nodes = []
        for obj in sorted(objects, key=lambda o: o.name):
            tris = triangles(obj)
            total_tris += tris
            nodes.append(
                {
                    "structure_id": obj.name,
                    "triangles": tris,
                    "vertices": len(obj.data.vertices),
                    **provenance[obj.name],
                }
            )
        manifest_layers[layer] = {
            "file": LAYER_FILES[layer],
            "bytes": path.stat().st_size,
            "nodes": nodes,
        }
        print(
            f"[export] {LAYER_FILES[layer]:<20} {len(nodes):>3} nodes  "
            f"{sum(n['triangles'] for n in nodes):>7,} tris  {path.stat().st_size / 1e6:5.2f} MB",
            flush=True,
        )

    manifest = {
        "atlas_source": "Z-Anatomy, CC BY-SA 4.0, github.com/LluisV/Z-Anatomy",
        "source_files": {k: v.name for k, v in SOURCES.items()},
        "frame": {
            "units": "millimetres",
            "axes": "+X right, +Y anterior, +Z superior, Z-up as stored",
            "scale_from_source": SCALE,
            "rotation": "180 degrees about Z (negate X and Y)",
            "origin": "interaural centre, from the combined temporal bone bounding box",
            "origin_in_source_metres": [round(v, 5) for v in origin],
        },
        "total_triangles": total_tris,
        "triangle_budget": TRIANGLE_BUDGET,
        "layers": manifest_layers,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"\n[total]  {total_tris:,} triangles against a budget of {TRIANGLE_BUDGET:,}")
    if total_tris > TRIANGLE_BUDGET:
        print("[warn]   over budget: decimate before shipping")
    print(f"[wrote]  {MANIFEST_PATH}")


main()
