import { Fragment, Suspense, useEffect, useLayoutEffect, useMemo, useRef, type RefObject } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Environment, OrbitControls } from "@react-three/drei";
import type { ThreeEvent } from "@react-three/fiber";
import { poseFor, FOV_DEGREES, houseBounds, type CameraView, type Footprint } from "./cameraViews";
import { Color, DirectionalLight, HemisphereLight, MeshBasicMaterial, Object3D, PerspectiveCamera, PointLight, SpotLight, type Scene as ThreeScene } from "three";
import { CurtainPresentationContext, LivingFurniture3D, TextureBoundary } from "./LivingFurniture3D";
import { prefersReducedMotion } from "./livingCurtainMotion";
import { curtainWindowsOf, daylightOpenings, DAYLIGHT_SOURCE_ANGLE, DAYLIGHT_SOURCE_DECAY, diffuseIntensity, diffuseSourcesOf, openingIntensity, type DaylightOpening, type DiffuseSource } from "./livingDaylight";
import { floorPrimitives } from "./livingFurnishing";
import { LIVING_FLOOR_URLS, tiledMaps, usePbrMaps } from "./materials";
import { DEFAULT_SIMULATED_HOUR, SUN_DISTANCE, approachHour, environmentAt, hoursSettled, type Environment as EnvironmentModel } from "./environment";
import { type FloorView, floorsShown, roomVisibleInView } from "./housePreview";
import { LIVING_HOME, type HouseConfig } from "./houseModel";
import { LIVING_CAMERA_PRESETS, type LivingCameraId } from "./livingCamera";
import type { RoomPose } from "./livingRoomCamera";
import { ContactDecals3D } from "./LivingDecals3D";
import { blocksRoomView, hiddenByCutaway, SMALL_ROOM_SIDE, type PlanPoint, type RoomCutawayView } from "./livingCutaway";
import { mergeBoxes } from "./livingGeometryBuild";
import { QUALITY_PROFILES, type QualityLevel } from "./livingQuality";
import { LIGHT_BUDGET, budgetedFixtures, type FixtureLighting } from "./livingLights";
import { LivingAppliances3D } from "./LivingAppliances3D";
import type { ApplianceState } from "./livingAppliances";
import { LIGHT_SHADOW_MAP_SIZE, LivingLights3D } from "./LivingLights3D";
import { LivingStats3D, statsRequested } from "./LivingStats3D";
import { glazingFrame } from "./livingWindow";
import { MATERIAL_SPECS } from "./livingMaterials";
import { MARKER_COLOUR, markerScenePosition, type SceneMarker } from "./livingMarkers";
import { EXTERIOR_LAYERS, exteriorTexture } from "./livingExterior";
import {
  FLOOR_THICKNESS,
  floorPlates,
  stairSteps,
  wallPieces,
  WALL_HEIGHT,
  type WallPiece,
} from "./livingGeometry";
import { WALL_THICKNESS } from "./layout";
import {
  NEUTRAL,
  DOOR_COLOR,
  FINISH_COLOR,
  GLASS_COLOR,
  GROUND_COLOR,
  RAILING_COLOR,
  SELECTED_COLOR,
  SELECTED_EMISSIVE,
  STAIR_COLOR,
  WALL_COLOR,
} from "./livingPalette";

const HOUSE = LIVING_HOME;
const GROUND_FLOOR_ID = "living-ground";
const LIVING_ROOM_ID = "lh-living";

/** Metres covered by one repeat of the wood-plank texture (the planks are about 0.2 m wide). */
const FLOOR_TILE_METRES = 2.4;
/** Living room centre, the point the daylight and the shadows are aimed at. */
const LIVING_CENTRE: readonly [number, number, number] = [5.5, 0, 2.5];
/** Living room footprint [x, z, width, depth], used for wall-base shading. */
const LIVING_ROOM_FOOTPRINT: readonly [number, number, number, number] = [3, 0, 5, 5];
/** Window light sits just outside the north glass wall and falls into the room. */
/** Hemisphere ambient share. Lower than before, so the far side of the room falls off from the window. */
const AMBIENT_SCALE = 0.38;
/** Tone-mapping exposure. Slightly under 1 keeps the walls grey rather than white. */
const EXPOSURE = 0.95;

/** Upper-floor walls are cut to this height in the overview so the lower floor stays readable. */
const CUT_HEIGHT = 1.0;

/** Heights of the upper floor's top surface and the house's outer box, used to fit the camera. */
function topOf(house: HouseConfig): number {
  const highest = Math.max(...house.floors.map((floor) => floor.elevation));
  return highest + WALL_HEIGHT;
}

