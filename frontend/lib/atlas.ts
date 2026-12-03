import * as THREE from "three";

import type { LayerName, Side } from "./types";

/**
 * Constants for the Z-Anatomy derived atlas. The numbers here follow the export
 * manifest at /assets/atlas/manifest.json and the traps recorded in
 * docs/ARCHITECTURE.md — read that before changing any of them.
 */

/** Layer files, in the order they should be fetched. */
export const LAYER_FILES: Record<LayerName, string> = {
  "head-shell": "/assets/atlas/head-shell.glb",
  "temporal-bone": "/assets/atlas/temporal-bone.glb",
  "ear-outer": "/assets/atlas/ear-outer.glb",
  "ear-middle": "/assets/atlas/ear-middle.glb",
  "ear-inner": "/assets/atlas/ear-inner.glb",
};

/** Shown on first paint. The rest are fetched when the user enters a cutaway. */
export const ENTRY_LAYERS: LayerName[] = ["head-shell", "ear-outer"];

export const CUTAWAY_LAYERS: LayerName[] = [
  "head-shell",
  "temporal-bone",
  "ear-outer",
  "ear-middle",
  "ear-inner",
];

/**
 * The outer shell gets clipped; the middle and inner ear never do — the cutaway
 * exists to reveal them, so cutting them defeats it.
 *
 * `ear-outer` belongs on this list even though it is an ear layer. The auricle
 * is outer surface, it sits at |x| ~65-80 mm, and the cutaway camera sits at
 * 42 mm from the temporal bone — so an unclipped pinna is a wall directly
 * between the reader and the ossicles. This only became visible once the
 * meshes started writing depth; while everything was translucent the pinna was
 * something you saw through rather than something in the way.
 */
export const CLIPPED_LAYERS: LayerName[] = [
  "head-shell",
  "temporal-bone",
  "ear-outer",
];

/**
 * Layers that are scenery rather than subject, and so never answer a click.
 *
 * The head shell is one mesh covering the whole skull, so picking it lights the
 * entire head — and it sits between the reader and every ear structure, which
 * made it the thing they hit whenever they aimed slightly wide. Its single
 * structure (`head-skin`, region "surface") carries no clinical content, so
 * nothing is lost by taking it out of the pointer's way.
 */
export const SCENERY_LAYERS: LayerName[] = ["head-shell"];

/**
 * The atlas is stored Z-up (per manifest.frame.axes) and Three.js is Y-up. Applying
 * this rotation once on the root group keeps every layer in register; the alternative,
 * baking it per layer at export, was rejected in ARCHITECTURE.md.
 */
export const Z_UP_TO_Y_UP_X_ROTATION = -Math.PI / 2;

/**
 * Scene units are millimetres. The stapes is about 3 mm across, so a near plane sized
 * for a whole head z-fights on the ossicles. Per view near planes carry that on their
 * own — the cutaway's 0.4 / 2000 is a 5000:1 ratio — so the logarithmic depth buffer
 * docs/ARCHITECTURE.md offers as the alternative is not enabled; it does not compose
 * with the AO pass. Verify any change on the stapes specifically, not on the head.
 */
/**
 * How deep the cutaway cuts, as a distance from the midline in millimetres.
 *
 * Measured from the exported glbs rather than guessed (all values are the
 * right-side node bounds; the left mirrors them):
 *
 *   temporal bone      x  9.6 .. 72.4
 *   cochlea            x 36.3 .. 42.7
 *   vestibule          x 34.6 .. 44.9
 *   stapes             x 41.0 .. 45.0
 *   incus / malleus    x 45.0 .. 50.0
 *   tympanic membrane  x 45.7 .. 50.6
 *   auricle            x 54.6 .. 78.9
 *
 * So the ear apparatus occupies x 34..51 and the pinna starts at 54.6. Cutting
 * to 52 takes off the lateral bone shell, the ear canal wall and the pinna,
 * and stops just outside the drum — the middle and inner ear are exposed with
 * the bone that houses them still in place.
 *
 * The previous value was 6, which is medial to the whole apparatus: it deleted
 * the entire ear-side temporal bone and left the ossicles floating in front of
 * the opposite half of the face.
 */
