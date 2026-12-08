"use client";

import {
  Suspense,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type RefObject,
} from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { OrbitControls } from "@react-three/drei";
import * as THREE from "three";

import { EffectComposer, N8AO } from "@react-three/postprocessing";

import {
  CAMERA,
  CAMERA_FLIGHT,
  CLIPPED_LAYERS,
  CUTAWAY_DEPTH_MM,
  CUTAWAY_LAYERS,
  ENTRY_LAYERS,
  LIGHTING,
  SCENERY_LAYERS,
  VIEWER_LIGHTS,
  WHEEL_ZOOM_RATE,
  ZOOM,
  ZOOM_BUTTON_FACTOR,
  Z_UP_TO_Y_UP_X_ROTATION,
  cameraTargetsFor,
  type CameraTargets,
} from "@/lib/atlas";
import { useTheme } from "@/components/ThemeProvider";
import { useZoomModifier } from "@/lib/useZoomModifier";
import type { LayerName, Side, Structure, StructureMapping } from "@/lib/types";
import { AtlasKey } from "./AtlasKey";
import { AtlasLayer, type HighlightRole, preloadCutawayLayers } from "./AtlasLayer";
import { StructurePanel, type CaseContext } from "./StructurePanel";
import styles from "./AtlasViewer.module.css";

/**
 * The ear explorer. One WebGL context for the whole app — the evidence panel is SVG
 * and sits beside this rather than replacing it (docs/ARCHITECTURE.md, "One WebGL
 * context"), which is what lets a highlight react live to what the reader inspects.
 *
 * The cutaway is a Three.js clipping plane applied to the head shell and temporal
 * bone only. It is a rendering effect, not pre-cut geometry, so it stays inside the
 * precompute rule and it can animate and reverse.
 *
 * Layout is driven by container queries, not viewport ones. The same viewer is
 * embedded in a full-width atlas page and in one narrow column of the case
 * workspace, so what it can afford to show depends on the width it was handed,
 * which a media query cannot see.
 */

/** The slice of OrbitControls the camera code touches. */
type OrbitLike = { target: THREE.Vector3; update: () => void };

interface Props {
  structures: Structure[];
  /** Structures this case implicates, with the role that drives highlight colour. */
  mappings?: StructureMapping[];
  /** Live ear focus coming from the evidence panel, if the reader is inspecting one. */
  inspectedSide?: Side | null;
  /** On a case page: the findings behind the mappings, so the part panel can say what
   *  the record shows. Absent on the atlas page, where no patient is open. */
  caseContext?: CaseContext;
}

