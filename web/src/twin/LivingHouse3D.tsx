import { Suspense, useEffect, useMemo } from "react";
import { Canvas, useThree } from "@react-three/fiber";
import { Environment, OrbitControls } from "@react-three/drei";
import type { ThreeEvent } from "@react-three/fiber";
import { poseFor, FOV_DEGREES, houseBounds, type CameraView, type Footprint } from "./cameraViews";
import { Object3D, PerspectiveCamera } from "three";
import { LivingFurniture3D, TextureBoundary } from "./LivingFurniture3D";
import { LIVING_FLOOR_URLS, tiledMaps, usePbrMaps } from "./materials";
import { DEFAULT_SIMULATED_HOUR, environmentAt } from "./environment";
import { type FloorView, floorsShown, roomVisibleInView } from "./housePreview";
import { LIVING_HOME, type HouseConfig } from "./houseModel";
import { LIVING_CAMERA_PRESETS, type LivingCameraId } from "./livingCamera";
import type { RoomPose } from "./livingRoomCamera";
import { ContactDecals3D } from "./LivingDecals3D";
import { blocksRoomView, hiddenByCutaway, SMALL_ROOM_SIDE, type PlanPoint, type RoomCutawayView } from "./livingCutaway";
import { mergeBoxes } from "./livingGeometryBuild";
import { QUALITY_PROFILES, type QualityLevel } from "./livingQuality";
import { LivingStats3D, statsRequested } from "./LivingStats3D";
import { glazingFrame } from "./livingWindow";
import { MATERIAL_SPECS } from "./livingMaterials";
import { MARKER_COLOUR, type SceneMarker } from "./livingMarkers";
import { exteriorBackdropTexture } from "./livingExterior";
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
const WINDOW_LIGHT_POSITION: [number, number, number] = [5.5, 1.9, -0.6];
const WINDOW_LIGHT_INTENSITY = 6;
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
}

/** One state marker per device. A click only reports the device id; the page decides what the click opens. */
function DeviceMarkers3D({ markers, onSelect }: { markers: readonly SceneMarker[]; onSelect: ((deviceId: string) => void) | undefined }) {
  return (
    <>
      {markers.map((marker) => {
        const clickable = onSelect !== undefined && marker.state !== "unregistered";
        return (
          <mesh
            key={marker.deviceId}
            position={marker.at}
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
    <mesh position={position} receiveShadow onClick={onClick}>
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
            <mesh position={position} receiveShadow onClick={onClick}>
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
          <mesh key={`${plate.id}-${index}`} position={position} receiveShadow onClick={onClick}>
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

/** Bright sky over a muted hedge, seen through the north glass wall. Unlit, so it stays bright at any time. */
function ExteriorBackdrop() {
  return (
    <mesh position={[LIVING_CENTRE[0], 3, -6]}>
      <planeGeometry args={[40, 8]} />
      <meshBasicMaterial map={exteriorBackdropTexture()} />
    </mesh>
  );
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
}: Omit<Props, "active"> & { house: HouseConfig }) {
  const environment = useMemo(() => environmentAt(simulatedHour), [simulatedHour]);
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

  return (
    <>
      <color attach="background" args={[environment.skyColor]} />
      <LivingEnvironment />
      <primitive object={sunTarget} />
      <hemisphereLight args={["#ffffff", NEUTRAL.wallGrey, environment.ambientIntensity * AMBIENT_SCALE]} />
      <directionalLight
        position={[LIVING_CENTRE[0] + 4, 9, LIVING_CENTRE[2] - 8]}
        target={sunTarget}
        intensity={environment.sunIntensity * 1.9}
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
      {/* Light that enters through the window and spreads into the room without casting shadows. */}
      <directionalLight position={[LIVING_CENTRE[0], 4, LIVING_CENTRE[2] - 6]} target={sunTarget} intensity={0.5} />
      {preset !== null && preset !== "overview" && <ExteriorBackdrop />}
      {preset !== null && profile.contactShadows && <ContactDecals3D footprint={LIVING_ROOM_FOOTPRINT} />}
      <LivingWindowFrame house={house} />
      {/* Daylight from the window: brightest next to the glass and falling off into the room. Not shadow-casting. */}
      <pointLight position={WINDOW_LIGHT_POSITION} intensity={WINDOW_LIGHT_INTENSITY} distance={12} decay={2} />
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
      <DeviceMarkers3D markers={(markers ?? []).filter((marker) => roomVisibleInView(house, marker.roomId, floorView))} onSelect={onSelectMarker} />
      <LivingFurniture3D house={house} floorIds={shown} inspectedRoomId={detailRoomId} quality={profile} curtainClosures={curtainClosures} />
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
      />
    </Canvas>
  );
}

