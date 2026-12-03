"use client";

import { useLayoutEffect, useMemo, useRef } from "react";
import { useGLTF } from "@react-three/drei";
import * as THREE from "three";

import {
  ATLAS_COLORS,
  CUTAWAY_LAYERS,
  LAYER_FILES,
  baseColorFor,
  materialFor,
} from "@/lib/atlas";
import type { LayerName } from "@/lib/types";

/**
 * One glb layer. Every node name in the file equals a structure_id in
 * structures.json — that agreement is what makes picking work without any
 * per-vertex CPU work, and the contract validator fails if it ever breaks.
 *
 * Highlighting is a material swap on the picked node (performance rules,
 * docs/ARCHITECTURE.md). Geometry is never rebuilt and vertices are never recoloured.
 */

export type HighlightRole = "primary" | "secondary" | "hover" | "selected";

interface Props {
  layer: LayerName;
  /** structure_id -> role. Structures absent from the map render in their base colour. */
  highlights: Map<string, HighlightRole>;
  clippingPlanes?: THREE.Plane[];
  /** Dim structures on the other side once the user has committed to one ear. */
  focusSide?: "left" | "right" | null;
  /**
   * Render this whole layer translucent so what it encloses shows through.
   *
   * Used for the two layers that are enclosures rather than subjects: the head
   * shell at the head view, and the temporal bone in the cutaway. The ossicles
   * sit inside the petrous bone, so no clipping plane can both keep the bone
   * and reveal them — ghosting the enclosure is the only way to show both.
   */
  ghosted?: boolean;
  visible?: boolean;
  /**
   * Whether this layer answers the pointer at all. False for scenery — see
   * SCENERY_LAYERS.
   */
  pickable?: boolean;
  onPick?: (structureId: string) => void;
  onHover?: (structureId: string | null) => void;
}

export function AtlasLayer({
  layer,
  highlights,
  clippingPlanes,
  focusSide = null,
  ghosted = false,
  visible = true,
  pickable = true,
  onPick,
  onHover,
}: Props) {
  const { scene } = useGLTF(LAYER_FILES[layer]);
  const rootRef = useRef<THREE.Group>(null);

  // Clone once per layer instance so two mounted viewers cannot fight over one
  // cached scene graph's materials.
  const cloned = useMemo(() => scene.clone(true), [scene]);

  const meshes = useMemo(() => {
    const found: { structureId: string; mesh: THREE.Mesh }[] = [];
    cloned.traverse((object) => {
      if ((object as THREE.Mesh).isMesh) {
        found.push({ structureId: object.name, mesh: object as THREE.Mesh });
      }
    });
    return found;
  }, [cloned]);

  // Materials are created once per mesh and mutated in place on highlight change.
  // Creating a material per render would leak GPU programs on every hover.
  // `materialFor` picks the finish from the structure's tissue class.
  const materials = useMemo(() => {
    const byId = new Map<string, THREE.MeshPhysicalMaterial>();
    for (const { structureId } of meshes) {
      byId.set(structureId, materialFor(structureId));
    }
    return byId;
  }, [meshes]);

  useLayoutEffect(() => {
    return () => {
      for (const material of materials.values()) material.dispose();
    };
  }, [materials]);

  useLayoutEffect(() => {
    for (const { structureId } of meshes) {
      const material = materials.get(structureId);
      if (!material) continue;

      const role = highlights.get(structureId);
      const dimmed = isOtherSide(structureId, focusSide);
      // The only two reasons a surface is ever see-through: it is an enclosure
      // the reader has asked to see through, or it belongs to the ear they are
      // not looking at.
      const ghost = dimmed || ghosted;

      material.color.set(role ? highlightColor(role) : baseColorFor(structureId));
      material.emissive.set(role ? highlightColor(role) : "#000000");
      // Affected structures glow a little so red still reads as red in the shadowed
      // side of the cutaway; hover and selection stay subtler.
      material.emissiveIntensity =
        role === "primary" ? 0.5 : role === "secondary" ? 0.35 : role ? 0.28 : 0;
      material.transparent = ghost;
      material.opacity = dimmed ? 0.12 : ghost ? 0.22 : 1;
      // Opaque geometry always writes depth. Previously the head shell sat at
      // opacity 0.9, which failed the `> 0.95` test, so it never occluded
      // itself — you saw its own backfaces and the auricle washed out
      // underneath, and the whole head read as a ghost instead of the solid
      // mesh Blender shows. Depth writing is what makes it solid.
      material.depthWrite = !ghost;
      material.clippingPlanes = clippingPlanes ?? null;
      material.clipShadows = Boolean(clippingPlanes);
      material.needsUpdate = true;
    }
  }, [meshes, materials, highlights, focusSide, ghosted, clippingPlanes]);

  useLayoutEffect(() => {
    for (const { structureId, mesh } of meshes) {
      const material = materials.get(structureId);
      if (material) mesh.material = material;
    }
  }, [meshes, materials]);

  // What the reader can see is what they can click. Nothing here changes the
  // render; it changes which meshes the raycaster is allowed to return, and
  // without it the pointer keeps hitting surfaces that are no longer on screen.
  useLayoutEffect(() => {
    for (const { structureId, mesh } of meshes) {
      const inert =
        !pickable ||
        !visible ||
        // A ghost is something you look through. Leaving it pickable means the
        // temporal bone answers every click aimed at the ossicles behind it.
        ghosted ||
        isOtherSide(structureId, focusSide);
      mesh.raycast = inert ? never : clipAwareRaycast(mesh, clippingPlanes);
    }
    return () => {
      for (const { mesh } of meshes) mesh.raycast = THREE.Mesh.prototype.raycast;
    };
  }, [meshes, pickable, visible, ghosted, focusSide, clippingPlanes]);

  return (
    <group ref={rootRef} visible={visible} name={layer}>
      <primitive
        object={cloned}
        onPointerOver={(event: { stopPropagation: () => void; object: THREE.Object3D }) => {
          event.stopPropagation();
          onHover?.(event.object.name);
        }}
        onPointerOut={(event: { stopPropagation: () => void }) => {
          event.stopPropagation();
          onHover?.(null);
        }}
        onClick={(event: { stopPropagation: () => void; object: THREE.Object3D }) => {
          event.stopPropagation();
          onPick?.(event.object.name);
        }}
      />
    </group>
  );
}