export function AtlasViewer({
  structures,
  mappings = [],
  inspectedSide = null,
  caseContext,
}: Props) {
  const [side, setSide] = useState<Side | null>(null);
  const [cutaway, setCutaway] = useState(false);
  const [hovered, setHovered] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [skinGhosted, setSkinGhosted] = useState(false);
  // The petrous bone encloses everything the cutaway exists to show, so it
  // opens ghosted. Solid bone is available, but it is the answer to "where does
  // this sit", not the default view.
  const [boneGhosted, setBoneGhosted] = useState(true);
  // Bumped by the reset button. The camera rig only re-frames when this or the
  // view changes, so nothing else can pull the camera back from where the
  // reader put it.
  const [resetToken, setResetToken] = useState(0);
  const zoomHeld = useZoomModifier();
  // Written by the zoom buttons, drained inside the canvas on the next frame.
  const zoomCommand = useRef<number | null>(null);
  // Layers the reader has explicitly switched off. Absent from the set means
  // visible, so a newly-fetched cutaway layer arrives on rather than off.
  const [hiddenLayers, setHiddenLayers] = useState<Set<LayerName>>(new Set());
  const { theme } = useTheme();

  const toggleLayer = useCallback((layer: LayerName) => {
    setHiddenLayers((current) => {
      const next = new Set(current);
      if (next.has(layer)) next.delete(layer);
      else next.add(layer);
      return next;
    });
  }, []);

  const structureMap = useMemo(
    () => new Map(structures.map((s) => [s.structure_id, s])),
    [structures],
  );

  const activeLayers: LayerName[] = cutaway ? CUTAWAY_LAYERS : ENTRY_LAYERS;
  const zoomLimits = cutaway ? ZOOM.cutaway : ZOOM.head;

  // Only the two enclosure layers can be ghosted; the ear layers are the
  // subject and are always solid.
  const ghostedLayers = useMemo(() => {
    const set = new Set<LayerName>();
    if (skinGhosted) set.add("head-shell");
    if (cutaway && boneGhosted) set.add("temporal-bone");
    return set;
  }, [skinGhosted, cutaway, boneGhosted]);

  const highlights = useMemo(() => {
    const map = new Map<string, HighlightRole>();
    for (const mapping of mappings) {
      // A structure implicated as primary by one rule and secondary by another is
      // shown as primary; the finding list carries the full picture.
      if (mapping.role === "primary" || !map.has(mapping.structure_id)) {
        map.set(mapping.structure_id, mapping.role);
      }
    }
    if (hovered) map.set(hovered, "hover");
    if (selected) map.set(selected, "selected");
    return map;
  }, [mappings, hovered, selected]);

  const enterCutaway = useCallback((nextSide: Side) => {
    preloadCutawayLayers();
    setSide(nextSide);
    setCutaway(true);
    // What was under the pointer belongs to the view being left behind.
    setHovered(null);
    setSelected(null);
  }, []);

  const exitCutaway = useCallback(() => {
    setCutaway(false);
    setHovered(null);
    setSelected(null);
  }, []);

  // The evidence panel driving the ear focus should also drive the camera, but only
  // once the reader has already opened a cutaway. Yanking the view on hover would be
  // hostile.
  useEffect(() => {
    if (cutaway && inspectedSide) setSide(inspectedSide);
  }, [cutaway, inspectedSide]);

  const selectedStructure = selected ? structureMap.get(selected) : undefined;
  const hoveredStructure = hovered ? structureMap.get(hovered) : undefined;
  const selectedMappings = selected
    ? mappings.filter((m) => m.structure_id === selected)
    : [];

  return (
    <div className={styles.viewer} data-detail={selectedStructure ? "" : undefined}>
      <div className={styles.frame}>
        <div
          className={styles.stage}
          // A pointer that leaves the canvas without crossing a mesh never fires
          // pointerout, which used to strand the last label on screen.
          onPointerLeave={() => setHovered(null)}
        >
          <Canvas
            className={styles.canvas}
            // 1.75 rather than 2: the ambient-occlusion pass is a second full-screen
            // read, and the detail it adds is worth more than the extra pixels.
            dpr={[1, 1.75]}
            gl={{
              // Clipping for the cutaway. The logarithmic depth buffer that used to
              // sit here was dropped: it does not compose with the depth-sampling
              // AO pass below, and the per-view near/far presets already cover the
              // precision it was there for (cutaway is near 0.4 / far 2000, a ratio
              // of 5000, comfortably inside 24-bit depth). Verify on the stapes
              // specifically if you change either.
              localClippingEnabled: true,
              antialias: true,
              // Transparent, so the CSS `.stage` gradient under the canvas is the
              // background and follows the theme without a uniform update.
              alpha: true,
            }}
            onCreated={({ gl }) => {
              gl.toneMapping = THREE.ACESFilmicToneMapping;
              gl.toneMappingExposure = 1;
            }}
            camera={{
              fov: CAMERA.head.fov,
              near: CAMERA.head.near,
              far: CAMERA.head.far,
              position: [CAMERA.head.distance, 0, CAMERA.head.distance * 0.3],
            }}
          >
            <ViewerLights theme={theme} />

            <Suspense fallback={null}>
              <Scene
                layers={activeLayers}
                highlights={highlights}
                cutaway={cutaway}
                side={side}
                ghostedLayers={ghostedLayers}
                hiddenLayers={hiddenLayers}
                onHover={setHovered}
                onPick={setSelected}
              />
            </Suspense>

            <CameraRig cutaway={cutaway} side={side} resetToken={resetToken} />
            <ViewerZoom limits={zoomLimits} command={zoomCommand} />

            <OrbitControls
              makeDefault
              enablePan
              minDistance={zoomLimits.min}
              maxDistance={zoomLimits.max}
              // enableDamping is what actually turns dampingFactor on. Without it
              // the factor was inert and every orbit and zoom landed in one step,
              // which is what made the view feel like it snapped rather than moved.
              enableDamping
              dampingFactor={0.08}
              rotateSpeed={0.55}
              // The wheel belongs to ViewerZoom, which reads the modifier off the
              // event itself rather than off tracked keyboard state. OrbitControls
              // calls preventDefault() on every wheel event it handles, so leaving
              // this on would trap the page scroll the moment the tracked state
              // and the real one disagreed.
              enableZoom={false}
            />

            {/* Ambient occlusion is what gives the concha, the scapha and the
                ossicle joints their depth. Without it a pale palette on a pale
                stage flattens out completely.

                aoRadius is in world units, and the two views are two orders of
                magnitude apart — a radius that shades the concha on a 200 mm head
                would swallow a 3 mm stapes whole. So it follows the view. */}
            <EffectComposer enableNormalPass multisampling={4}>
              <N8AO
                aoRadius={cutaway ? 2.5 : 22}
                distanceFalloff={0.8}
                intensity={3}
              />
            </EffectComposer>
          </Canvas>

          <div className={`panel ${styles.controls}`}>
            {!cutaway ? (
              <>
                <span className={styles.prompt}>Open a cutaway</span>
                <button type="button" onClick={() => enterCutaway("right")} data-side="right">
                  Right ear
                </button>
                <button type="button" onClick={() => enterCutaway("left")} data-side="left">
                  Left ear
                </button>
              </>
            ) : (
              <>
                <button type="button" onClick={exitCutaway}>
                  Close head
                </button>
                <div className={styles.sideToggle}>
                  {(["right", "left"] as Side[]).map((s) => (
                    <button
                      key={s}
                      type="button"
                      data-side={s}
                      data-active={side === s || undefined}
                      onClick={() => setSide(s)}
                    >
                      {s === "right" ? "R" : "L"}
                    </button>
                  ))}
                </div>
              </>
            )}
            {/* Each view has exactly one enclosure worth seeing through: the skin at
                the head view, the petrous bone once you are inside it. */}
            {cutaway ? (
              <button
                type="button"
                className={styles.ghostToggle}
                data-active={boneGhosted || undefined}
                aria-pressed={boneGhosted}
                onClick={() => setBoneGhosted((on) => !on)}
              >
                Ghost bone
              </button>
            ) : (
              <button
                type="button"
                className={styles.ghostToggle}
                data-active={skinGhosted || undefined}
                aria-pressed={skinGhosted}
                onClick={() => setSkinGhosted((on) => !on)}
              >
                Ghost skin
              </button>
            )}
          </div>

          {/* Zoom without a keyboard. Ctrl + wheel and trackpad pinch both work,
              but neither is discoverable and neither exists on a touch device. */}
          <div className={`panel ${styles.zoomBar}`}>
            <button
              type="button"
              aria-label="Zoom in"
              onClick={() => {
                zoomCommand.current = 1 / ZOOM_BUTTON_FACTOR;
              }}
            >
              +
            </button>
            <button
              type="button"
              aria-label="Zoom out"
              onClick={() => {
                zoomCommand.current = ZOOM_BUTTON_FACTOR;
              }}
            >
              −
            </button>
            <button
              type="button"
              className={styles.resetView}
              onClick={() => setResetToken((n) => n + 1)}
            >
              Reset
            </button>
          </div>

          <div className={`panel ${styles.layerPanel}`}>
            <span className={styles.layerPanelHeading}>Layers</span>
            {activeLayers.map((layer) => {
              const shown = !hiddenLayers.has(layer);
              return (
                <button
                  key={layer}
                  type="button"
                  className={styles.layerToggle}
                  data-on={shown || undefined}
                  aria-pressed={shown}
                  onClick={() => toggleLayer(layer)}
                >
                  <span aria-hidden className={styles.layerDot} />
                  {layer}
                </button>
              );
            })}
          </div>

          <p className={`ident ${styles.navHint}`} data-zooming={zoomHeld || undefined}>
            Drag to rotate · Ctrl + scroll to zoom
          </p>

          {hoveredStructure && hovered !== selected && (
            <div className={`panel ${styles.hoverLabel}`}>{hoveredStructure.name}</div>
          )}
        </div>

        {/* Detail is a sibling of the stage, never an overlay on it. At the widths
            the atlas page gives the viewer it docks into a rail beside the model;
            in the case workspace's narrow column it drops underneath. Either way
            reading about a structure no longer means covering it up. */}
        {selectedStructure && (
          <div className={styles.detail}>
            <StructurePanel
              structure={selectedStructure}
              parent={
                selectedStructure.parent_structure_id
                  ? structureMap.get(selectedStructure.parent_structure_id)
                  : undefined
              }
              mappings={selectedMappings}
              caseContext={caseContext}
              onClose={() => setSelected(null)}
            />
          </div>
        )}
      </div>

      <AtlasKey
        affected={mappings.some((m) => m.role === "primary")}
        possiblyAffected={mappings.some((m) => m.role === "secondary")}
      />
    </div>
  );
}