export const CUTAWAY_DEPTH_MM = 52;

/** Where the cutaway camera looks: the centroid of the ossicle and labyrinth
 *  cluster above, expressed in world (Y-up) coordinates. Stored (x, y, z)
 *  becomes world (x, z, -y) once the root group rotation is applied. */
export const CUTAWAY_FOCUS = { lateral: 45, y: -5, z: 1 } as const;

export const CAMERA = {
  // 520 rather than 420: the head shell carries the neck and jaw patches down
  // past the interaural origin, so framing tight on the origin ran the chin off
  // the bottom of the frame. `lift` raises the look-at off the ear line onto
  // the middle of the actual mesh.
  head: { near: 5, far: 4000, distance: 520, fov: 35, lift: 25 },
  cutaway: { near: 0.4, far: 2000, distance: 42, fov: 30, lift: 0 },
} as const;

/** How close the camera may dolly, per view. Millimetres from the orbit target. */
export const ZOOM = {
  head: { min: 150, max: 1200 },
  cutaway: { min: 6, max: 220 },
} as const;

/**
 * Wheel delta to dolly factor, as `exp(deltaY * rate)`. One notch is ~100, so a
 * notch moves the camera about 8% — slow enough that the two orders of
 * magnitude between the head view and the cutaway both feel controllable.
 */
export const WHEEL_ZOOM_RATE = 0.0008;

/** What one press of the zoom buttons is worth. */
export const ZOOM_BUTTON_FACTOR = 1.3;

/**
 * The camera flight between views.
 *
 * `rate` feeds an exponential approach; `arrivalFraction` is the share of the
 * view's own camera distance within which the flight is considered finished.
 * It has to be relative, not absolute: 1 mm is a rounding error at the head
 * view and a quarter of the way across the middle ear in the cutaway.
 *
 * Arriving matters more than it sounds. The rig only steers during a flight —
 * once it lands it lets go of the camera entirely, which is what leaves the
 * reader free to orbit. An approach that never terminates would drag the view
 * back to its preset every frame.
 */
export const CAMERA_FLIGHT = { rate: 3.5, arrivalFraction: 0.01 } as const;

export interface CameraTargets {
  position: THREE.Vector3;
  lookAt: THREE.Vector3;
}

/** Where the camera sits and looks for a given view. */
export function cameraTargetsFor(cutaway: boolean, side: Side | null): CameraTargets {
  if (!cutaway || !side) {
    // Look a little above the interaural line: the shell carries the jaw and
    // neck well below the origin, so aiming at the origin itself hangs the
    // chin off the bottom of the frame.
    return {
      lookAt: new THREE.Vector3(0, CAMERA.head.lift, 0),
      position: new THREE.Vector3(
        CAMERA.head.distance,
        CAMERA.head.distance * 0.15 + CAMERA.head.lift,
        CAMERA.head.distance * 0.35,
      ),
    };
  }

  // Origin is the interaural centre. CUTAWAY_FOCUS is the measured centroid of
  // the ossicles and labyrinth, already in world (Y-up) coordinates — aiming at
  // the old ±65 put the crosshair on the pinna, which the cutaway removes.
  const sign = side === "left" ? -1 : 1;
  const lateral = sign * CUTAWAY_FOCUS.lateral;
  return {
    lookAt: new THREE.Vector3(lateral, CUTAWAY_FOCUS.y, CUTAWAY_FOCUS.z),
    position: new THREE.Vector3(
      lateral + sign * CAMERA.cutaway.distance,
      CUTAWAY_FOCUS.y + CAMERA.cutaway.distance * 0.35,
      CUTAWAY_FOCUS.z + CAMERA.cutaway.distance * 0.5,
    ),
  };
}

/**
 * Lighting, per theme. Ported from BrainTwin's AtlasCanvas rig.
 *
 * The light theme lifts ambient and fill above the dark theme's: on a
 * near-white stage an under-lit subject reads as a dark blob, which is the
 * opposite of the problem you have on a dark stage.
 *
 * These are roughly half BrainTwin's numbers, and deliberately so. BrainTwin
 * uses point lights sitting 400 units out, so its subject only ever receives
 * what survives the inverse-square falloff. VIEWER_LIGHTS here are directional
 * (see below) and therefore lose nothing over distance; carrying BrainTwin's
 * values across unchanged blew the bone and skin out to flat white.
 */