/** Whether a structure belongs to the ear the reader is not looking at. */
function isOtherSide(structureId: string, focusSide: "left" | "right" | null): boolean {
  if (focusSide === null) return false;
  return structureId.includes(focusSide === "left" ? "-r-" : "-l-");
}

/** A raycast that never reports a hit. */
function never() {}

/**
 * The mesh's own raycast, minus any hit that falls on the clipped-away side of
 * the cutaway.
 *
 * A clipping plane is a fragment-shader effect — the raycaster has never heard
 * of it. So the lateral shell, the ear canal wall and the whole pinna went on
 * swallowing clicks after the cutaway visually removed them, and aiming at the
 * incus reported "posterior auricular groove" instead. Three keeps the side of
 * the plane its normal points into, which is `distanceToPoint >= 0`.
 */
function clipAwareRaycast(
  mesh: THREE.Mesh,
  planes: THREE.Plane[] | undefined,
): THREE.Mesh["raycast"] {
  if (!planes || planes.length === 0) return THREE.Mesh.prototype.raycast;

  return (raycaster, intersects) => {
    const hits: THREE.Intersection[] = [];
    THREE.Mesh.prototype.raycast.call(mesh, raycaster, hits);
    for (const hit of hits) {
      if (planes.some((plane) => plane.distanceToPoint(hit.point) < 0)) continue;
      intersects.push(hit);
    }
  };
}

function highlightColor(role: HighlightRole): string {
  switch (role) {
    case "primary":
      return ATLAS_COLORS.highlightPrimary;
    case "secondary":
      return ATLAS_COLORS.highlightSecondary;
    case "hover":
    case "selected":
      return ATLAS_COLORS.hover;
  }
}

/**
 * Only the entry layers are preloaded. The inner ear layers are fetched when the
 * user opens a cutaway, not on first paint — preloading all five here would undo
 * the whole reason the export is layered.
 */
export function preloadCutawayLayers() {
  for (const layer of CUTAWAY_LAYERS) useGLTF.preload(LAYER_FILES[layer]);
}