/**
 * Three-point rig in camera space, re-seated every frame so the anatomy is lit
 * from wherever the reader is standing. Ported from BrainTwin's AtlasCanvas;
 * the lights are directional rather than positional because EarTwin's camera
 * spans two orders of magnitude between the head view and the cutaway (see
 * VIEWER_LIGHTS in lib/atlas.ts).
 */
function ViewerLights({ theme }: { theme: "light" | "dark" }) {
  const preset = LIGHTING[theme];
  const lights = useRef<(THREE.DirectionalLight | null)[]>([]);
  const offset = useMemo(() => new THREE.Vector3(), []);

  useFrame(({ camera }) => {
    for (let i = 0; i < VIEWER_LIGHTS.length; i += 1) {
      const light = lights.current[i];
      if (!light) continue;
      const [x, y, z] = VIEWER_LIGHTS[i].offset;
      // Rotate the camera-space offset into world space, then place the light
      // along it. A directional light only reads the direction from its
      // position to its target, so the magnitude here is arbitrary.
      offset.set(x, y, z).applyQuaternion(camera.quaternion).multiplyScalar(1000);
      light.position.copy(camera.position).add(offset);
      light.target.position.copy(camera.position);
      light.target.updateMatrixWorld();
    }
  });

  return (
    <>
      <ambientLight intensity={preset.ambient} />
      <hemisphereLight
        intensity={preset.hemi.intensity}
        color={preset.hemi.color}
        groundColor={preset.hemi.ground}
      />
      {VIEWER_LIGHTS.map((light, index) => (
        <directionalLight
          key={light.role}
          ref={(instance) => {
            lights.current[index] = instance;
          }}
          color={light.color}
          intensity={preset[light.role]}
        />
      ))}
    </>
  );
}