interface Props {
  floorView: FloorView;
  selectedRoomId: string | null;
  onSelectRoom: (roomId: string | null) => void;
  view: CameraView;
  viewToken: number;
  active: boolean;
    /** Inspection or reference preset from livingCamera.ts. Null means the normal orbit and house views. */
  preset: LivingCameraId | null;
  /** Eye-level pose of one interior room, from livingRoomCamera.ts. Used only when no preset is set. */
  roomPose: RoomPose | null;
  /** The room being inspected, or null. Its furniture is drawn in detail. */
  inspectedRoomId: string | null;
  /** Rendering quality preset, already resolved from the user's choice (livingQuality.ts). */
  quality: QualityLevel;
  /** Hides walls near the inspection camera while a room is inspected. The walls stay in the model. */
  cutaway: boolean;
  /** State markers of registered device, one per binding. Empty when Living Home is only a preview. */
  markers?: readonly SceneMarker[];
  onSelectMarker?: (deviceId: string) => void;
  /** Confirmed closure of each curtain panel, keyed by panel id. Empty keeps the architectural default. */
  curtainClosures?: ReadonlyMap<string, number>;
  /** Simulated clock hour from the time control (environment.ts). Changes lighting only, never device state. */
  simulatedHour?: number;
  /** Registered lights with their confirmed state (livingLights.ts). Empty when the Living Home is only a preview. */
  lighting?: readonly FixtureLighting[];
  /** Television, ceiling fan and air conditioners with their confirmed state (livingAppliances.ts). */
  appliances?: readonly ApplianceState[];
  /** Shows the procedural exterior seen through the windows. Inspection only: hiding it changes no lighting or state. */
  exteriorVisible?: boolean;
}

/** One state marker per device. A click only reports the device id; the page decides what the click opens. */
function DeviceMarkers3D({ house, markers, onSelect }: { house: HouseConfig; markers: readonly SceneMarker[]; onSelect: ((deviceId: string) => void) | undefined }) {
  return (
    <>
      {markers.map((marker) => {
        const clickable = onSelect !== undefined && marker.state !== "unregistered";
        return (
          <mesh
            key={marker.deviceId}
            position={markerScenePosition(house, marker)}
            onClick={
              clickable
                ? (event: ThreeEvent<MouseEvent>) => {
                    event.stopPropagation();
                    onSelect(marker.deviceId);
                  }
                : undefined
            }
          >
            <sphereGeometry args={[0.1, 14, 10]} />
            <meshBasicMaterial color={MARKER_COLOUR[marker.state]} toneMapped={false} />
          </mesh>
        );
      })}
    </>
  );
}

function floorElevation(house: HouseConfig, floorId: string): number {
  return house.floors.find((floor) => floor.id === floorId)?.elevation ?? 0;
}

/** Floor elevation of the room whose footprint the camera is focusing on (room focus is by footprint). */
function elevationOfFootprint(house: HouseConfig, footprint: Footprint): number {
  const room = house.rooms.find((r) => r.footprint.every((value, i) => value === footprint[i]));
  return room === undefined ? 0 : floorElevation(house, room.floorId);
}

/** Wall height after the overview cut: upper walls stop at CUT_HEIGHT, and pieces above it disappear. */
function cutPiece(piece: WallPiece, floorView: FloorView, house: HouseConfig): { bottom: number; top: number } | null {
  const isUpper = piece.floorId === house.floors.find((f) => f.level === 1)?.id;
  if (floorView !== "overview" || !isUpper) return { bottom: piece.bottom, top: piece.top };
  if (piece.bottom >= CUT_HEIGHT) return null;
  return { bottom: piece.bottom, top: Math.min(piece.top, CUT_HEIGHT) };
}

type WallKind = WallPiece["kind"];
const WALL_KINDS: readonly WallKind[] = ["wall", "door", "railing", "glass"];

/** One wall piece as a box: centre and size in house coordinates, with the palette colour of its kind. */
interface WallBox {
  position: [number, number, number];
  size: [number, number, number];
  colour: string;
}

function wallBox(piece: WallPiece, elevation: number, cut: { bottom: number; top: number }): WallBox {
  const length = piece.to - piece.from;
  const height = cut.top - cut.bottom;
  const centre = (piece.from + piece.to) / 2;
  const y = elevation + (cut.bottom + cut.top) / 2;
  const thickness = piece.kind === "glass" ? 0.03 : piece.kind === "door" ? 0.04 : piece.kind === "railing" ? 0.05 : WALL_THICKNESS;
  const size: [number, number, number] = piece.along === "x" ? [length, height, thickness] : [thickness, height, length];
  const position: [number, number, number] = piece.along === "x" ? [centre, y, piece.line] : [piece.line, y, centre];
  return { position, size, colour: wallColour(piece.kind) };
}

function wallColour(kind: WallKind): string {
  if (kind === "glass") return GLASS_COLOR;
  if (kind === "door") return DOOR_COLOR;
  if (kind === "railing") return RAILING_COLOR;
  return WALL_COLOR;
}