export const LIGHTING = {
  light: {
    hemi: { intensity: 0.35, color: "#eef4fc", ground: "#c9d2df" },
    ambient: 0.2,
    key: 1.1,
    fill: 0.35,
    back: 0.45,
  },
  dark: {
    hemi: { intensity: 0.3, color: "#cdd8e8", ground: "#12161d" },
    ambient: 0.1,
    key: 1.3,
    fill: 0.35,
    back: 0.7,
  },
} as const;

/**
 * A three-point rig expressed in camera space and re-seated every frame, so the
 * anatomy is lit from wherever the reader is standing rather than from a fixed
 * world direction that goes flat as they orbit.
 *
 * These are *directions*, not positions — the departure from BrainTwin, which
 * places point lights at a fixed 400 units. EarTwin's camera travels from 420 mm
 * at the head to 42 mm inside the temporal bone, so a fixed distance would
 * change the lighting character between the two views. Directional lights are
 * distance-independent and read identically at both scales.
 */
export const VIEWER_LIGHTS = [
  // Key: above and to the viewer's left, forward of them.
  { offset: [-0.62, 0.52, 0.58], color: "#fff3ea", role: "key" },
  // Fill: opposite side, slightly below, lifting the shadowed half.
  { offset: [0.78, -0.16, 0.42], color: "#9ec5ff", role: "fill" },
  // Rim: past the subject and shining back at the viewer.
  { offset: [0.18, 0.62, -1.0], color: "#cfe0ff", role: "back" },
] as const;

/**
 * Material colours, resolved once rather than read from CSS per frame.
 *
 * Every part of the ear has its own colour so the parts read apart at a glance, and
 * **red is reserved for "affected"**: no base colour is red, pink or orange, so a red
 * surface always means a finding in this patient. Display choices, not anatomy.
 */
export const ATLAS_COLORS = {
  headShell: "#d8c3b4",
  headShellClipped: "#c9b3a3",
  // Cool grey rather than beige, so bone never reads as skin in the key or the model.
  bone: "#c9ced3",
  auricle: "#e2c9b0",
  membrane: "#3d7cff",
  malleus: "#f2c94c",
  incus: "#4caf50",
  stapes: "#ab47bc",
  auditoryTube: "#8d6e63",
  cochlea: "#26c6da",
  vestibule: "#c0ca33",
  // Near-white, as nerves are, and so the chorda tympani does not vanish against the
  // gold malleus it passes.
  nerve: "#f1f3f5",
  // Affected structures. Primary: where the finding is. Secondary: the wider area a
  // finding may involve (for example the whole outer and middle ear for a conductive
  // loss, where the hearing test cannot say which part).
  highlightPrimary: "#e0182d",
  highlightSecondary: "#ff7a85",
  // Matches --color-select in the light theme, so a 3D selection and a UI
  // selection are visibly the same act.
  hover: "#0891b2",
} as const;

/**
 * The colour key shown beside the 3D ear, in the order a reader meets the parts. Each
 * entry names the structures it colours by id pattern, so `baseColorFor` and the key are
 * one table and cannot disagree. Labels are the structure names in structures.json; the
 * plain-English names in brackets are the ones MedlinePlus uses (eardrum, eustachian
 * tube), cited in docs/DISORDER_RULES.md.
 */