function Scene({
  layers,
  highlights,
  cutaway,
  side,
  ghostedLayers,
  hiddenLayers,
  onHover,
  onPick,
}: {
  layers: LayerName[];
  highlights: Map<string, HighlightRole>;
  cutaway: boolean;
  side: Side | null;
  ghostedLayers: Set<LayerName>;
  hiddenLayers: Set<LayerName>;
  onHover: (id: string | null) => void;
  onPick: (id: string) => void;
}) {
  const clippingPlanes = useCutawayPlanes(cutaway, side);

  return (
    /* The atlas is stored Z-up; rotate once here for every layer at once. */
    <group rotation={[Z_UP_TO_Y_UP_X_ROTATION, 0, 0]}>
      {layers.map((layer) => (
        <AtlasLayer
          key={layer}
          layer={layer}
          highlights={highlights}
          focusSide={cutaway ? side : null}
          ghosted={ghostedLayers.has(layer)}
          visible={!hiddenLayers.has(layer)}
          pickable={!SCENERY_LAYERS.includes(layer)}
          clippingPlanes={
            CLIPPED_LAYERS.includes(layer) ? clippingPlanes : undefined
          }
          onHover={onHover}
          onPick={onPick}
        />
      ))}
    </group>
  );
}

/** Stable identity for "no planes", so the picking effect is not torn down every render. */
const NO_PLANES: THREE.Plane[] = [];

/**
 * One plane, normal pointing along X toward the chosen ear, animated open. Because it
 * is applied only to the shell and the bone, opening it reveals the ear layers rather
 * than slicing them.
 */
function useCutawayPlanes(cutaway: boolean, side: Side | null): THREE.Plane[] {
  const planes = useMemo(() => [new THREE.Plane(new THREE.Vector3(-1, 0, 0), 0)], []);
  const progress = useRef(0);

  useFrame((_, delta) => {
    const target = cutaway && side ? 1 : 0;
    progress.current = THREE.MathUtils.damp(progress.current, target, 4, delta);

    // +X is the subject's right in the stored frame (manifest.frame.axes). Cutting
    // toward the chosen ear means the normal flips with the side.
    const towardRight = side !== "left";
    const normalX = towardRight ? -1 : 1;
    // Open from outside the head in to just lateral of the tympanic membrane.
    const constant = THREE.MathUtils.lerp(140, CUTAWAY_DEPTH_MM, progress.current);

    planes[0].normal.set(normalX, 0, 0);
    planes[0].constant = constant;
  });

  return cutaway || progress.current > 0.001 ? planes : NO_PLANES;
}

