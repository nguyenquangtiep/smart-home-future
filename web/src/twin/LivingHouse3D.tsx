import { useEffect, useMemo } from "react";
import { Canvas, useThree } from "@react-three/fiber";
import { OrbitControls } from "@react-three/drei";
import type { ThreeEvent } from "@react-three/fiber";
import { poseFor, FOV_DEGREES, houseBounds, type CameraView, type Footprint } from "./cameraViews";
import { DEFAULT_SIMULATED_HOUR, environmentAt } from "./environment";
import { type FloorView, floorsShown } from "./housePreview";
import { LIVING_HOME, type FloorFinish, type HouseConfig } from "./houseModel";
import {
  FLOOR_THICKNESS,
  floorPlates,
  stairSteps,
  wallPieces,
  WALL_HEIGHT,
  type WallPiece,
} from "./livingGeometry";
import { WALL_THICKNESS } from "./layout";

const HOUSE = LIVING_HOME;

/** Upper-floor walls are cut to this height in the overview so the lower floor stays readable. */
const CUT_HEIGHT = 1.0;
const PLATE_COLOR: Record<FloorFinish, string> = { wood: "#b98c5e", tile: "#dcd8cf", stone: "#a7ab9b" };
const SELECTED_COLOR = "#f59e0b";
const STAIR_COLOR = "#c9a77c";
const WALL_COLOR = "#f3eee6";
const GLASS_COLOR = "#cfeaf7";
const DOOR_COLOR = "#8b5e3c";
const RAILING_COLOR = "#9aa3ad";
const GROUND_COLOR = "#e6e0d4";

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

function WallMesh({ piece, elevation, cut }: { piece: WallPiece; elevation: number; cut: { bottom: number; top: number } }) {
  const length = piece.to - piece.from;
  const height = cut.top - cut.bottom;
  const centre = (piece.from + piece.to) / 2;
  const y = elevation + (cut.bottom + cut.top) / 2;
  const thickness = piece.kind === "glass" ? 0.03 : piece.kind === "door" ? 0.04 : piece.kind === "railing" ? 0.05 : WALL_THICKNESS;
  const size: [number, number, number] =
    piece.along === "x" ? [length, height, thickness] : [thickness, height, length];
  const position: [number, number, number] =
    piece.along === "x" ? [centre, y, piece.line] : [piece.line, y, centre];
  const color = piece.kind === "glass" ? GLASS_COLOR : piece.kind === "door" ? DOOR_COLOR : piece.kind === "railing" ? RAILING_COLOR : WALL_COLOR;
  const glass = piece.kind === "glass";
  return (
    <mesh position={position} castShadow={!glass} receiveShadow>
      <boxGeometry args={size} />
      <meshStandardMaterial color={color} roughness={glass ? 0.2 : 0.9} transparent={glass} opacity={glass ? 0.35 : 1} depthWrite={!glass} />
    </mesh>
  );
}

function FloorLayer({
  house,
  floorId,
  floorView,
  selectedRoomId,
  onSelectRoom,
}: {
  house: HouseConfig;
  floorId: string;
  floorView: FloorView;
  selectedRoomId: string | null;
  onSelectRoom: (roomId: string | null) => void;
}) {
  const elevation = floorElevation(house, floorId);
  const plates = useMemo(() => floorPlates(house, floorId), [house, floorId]);
  const walls = useMemo(() => wallPieces(house, floorId), [house, floorId]);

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
        const color = selected ? SELECTED_COLOR : isRoom ? PLATE_COLOR[plate.finish] : STAIR_COLOR;
        return (
          <mesh
            key={`${plate.id}-${index}`}
            position={[x + w / 2, elevation - FLOOR_THICKNESS / 2, z + d / 2]}
            receiveShadow
            onClick={onClick}
          >
            <boxGeometry args={[w, FLOOR_THICKNESS, d]} />
            <meshStandardMaterial color={color} roughness={0.7} emissive={selected ? "#7c4a00" : "#000000"} />
          </mesh>
        );
      })}
      {walls.map((piece, index) => {
        const cut = cutPiece(piece, floorView, house);
        if (cut === null) return null;
        return <WallMesh key={`${piece.roomId}-${index}`} piece={piece} elevation={elevation} cut={cut} />;
      })}
    </group>
  );
}