/**
 * All wall pieces of one kind, merged into one mesh. Glass is transparent and casts no shadow. Merging keeps the
 * draw calls of the architecture to a few per floor, instead of one per wall piece.
 */
function WallBatch({ kind, boxes }: { kind: WallKind; boxes: readonly WallBox[] }) {
  const geometry = useMemo(() => (boxes.length === 0 ? null : mergeBoxes(boxes)), [boxes]);
  useEffect(() => () => geometry?.dispose(), [geometry]);
  if (geometry === null) return null;
  const glass = kind === "glass";
  return (
    <mesh geometry={geometry} castShadow={!glass} receiveShadow>
      <meshStandardMaterial vertexColors roughness={glass ? 0.2 : 0.9} transparent={glass} opacity={glass ? 0.35 : 1} depthWrite={!glass} />
    </mesh>
  );
}

/** A wood-floor plate with the plank texture, tiled to keep the boards at a real scale. */
function WoodFloorPlate({ position, size, color, emissive, onClick }: { position: [number, number, number]; size: [number, number, number]; color: string; emissive: string; onClick: (event: ThreeEvent<MouseEvent>) => void }) {
  const maps = usePbrMaps(LIVING_FLOOR_URLS);
  const tiled = useMemo(() => tiledMaps(maps, size[0] / FLOOR_TILE_METRES, size[2] / FLOOR_TILE_METRES), [maps, size]);
  return (
    <mesh position={position} castShadow receiveShadow onClick={onClick}>
      <boxGeometry args={size} />
      <meshStandardMaterial color={color} map={tiled.map} normalMap={tiled.normalMap} roughnessMap={tiled.roughnessMap} roughness={1} emissive={emissive} />
    </mesh>
  );
}

function FloorLayer({
  house,
  floorId,
  floorView,
  selectedRoomId,
  onSelectRoom,
  cameraPlan,
  cutawayView,
}: {
  house: HouseConfig;
  floorId: string;
  floorView: FloorView;
  selectedRoomId: string | null;
  onSelectRoom: (roomId: string | null) => void;
  /** Inspection view of a small room, or null. Its walls that face the camera are not drawn. */
  cutawayView: RoomCutawayView | null;
  /** Plan position of the inspection camera, or null. Walls within the cutaway radius of it are not drawn. */
  cameraPlan: PlanPoint | null;
}) {
  const elevation = floorElevation(house, floorId);
  const plates = useMemo(() => floorPlates(house, floorId), [house, floorId]);
  const walls = useMemo(() => wallPieces(house, floorId), [house, floorId]);
  const wallBoxes = useMemo(() => {
    const byKind = new Map<WallKind, WallBox[]>();
    for (const piece of walls) {
      if (hiddenByCutaway(piece, cameraPlan) || (cutawayView !== null && blocksRoomView(piece, cutawayView))) continue;
      const cut = cutPiece(piece, floorView, house);
      if (cut === null) continue;
      byKind.set(piece.kind, [...(byKind.get(piece.kind) ?? []), wallBox(piece, elevation, cut)]);
    }
    return byKind;
  }, [walls, cameraPlan, cutawayView, floorView, house, elevation]);

  return (
    <group>
      {plates.map((plate, index) => {
        const [x, z, w, d] = plate.footprint;
        const isRoom = house.rooms.some((room) => room.id === plate.id);
        const selected = isRoom && plate.id === selectedRoomId;
        const onClick = (event: ThreeEvent<MouseEvent>) => {
          if (!isRoom) return;
          event.stopPropagation();
          onSelectRoom(selected ? null : plate.id);
        };
        const color = selected ? SELECTED_COLOR : isRoom ? FINISH_COLOR[plate.finish] : STAIR_COLOR;
        const position: [number, number, number] = [x + w / 2, elevation - FLOOR_THICKNESS / 2, z + d / 2];
        const size: [number, number, number] = [w, FLOOR_THICKNESS, d];
        const emissive = selected ? SELECTED_EMISSIVE : "#000000";
        if (isRoom && plate.finish === "wood") {
          const flat = (
            <mesh position={position} castShadow receiveShadow onClick={onClick}>
              <boxGeometry args={size} />
              <meshStandardMaterial color={color} roughness={0.7} emissive={emissive} />
            </mesh>
          );
          return (
            <TextureBoundary key={`${plate.id}-${index}`} fallback={flat}>
              <Suspense fallback={flat}>
                <WoodFloorPlate position={position} size={size} color={color} emissive={emissive} onClick={onClick} />
              </Suspense>
            </TextureBoundary>
          );
        }
        return (
          <mesh key={`${plate.id}-${index}`} position={position} castShadow receiveShadow onClick={onClick}>
            <boxGeometry args={size} />
            <meshStandardMaterial color={color} roughness={0.7} emissive={emissive} />
          </mesh>
        );
      })}
      {WALL_KINDS.map((kind) => (
        <WallBatch key={kind} kind={kind} boxes={wallBoxes.get(kind) ?? []} />
      ))}
    </group>
  );
}