/**
 * Frames the head on entry, flies to the temporal bone when a cutaway opens —
 * and then lets go.
 *
 * The letting go is the point. This used to lerp toward its preset on every
 * frame for the whole life of the component, which meant an orbit was undone as
 * fast as it was made: the model appeared to snap back to its default the
 * instant the reader stopped dragging. A flight now starts only when the view
 * changes or the reader asks for a reset, and ends on arrival, after which
 * OrbitControls owns the camera outright.
 */
function CameraRig({
  cutaway,
  side,
  resetToken,
}: {
  cutaway: boolean;
  side: Side | null;
  resetToken: number;
}) {
  const { camera, controls } = useThree();
  const flight = useRef<CameraTargets | null>(null);

  useEffect(() => {
    const perspective = camera as THREE.PerspectiveCamera;
    const preset = cutaway ? CAMERA.cutaway : CAMERA.head;
    perspective.near = preset.near;
    perspective.far = preset.far;
    perspective.fov = preset.fov;
    perspective.updateProjectionMatrix();
  }, [camera, cutaway]);

  useEffect(() => {
    flight.current = cameraTargetsFor(cutaway, side);
  }, [cutaway, side, resetToken]);

  useFrame((_, delta) => {
    const destination = flight.current;
    if (!destination) return;

    const orbit = controls as OrbitLike | null;
    const step = 1 - Math.exp(-CAMERA_FLIGHT.rate * delta);
    camera.position.lerp(destination.position, step);
    orbit?.target.lerp(destination.lookAt, step);

    const preset = cutaway ? CAMERA.cutaway : CAMERA.head;
    const arrived =
      camera.position.distanceTo(destination.position) <
      preset.distance * CAMERA_FLIGHT.arrivalFraction;
    if (arrived) {
      camera.position.copy(destination.position);
      orbit?.target.copy(destination.lookAt);
      flight.current = null;
    }
    orbit?.update();
  });

  return null;
}

const dollyOffset = new THREE.Vector3();
const worldOrigin = new THREE.Vector3();

/** Move the camera along its own view ray, clamped to the current view's limits. */
function dolly(
  camera: THREE.Camera,
  orbit: OrbitLike | null,
  factor: number,
  limits: { min: number; max: number },
) {
  const target = orbit?.target ?? worldOrigin;
  dollyOffset.copy(camera.position).sub(target);
  const distance = THREE.MathUtils.clamp(
    dollyOffset.length() * factor,
    limits.min,
    limits.max,
  );
  camera.position.copy(target).add(dollyOffset.setLength(distance));
  orbit?.update();
}

/**
 * Zoom, owned here rather than by OrbitControls.
 *
 * The viewer is embedded in a scrolling document, so an unmodified wheel has to
 * reach the page — on a case page the viewer sits at the top and swallowing the
 * wheel strands the reader before the audiogram. OrbitControls calls
 * preventDefault() on every wheel event it handles, and toggling its
 * `enableZoom` from tracked keyboard state left a window where the two
 * disagreed. Reading `ctrlKey` off the wheel event itself cannot disagree with
 * anything, and it picks up trackpad pinch (which arrives as a ctrl-wheel) for
 * free.
 */
function ViewerZoom({
  limits,
  command,
}: {
  limits: { min: number; max: number };
  command: RefObject<number | null>;
}) {
  const { camera, controls, gl } = useThree();
  // Read through a ref so switching views does not re-attach the listener.
  const limitsRef = useRef(limits);
  limitsRef.current = limits;

  useEffect(() => {
    const element = gl.domElement;
    const onWheel = (event: WheelEvent) => {
      if (!event.ctrlKey && !event.metaKey) return;
      // Ours now: this also stops the browser's own ctrl+wheel page zoom.
      event.preventDefault();
      dolly(
        camera,
        controls as OrbitLike | null,
        Math.exp(event.deltaY * WHEEL_ZOOM_RATE),
        limitsRef.current,
      );
    };

    element.addEventListener("wheel", onWheel, { passive: false });
    return () => element.removeEventListener("wheel", onWheel);
  }, [camera, controls, gl]);

  useFrame(() => {
    if (command.current === null) return;
    dolly(camera, controls as OrbitLike | null, command.current, limitsRef.current);
    command.current = null;
  });

  return null;
}