export const PART_KEY: readonly { label: string; color: string; matches: RegExp }[] = [
  { label: "Head surface", color: ATLAS_COLORS.headShell, matches: /^head-skin$/ },
  {
    label: "Auricle and ear canal",
    color: ATLAS_COLORS.auricle,
    // Every outer-ear part: the ear-* ids that are not a middle or inner ear structure.
    matches: /^ear-[lr]-(?!tympanic|malleus|incus|stapes|auditory|chorda|cochlea|vestibul)/,
  },
  { label: "Tympanic membrane (eardrum)", color: ATLAS_COLORS.membrane, matches: /tympanic-membrane/ },
  { label: "Malleus", color: ATLAS_COLORS.malleus, matches: /-malleus$/ },
  { label: "Incus", color: ATLAS_COLORS.incus, matches: /-incus$/ },
  { label: "Stapes", color: ATLAS_COLORS.stapes, matches: /-stapes$/ },
  { label: "Auditory tube (eustachian tube)", color: ATLAS_COLORS.auditoryTube, matches: /auditory-tube/ },
  { label: "Cochlea", color: ATLAS_COLORS.cochlea, matches: /-cochlea$/ },
  { label: "Vestibule", color: ATLAS_COLORS.vestibule, matches: /-vestibule$/ },
  { label: "Nerves", color: ATLAS_COLORS.nerve, matches: /nerve|chorda/ },
  { label: "Temporal bone", color: ATLAS_COLORS.bone, matches: /^bone-/ },
];

/**
 * Tissue classes. Colour alone does not separate an ossicle from a nerve at
 * cutaway distance — the finish does. Each class gets its own roughness and
 * clearcoat so bone reads dry and chalky while a nerve or a membrane reads wet,
 * which is the distinction Blender's shaded view gives for free and a single
 * shared MeshStandardMaterial threw away.
 *
 * Recipes follow BrainTwin's lib/atlas/tissue.ts.
 */
export type TissueClass = "skin" | "bone" | "membrane" | "wet";

export function tissueClassFor(structureId: string): TissueClass {
  if (structureId === "head-skin") return "skin";
  if (structureId.startsWith("bone-")) return "bone";
  if (structureId.includes("tympanic-membrane")) return "membrane";
  if (/-(malleus|incus|stapes)/.test(structureId)) return "bone";
  if (structureId.includes("nerve") || structureId.includes("chorda")) return "wet";
  if (structureId.includes("cochlea") || structureId.includes("vestibule")) return "wet";
  if (structureId.includes("auditory-tube")) return "wet";
  return "skin";
}

/**
 * One material per mesh, built once. `MeshPhysicalMaterial` rather than
 * `MeshStandardMaterial` because clearcoat and sheen are what make a surface
 * read as living tissue rather than clay under a lighting rig with no
 * environment map.
 *
 * Kept `DoubleSide`: the head shell and the auricle patches are open surfaces
 * with holes at the ears, orbits and neck, and any patch whose winding is
 * inverted in the Z-Anatomy source would vanish under `FrontSide`. Solidity
 * comes from depth writing (see AtlasLayer), not from face culling.
 */
export function materialFor(structureId: string): THREE.MeshPhysicalMaterial {
  const color = new THREE.Color(baseColorFor(structureId));
  const common = { color, metalness: 0, side: THREE.DoubleSide as THREE.Side };

  switch (tissueClassFor(structureId)) {
    case "skin":
      return new THREE.MeshPhysicalMaterial({
        ...common,
        roughness: 0.6,
        clearcoat: 0.24,
        clearcoatRoughness: 0.48,
        sheen: 0.55,
        sheenRoughness: 0.85,
        sheenColor: new THREE.Color("#ffcabf"),
      });
    case "bone":
      // Drier and chalkier than skin, and no sheen — bone is not wet.
      return new THREE.MeshPhysicalMaterial({
        ...common,
        roughness: 0.45,
        clearcoat: 0.1,
        clearcoatRoughness: 0.6,
      });
    case "membrane":
      // The tympanic membrane is the glossiest thing in the middle ear and the
      // structure a reader is most often looking for. Let it catch the light.
      return new THREE.MeshPhysicalMaterial({
        ...common,
        roughness: 0.25,
        clearcoat: 0.6,
        clearcoatRoughness: 0.2,
      });
    case "wet":
      return new THREE.MeshPhysicalMaterial({
        ...common,
        roughness: 0.34,
        clearcoat: 0.6,
        clearcoatRoughness: 0.22,
      });
  }
}

/** Which base colour a structure gets, from its id, via the colour key. Purely cosmetic. */
export function baseColorFor(structureId: string): string {
  return PART_KEY.find((entry) => entry.matches.test(structureId))?.color ?? ATLAS_COLORS.auricle;
}

/** Side from a structure id, using the `ear-l-` / `ear-r-` / `bone-l-` convention. */