/** Pearl-white ceiling of the living room, seen from below. */
function LivingRoomCeiling({ house }: { house: HouseConfig }) {
  const room = house.rooms.find((r) => r.id === "lh-living");
  if (room === undefined) return null;
  const [x, z, w, d] = room.footprint;
  const y = floorElevation(house, room.floorId) + WALL_HEIGHT;
  return (
    <mesh position={[x + w / 2, y, z + d / 2]} rotation={[Math.PI / 2, 0, 0]}>
      <planeGeometry args={[w, d]} />
      <meshStandardMaterial color={NEUTRAL.ceilingWhite} roughness={0.9} />
    </mesh>
  );
}

/**
 * Exterior seen through the north glass wall: a far layer (sky and distant buildings) and a near garden band, on two
 * depths so the view shifts when the camera moves. Unlit, so the tint from the shared environment model sets the
 * brightness. The materials are registered in `materials` so the day/night rig can update their colour.
 */
function ExteriorBackdrop({ materials }: { materials: RefObject<MeshBasicMaterial[]> }) {
  return (
    <>
      {EXTERIOR_LAYERS.map((layer, index) => (
        <mesh key={layer.id} position={[LIVING_CENTRE[0], layer.y, layer.z]}>
          <planeGeometry args={[layer.width, layer.height]} />
          <meshBasicMaterial
            ref={(material) => {
              if (material === null || materials.current === null) return;
              materials.current[index] = material;
            }}
            map={exteriorTexture(layer.id)}
            transparent={layer.transparent}
            depthWrite={!layer.transparent}
          />
        </mesh>
      ))}
    </>
  );
}

/** Light and environment objects the day/night rig updates. Each ref is filled by its JSX element. */
interface LightingHandles {
  scene: ThreeScene;
  hemisphere: RefObject<HemisphereLight | null>;
  sun: RefObject<DirectionalLight | null>;
  sunTarget: Object3D;
  fill: RefObject<DirectionalLight | null>;
  exterior: RefObject<MeshBasicMaterial[]>;
  /** Sets every daylight opening from the shared daylight factor and the openness of its drawn curtain panels. */
  applyDaylight: (daylightFactor: number) => void;
}

/** Scale of the key sun light, kept from the approved scene. */
const SUN_SCALE = 1.9;
/** Sun-like key light placed at the sun direction from the house centre (environment.ts). */
function sunPosition(environment: EnvironmentModel): [number, number, number] {
  return [
    LIVING_CENTRE[0] + environment.sunDirection[0] * SUN_DISTANCE,
    environment.sunDirection[1] * SUN_DISTANCE,
    LIVING_CENTRE[2] + environment.sunDirection[2] * SUN_DISTANCE,
  ];
}

/** Writes one environment state into the lights, the image-based light, the background and the exterior. */
function applyEnvironment(environment: EnvironmentModel, handles: LightingHandles): void {
  const { scene, hemisphere, sun, fill, exterior, applyDaylight } = handles;
  if (hemisphere.current !== null) hemisphere.current.intensity = environment.ambientIntensity * AMBIENT_SCALE;
  if (hemisphere.current !== null) hemisphere.current.color.set(environment.ambientColor);
  if (sun.current !== null) {
    sun.current.intensity = environment.sunIntensity * SUN_SCALE;
    sun.current.color.set(environment.sunColor);
    sun.current.position.set(...sunPosition(environment));
  }
  if (fill.current !== null) fill.current.intensity = environment.fillIntensity;
  // Daylight sources are zero at night, so curtains add no light after dark; during the day each follows its curtains.
  applyDaylight(environment.windowLightFactor);
  scene.environmentIntensity = environment.environmentIntensity;
  if (scene.background instanceof Color) scene.background.set(environment.skyColor);
  for (const material of exterior.current ?? []) material.color.set(environment.exteriorTint);
}


/** Rate of the time transition: most of the change happens in about half a second. */
const CLOCK_EASE_RATE = 6;
/** Warm-up frames after the canvas mounts or is shown again: 20 frames, one every 200 ms, about 4 seconds. */
const WARMUP_FRAMES = 20;
const WARMUP_INTERVAL_MS = 200;

/**
 * The canvas draws on demand, but the living scene is built over several commits (textures, GLB assets, a quality
 * remount). In the probe (?stats=1) a frame requested by the commit could be lost, and the picture then stayed partial
 * until the next interaction: the fifth quality switch drew 2 of about 200 draw calls. The warm-up calls the renderer's
 * advance() directly, so it does not depend on the request loop. It reduces the problem but does not remove every
 * partial frame; see the limitations in the Phase 5A report.
 */