/** Frames the camera on the house, or on a room focus, through the shared camera poses. */
function CameraRig({ house, view, viewToken }: { house: HouseConfig; view: CameraView; viewToken: number }) {
  const camera = useThree((state) => state.camera);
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
    const pose = poseFor(view, bounds, aspect, anchors);
    const lift = view.kind === "room" ? elevationOfFootprint(house, view.footprint) : 0;
    const [px, py, pz] = pose.position;
    const [tx, ty, tz] = pose.target;
    camera.position.set(px, py + lift, pz);
    if (controls !== null) {
      controls.target.set(tx, ty + lift, tz);
      controls.update();
    } else {
      camera.lookAt(tx, ty + lift, tz);
    }
    // Only a new view request moves the camera; orbiting and zooming by the user stay as they are.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [viewToken, controls]);

  return null;
}

function Scene({ floorView, selectedRoomId, onSelectRoom, view, viewToken, house }: Omit<Props, "active"> & { house: HouseConfig }) {
  const environment = useMemo(() => environmentAt(DEFAULT_SIMULATED_HOUR), []);
  const shown = floorsShown(house, floorView);
  const steps = useMemo(() => stairSteps(house), [house]);
  const bounds = useMemo(() => houseBounds(house.rooms.map((room) => room.footprint)), [house]);
  const groundCentre: [number, number] = [(bounds.minX + bounds.maxX) / 2, (bounds.minZ + bounds.maxZ) / 2];

  return (
    <>
      <color attach="background" args={[environment.skyColor]} />
      <hemisphereLight args={["#ffffff", "#e2e8f0", environment.ambientIntensity]} />
      <directionalLight position={[-8, 8, -6]} intensity={environment.fillIntensity} />
      <directionalLight
        position={[8, 14, 6]}
        intensity={environment.sunIntensity}
        castShadow
        shadow-mapSize={[1024, 1024]}
        shadow-camera-left={-12}
        shadow-camera-right={12}
        shadow-camera-top={12}
        shadow-camera-bottom={-12}
        shadow-camera-near={1}
        shadow-camera-far={40}
        shadow-bias={-0.0005}
      />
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
          />
        ))}
      {steps.map((step, index) => {
        const [x, z, w, d] = step.footprint;
        return (
          <mesh key={`step-${index}`} position={[x + w / 2, (step.bottom + step.top) / 2, z + d / 2]} castShadow receiveShadow>
            <boxGeometry args={[w, step.top - step.bottom, d]} />
            <meshStandardMaterial color={STAIR_COLOR} roughness={0.7} />
          </mesh>
        );
      })}
      <CameraRig house={house} view={view} viewToken={viewToken} />
      <OrbitControls makeDefault enableDamping dampingFactor={0.12} minDistance={4} maxDistance={60} maxPolarAngle={Math.PI / 2 - 0.05} />
    </>
  );
}

/** Three-dimensional view of the Living House. It shows architecture only: no device is drawn or controlled. */
export function LivingHouse3D({ floorView, selectedRoomId, onSelectRoom, view, viewToken, active }: Props) {
  const initial = useMemo(() => {
    const pose = poseFor({ kind: "fit" }, houseBounds(HOUSE.rooms.map((room) => room.footprint)), 1.5, []);
    return pose.position;
  }, []);
  return (
    <Canvas
      camera={{ position: initial, fov: FOV_DEGREES, near: 0.1, far: 200 }}
      frameloop={active ? "always" : "never"}
      shadows
      dpr={[1, 2]}
      gl={{ antialias: true }}
      onPointerMissed={() => onSelectRoom(null)}
    >
      <Scene
        house={HOUSE}
        floorView={floorView}
        selectedRoomId={selectedRoomId}
        onSelectRoom={onSelectRoom}
        view={view}
        viewToken={viewToken}
      />
    </Canvas>
  );
}