function RenderWarmup({ trigger }: { trigger: boolean }) {
  const advance = useThree((state) => state.advance);
  useEffect(() => {
    if (!trigger) return undefined;
    let remaining = WARMUP_FRAMES;
    const id = window.setInterval(() => {
      advance(performance.now());
      remaining -= 1;
      if (remaining <= 0) window.clearInterval(id);
    }, WARMUP_INTERVAL_MS);
    return () => window.clearInterval(id);
  }, [trigger, advance]);
  return null;
}

/**
 * Applies the shared environment model every frame. The displayed hour eases towards the requested hour along the
 * shorter way round the clock, and the canvas asks for another frame only while that is still moving. With reduced
 * motion the change is immediate. Changing the hour never touches device state.
 */
function DayNightRig({ hour, handles }: { hour: number; handles: LightingHandles }) {
  const invalidate = useThree((state) => state.invalidate);
  const displayed = useRef(hour);
  const reduced = useRef(prefersReducedMotion());
  const target = useRef(hour);
  target.current = hour;

  // Apply the requested state before the first frame, so the first picture already shows it.
  useLayoutEffect(() => {
    applyEnvironment(environmentAt(displayed.current), handles);
    // Mount-only: later hours are applied by the frame loop below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    invalidate();
  }, [hour, invalidate]);

  useFrame((_state, delta) => {
    if (reduced.current || hoursSettled(displayed.current, target.current)) {
      displayed.current = target.current;
    } else {
      displayed.current = approachHour(displayed.current, target.current, 1 - Math.exp(-delta * CLOCK_EASE_RATE));
    }
    applyEnvironment(environmentAt(displayed.current), handles);
    if (!hoursSettled(displayed.current, target.current)) invalidate();
  });
  return null;
}

/** Slim graphite frame over the living-room glass wall: head, sill, jambs and mullions. */
function LivingWindowFrame({ house }: { house: HouseConfig }) {
  const bars = useMemo(() => {
    const room = house.rooms.find((r) => r.id === "lh-living");
    if (room === undefined) return [];
    return wallPieces(house, room.floorId)
      .filter((piece) => piece.roomId === room.id && piece.kind === "glass")
      .flatMap((piece) =>
        glazingFrame({
          from: piece.from,
          to: piece.to,
          line: piece.line,
          bottom: piece.bottom,
          top: piece.top,
          along: piece.along,
          mullionSpacing: 1.4,
          barWidth: 0.05,
        }),
      );
  }, [house]);
  const elevation = floorElevation(house, "living-ground");
  const geometry = useMemo(
    () =>
      bars.length === 0
        ? null
        : mergeBoxes(bars.map((bar) => ({ position: [bar.centre[0], elevation + bar.centre[1], bar.centre[2]], size: bar.size, colour: NEUTRAL.graphite }))),
    [bars, elevation],
  );
  useEffect(() => () => geometry?.dispose(), [geometry]);
  if (geometry === null) return null;
  return (
    <mesh geometry={geometry} castShadow>
      <meshStandardMaterial vertexColors roughness={MATERIAL_SPECS.metal.roughness} metalness={MATERIAL_SPECS.metal.metalness} />
    </mesh>
  );
}

/**
 * Procedural reflection source built from a few planes, so glass and metal have something to reflect
 * without an external HDR file. It approximates a bright sky and a window; it is not measured lighting.
 */
function LivingEnvironment() {
  return (
    <Environment resolution={128}>
      <mesh scale={30}>
        <sphereGeometry args={[1, 32, 16]} />
        <meshBasicMaterial color={NEUTRAL.wallGrey} side={1} />
      </mesh>
      <mesh position={[5.5, 3, -4]}>
        <planeGeometry args={[10, 4]} />
        <meshBasicMaterial color="#ffffff" />
      </mesh>
    </Environment>
  );
}

/** Frames the camera on the house, or on a room focus, through the shared camera poses. */
function CameraRig({ house, view, viewToken, preset, roomPose }: { house: HouseConfig; view: CameraView; viewToken: number; preset: LivingCameraId | null; roomPose: RoomPose | null }) {
  const camera = useThree((state) => state.camera);
  const invalidate = useThree((state) => state.invalidate);
  const aspect = useThree((state) => state.size.width / Math.max(1, state.size.height));
  const controls = useThree((state) => state.controls) as unknown as { target: { set: (x: number, y: number, z: number) => void }; update: () => void } | null;
  const bounds = useMemo(() => houseBounds(house.rooms.map((room) => room.footprint)), [house]);
  const anchors = useMemo(() => {
    const top = topOf(house);
    return [
      [bounds.minX, top, bounds.minZ],
      [bounds.maxX, top, bounds.maxZ],
    ] as [number, number, number][];
  }, [bounds, house]);

  useEffect(() => {
    const livingPreset = preset === null ? null : LIVING_CAMERA_PRESETS[preset];
    const pose = livingPreset !== null ? livingPreset.pose : roomPose ?? poseFor(view, bounds, aspect, anchors);
    const lift = livingPreset === null && roomPose === null && view.kind === "room" ? elevationOfFootprint(house, view.footprint) : 0;
    const perspective = camera as PerspectiveCamera;
    perspective.fov = livingPreset !== null ? livingPreset.fov : roomPose?.fov ?? FOV_DEGREES;
    perspective.near = livingPreset !== null ? livingPreset.near : roomPose?.near ?? 0.1;
    perspective.far = livingPreset !== null ? livingPreset.far : roomPose?.far ?? 200;
    perspective.updateProjectionMatrix();
    const [px, py, pz] = pose.position;
    const [tx, ty, tz] = pose.target;
    camera.position.set(px, py + lift, pz);
    if (controls !== null) {
      controls.target.set(tx, ty + lift, tz);
      controls.update();
    } else {
      camera.lookAt(tx, ty + lift, tz);
    }
    // The canvas renders on demand, so a moved camera must ask for a frame.
    invalidate();
    // Only a new view request moves the camera; orbiting and zooming by the user stay as they are.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [viewToken, controls, preset, roomPose, invalidate]);

  return null;
}

function Scene({
  floorView,
  selectedRoomId,
  onSelectRoom,
  view,
  viewToken,
  preset,
  roomPose,
  house,
  inspectedRoomId,
  quality,
  cutaway,
  markers,
  onSelectMarker,
  curtainClosures,
  simulatedHour = DEFAULT_SIMULATED_HOUR,
  lighting,
  appliances,
  exteriorVisible = true,
  active,
}: Omit<Props, "active"> & { house: HouseConfig; active: boolean }) {
  const scene = useThree((state) => state.scene);
  const hemisphere = useRef<HemisphereLight>(null);
  const sun = useRef<DirectionalLight>(null);
  const fill = useRef<DirectionalLight>(null);
  // One daylight source per registered window, derived from the curtain specs of the house (livingDaylight.ts).
  const openings = useMemo(() => daylightOpenings(curtainWindowsOf(floorPrimitives(house, house.floors.map((floor) => floor.id)), house.rooms)), [house]);
  const daylightLights = useRef<(SpotLight | null)[]>([]);
  // Room-local diffuse daylight: one soft point light per room with windows (livingDaylight.ts).
  const diffuseSources = useMemo(() => diffuseSourcesOf(curtainWindowsOf(floorPrimitives(house, house.floors.map((floor) => floor.id)), house.rooms), house.rooms), [house]);
  const diffuseLights = useRef<(PointLight | null)[]>([]);
  // Each daylight spotlight is aimed at the centre of its room floor. The targets must be in the scene for the light to aim.
  const daylightTargets = useMemo(
    () =>
      openings.map((opening) => {
        const target = new Object3D();
        target.position.set(...opening.target);
        return target;
      }),
    [openings],
  );
  const exteriorMaterials = useRef<MeshBasicMaterial[]>([]);
  const profile = QUALITY_PROFILES[quality];
  // Every living-room camera preset except the overview looks into the living room, so that room is drawn in detail.
  const detailRoomId = inspectedRoomId ?? (preset !== null && preset !== "overview" ? LIVING_ROOM_ID : null);
  const shown = floorsShown(house, floorView);
  const steps = useMemo(() => stairSteps(house), [house]);
  const stairGeometry = useMemo(
    () =>
      steps.length === 0
        ? null
        : mergeBoxes(
            steps.map((step) => {
              const [x, z, w, d] = step.footprint;
              return { position: [x + w / 2, (step.bottom + step.top) / 2, z + d / 2], size: [w, step.top - step.bottom, d], colour: STAIR_COLOR };
            }),
          ),
    [steps],
  );
  useEffect(() => () => stairGeometry?.dispose(), [stairGeometry]);
  // The cutaway is aimed at the inspection camera only while a room is inspected; otherwise nothing is hidden.
  const cameraPlan = useMemo<PlanPoint | null>(
    () => (cutaway && roomPose !== null ? { x: roomPose.position[0], z: roomPose.position[2] } : null),
    [cutaway, roomPose],
  );
  // In a small room the far walls fill the eye-level frame, so the walls that face the camera are hidden as well.
  const cutawayView = useMemo<RoomCutawayView | null>(() => {
    if (!cutaway || roomPose === null || inspectedRoomId === null) return null;
    const room = house.rooms.find((candidate) => candidate.id === inspectedRoomId);
    if (room === undefined || Math.min(room.footprint[2], room.footprint[3]) > SMALL_ROOM_SIDE) return null;
    return {
      roomId: inspectedRoomId,
      camera: { x: roomPose.position[0], z: roomPose.position[2] },
      target: { x: roomPose.target[0], z: roomPose.target[2] },
    };
  }, [cutaway, roomPose, inspectedRoomId, house]);
  const bounds = useMemo(() => houseBounds(house.rooms.map((room) => room.footprint)), [house]);
  const groundCentre: [number, number] = [(bounds.minX + bounds.maxX) / 2, (bounds.minZ + bounds.maxZ) / 2];
  // Daylight comes through the north glass wall (low z), so the sun sits north-east and high, and its
  // shadows fall south-west into the room. The target is the room centre, not the origin.
  const sunTarget = useMemo(() => {
    const target = new Object3D();
    target.position.set(...LIVING_CENTRE);
    return target;
  }, []);

  // Lights, background and exterior colour are owned by DayNightRig, which applies the shared environment model.
  // The JSX deliberately sets no intensity or position: React would re-apply those on every render and undo the rig.
  // Curtain panels publish their drawn closure here. The window light reads it each frame, so light follows the fabric.
  const curtainPresentation = useMemo(() => new Map<string, number>(), []);
  // QA read-only view of the drawn closures (same pattern as window.__livingStats). It exposes no write path and
  // changes no state; it lets browser checks compare rendered curtain positions with the confirmed REST values.
  useEffect(() => {
    window.__livingCurtainDrawn = () => Object.fromEntries(curtainPresentation);
    return () => {
      delete window.__livingCurtainDrawn;
    };
  }, [curtainPresentation]);
  const lightingHandles: LightingHandles = {
    scene,
    hemisphere,
    sun,
    sunTarget,
    fill,
    exterior: exteriorMaterials,
    applyDaylight: (daylightFactor) => {
      openings.forEach((opening, index) => {
        const light = daylightLights.current[index];
        if (light) light.intensity = openingIntensity(opening, curtainPresentation, daylightFactor);
      });
      diffuseSources.forEach((source, index) => {
        const light = diffuseLights.current[index];
        if (light) light.intensity = diffuseIntensity(source, curtainPresentation, daylightFactor);
      });
    },
  };
  const initialSky = useMemo(() => environmentAt(simulatedHour).skyColor, []);
  // Fixtures are mounted per quality level (budgetedFixtures). Rooms on floors that are not on screen are hidden.
  const fixtures = useMemo(() => budgetedFixtures(lighting ?? [], quality), [lighting, quality]);
  const visibleRooms = useMemo(() => new Set(house.rooms.map((room) => room.id).filter((id) => roomVisibleInView(house, id, floorView))), [house, floorView]);
  const furnitureKey = `${shown.join(",")}|${detailRoomId ?? ""}|${quality}`;

  return (
    <>
      <color attach="background" args={[initialSky]} />
      <LivingEnvironment />
      <primitive object={sunTarget} />
      <DayNightRig hour={simulatedHour} handles={lightingHandles} />
      <RenderWarmup trigger={active} />
      <hemisphereLight ref={hemisphere} args={["#ffffff", NEUTRAL.wallGrey, 1]} />
      <directionalLight
        ref={sun}
        target={sunTarget}
        castShadow
        shadow-mapSize={[profile.shadowMapSize, profile.shadowMapSize]}
        shadow-camera-left={-9}
        shadow-camera-right={9}
        shadow-camera-top={9}
        shadow-camera-bottom={-9}
        shadow-camera-near={1}
        shadow-camera-far={30}
        shadow-bias={-0.0004}
        shadow-normalBias={0.02}
      />
      {/* Soft light that spreads into the room without casting shadows. Its strength follows the shared model (fillIntensity). */}
      <directionalLight ref={fill} position={[LIVING_CENTRE[0], 4, LIVING_CENTRE[2] - 6]} target={sunTarget} />
      <group visible={exteriorVisible}>
        <ExteriorBackdrop materials={exteriorMaterials} />
      </group>
      {preset !== null && profile.contactShadows && <ContactDecals3D footprint={LIVING_ROOM_FOOTPRINT} />}
      <LivingWindowFrame house={house} />
      {/* Daylight from each window: a spotlight aimed into its room. On Medium and High it casts shadows, so walls and
          floor slabs stop it; on Low it has no shadows and may reach through a wall (a documented Low limit). */}
      {openings.map((opening: DaylightOpening, index) => {
        const target = daylightTargets[index];
        if (target === undefined) return null;
        return (
          <Fragment key={opening.id}>
            <primitive object={target} />
            <spotLight
              ref={(light: SpotLight | null) => {
                daylightLights.current[index] = light;
              }}
              position={[...opening.position]}
              target={target}
              angle={DAYLIGHT_SOURCE_ANGLE}
              penumbra={0.5}
              distance={opening.reach}
              decay={DAYLIGHT_SOURCE_DECAY}
              castShadow={quality !== "low"}
              shadow-mapSize={[LIGHT_SHADOW_MAP_SIZE, LIGHT_SHADOW_MAP_SIZE]}
              shadow-bias={-0.0005}
              shadow-normalBias={0.02}
            />
          </Fragment>
        );
      })}
      {diffuseSources.map((source: DiffuseSource, index) => (
        <pointLight
          key={`diffuse-${source.roomId}`}
          ref={(light: PointLight | null) => {
            diffuseLights.current[index] = light;
          }}
          position={[...source.position]}
          distance={source.reach}
          decay={DAYLIGHT_SOURCE_DECAY}
        />
      ))}
      {statsRequested() && <LivingStats3D />}
      {shown.includes(GROUND_FLOOR_ID) && <LivingRoomCeiling house={house} />}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[groundCentre[0], -0.21, groundCentre[1]]} receiveShadow>
        <planeGeometry args={[60, 60]} />
        <meshStandardMaterial color={GROUND_COLOR} />
      </mesh>
      {house.floors
        .filter((floor) => shown.includes(floor.id))
        .map((floor) => (
          <FloorLayer
            key={floor.id}
            house={house}
            floorId={floor.id}
            floorView={floorView}
            selectedRoomId={selectedRoomId}
            onSelectRoom={onSelectRoom}
            cameraPlan={cameraPlan}
            cutawayView={cutawayView}
          />
        ))}
      {stairGeometry !== null && (
        <mesh geometry={stairGeometry} castShadow receiveShadow>
          <meshStandardMaterial vertexColors roughness={0.7} />
        </mesh>
      )}
      <DeviceMarkers3D house={house} markers={(markers ?? []).filter((marker) => roomVisibleInView(house, marker.roomId, floorView))} onSelect={onSelectMarker} />
      <CurtainPresentationContext.Provider value={curtainPresentation}>
        <LivingFurniture3D house={house} floorIds={shown} inspectedRoomId={detailRoomId} quality={profile} curtainClosures={curtainClosures} />
      </CurtainPresentationContext.Provider>
      <LivingAppliances3D house={house} appliances={appliances ?? []} visibleRooms={visibleRooms} />
      <LivingLights3D fixtures={fixtures} bounce={LIGHT_BUDGET[quality].accents} shadows={LIGHT_BUDGET[quality].downlightShadows} visibleRooms={visibleRooms} sceneKey={furnitureKey} />
      <CameraRig house={house} view={view} viewToken={viewToken} preset={preset} roomPose={roomPose} />
      <OrbitControls makeDefault enableDamping dampingFactor={0.12} minDistance={0.5} maxDistance={60} maxPolarAngle={Math.PI / 2 - 0.05} />
    </>
  );
}

/**
 * Three-dimensional view of the Living House. It draws the architecture, and one state marker per registered device
 * when the page supplies them. The markers only report clicks; no command is sent from this file.
 */
export function LivingHouse3D({
  floorView,
  selectedRoomId,
  onSelectRoom,
  view,
  viewToken,
  active,
  preset,
  roomPose,
  inspectedRoomId,
  quality,
  cutaway,
  markers,
  onSelectMarker,
  curtainClosures,
  simulatedHour,
  lighting,
  appliances,
  exteriorVisible,
}: Props) {
  const profile = QUALITY_PROFILES[quality];
  const initial = useMemo(() => {
    const pose = poseFor({ kind: "fit" }, houseBounds(HOUSE.rooms.map((room) => room.footprint)), 1.5, []);
    return pose.position;
  }, []);
  return (
    <Canvas
      key={quality}
      camera={{ position: initial, fov: FOV_DEGREES, near: 0.1, far: 200 }}
      frameloop={active ? "demand" : "never"}
      shadows
      dpr={[profile.devicePixelRatio[0], profile.devicePixelRatio[1]]}
      gl={{ antialias: profile.antialias, toneMappingExposure: EXPOSURE }}
      onPointerMissed={() => onSelectRoom(null)}
    >
      <Scene
        house={HOUSE}
        floorView={floorView}
        selectedRoomId={selectedRoomId}
        onSelectRoom={onSelectRoom}
        view={view}
        viewToken={viewToken}
        preset={preset}
        roomPose={roomPose}
        inspectedRoomId={inspectedRoomId}
        quality={quality}
        cutaway={cutaway}
        markers={markers}
        onSelectMarker={onSelectMarker}
        curtainClosures={curtainClosures}
        simulatedHour={simulatedHour}
        lighting={lighting}
        appliances={appliances}
        exteriorVisible={exteriorVisible}
        active={active}
      />
    </Canvas>
  );
}

declare global {
  interface Window {
    /** QA only: read-only snapshot of drawn curtain closures keyed by panel id (0 = open, 1 = closed). */
    __livingCurtainDrawn?: () => Record<string, number>;
  }
}
