import { Suspense, useMemo } from "react";
import type { ReactElement, ReactNode } from "react";
import { Mesh, MeshStandardMaterial, Vector2 } from "three";
import { useGLTF } from "@react-three/drei";
import type { DeviceView, HomeSummary } from "../api/types";
import { deviceVisual, type DeviceVisual } from "./deviceVisual";
import { CUT_WALL_HEIGHT, DOOR_WIDTH, runTouchesFootprint, snapToWall, WALL_HEIGHT, WALL_THICKNESS, wallRuns, type WallRun } from "./layout";
import { PLASTER_URLS, tiledMaps, usePbrMaps, WOOD_FLOOR_URLS } from "./materials";
import { WATER_HEATER_HEIGHT } from "./anchors";
import { BLENDER_DOOR_EXPERIMENT, EXPERIMENT_MODEL, GltfModel, MODEL } from "./Models";
import type { Footprint } from "./cameraViews";

type Vec3 = [number, number, number];
type RoomView = HomeSummary["rooms"][number];

// Warm off-white plaster, not cold grey: reads as a finished interior under the warm key light.
const WALL_COLOR = "#f3eee6";
/** Top of a cut wall: a darker warm tone, so the section reads as a cut solid rather than a thin plane. */
const CUT_TOP_COLOR = "#cdbfa9";
const TRIM_COLOR = "#f1ece4";
const FRAME_COLOR = "#f8fafc";
/** Metres covered by one tile of the wood floor texture. */
const FLOOR_TILE_METRES = 2;
const PLASTER_NORMAL_SCALE = new Vector2(0.5, 0.5);
// Skirting board: a band at the foot of each wall, slightly thicker than the wall so it shows
// outside both faces without z-fighting. Doors interrupt it.
const SKIRTING_COLOR = "#e2dacb";
const SKIRTING_HEIGHT = 0.09;
const SKIRTING_THICKNESS = WALL_THICKNESS + 0.03;
const WINDOW_SILL = 0.9;
const WINDOW_HEAD = 2.1;
const DOOR_HEAD = 2.1;
const MIN_WINDOW_RUN = 2.4;

interface Opening {
  from: number;
  to: number;
  bottom: number;
  top: number;
  kind: "door" | "window";
  /** Centre of the opening along the wall, used to hang a door leaf. */
  center: number;
  leafColor: string;
}

interface Props {
  rooms: HomeSummary["rooms"];
  devices: DeviceView[];
}

function roomOf(rooms: HomeSummary["rooms"], roomId: string): RoomView | undefined {
  return rooms.find((r) => r.id === roomId);
}

/**
 * A box on a wall line. `along` is the position along the wall, `up` the height of its centre and
 * `offset` its distance from the wall centre line (0 = centred in the wall thickness).
 */
function WallBox({
  run,
  along,
  up,
  offset = 0,
  span,
  height,
  depth,
  children,
  castShadow = true,
}: {
  run: WallRun;
  along: number;
  up: number;
  offset?: number;
  span: number;
  height: number;
  depth: number;
  children: ReactNode;
  castShadow?: boolean;
}) {
  const position: Vec3 = run.along === "x" ? [along, up, run.coord + offset] : [run.coord + offset, up, along];
  const size: Vec3 = run.along === "x" ? [span, height, depth] : [depth, height, span];
  return (
    <mesh position={position} castShadow={castShadow} receiveShadow>
      <boxGeometry args={size} />
      {children}
    </mesh>
  );
}

/** Painted surface: plaster with a PBR normal and roughness map. Flat colour while the images load. */
function PlasterFinish() {
  const maps = usePbrMaps(PLASTER_URLS);
  return (
    <meshStandardMaterial
      color={WALL_COLOR}
      map={maps.map}
      normalMap={maps.normalMap}
      normalScale={PLASTER_NORMAL_SCALE}
      roughnessMap={maps.roughnessMap}
      roughness={1}
    />
  );
}

/** Box helper: a slab from a to b on a wall line, between heights y0 and y1. */
function Slab({
  along,
  coord,
  from,
  to,
  y0,
  y1,
  color,
  plaster = false,
  castShadow = true,
  thickness = WALL_THICKNESS,
}: {
  along: "x" | "z";
  coord: number;
  from: number;
  to: number;
  y0: number;
  y1: number;
  color: string;
  plaster?: boolean;
  castShadow?: boolean;
  thickness?: number;
}) {
  const length = to - from;
  const height = y1 - y0;
  const mid = (from + to) / 2;
  const position: Vec3 = along === "x" ? [mid, y0 + height / 2, coord] : [coord, y0 + height / 2, mid];
  const size: Vec3 = along === "x" ? [length, height, thickness] : [thickness, height, length];
  const cut = plaster && y1 < WALL_HEIGHT - 1e-6;
  return (
    <>
      <mesh position={position} castShadow={castShadow} receiveShadow>
        <boxGeometry args={size} />
        {plaster ? (
          <Suspense fallback={<meshStandardMaterial color={color} roughness={0.9} />}>
            <PlasterFinish />
          </Suspense>
        ) : (
          <meshStandardMaterial color={color} roughness={0.9} />
        )}
      </mesh>
      {cut && <CutTop along={along} coord={coord} from={from} to={to} y1={y1} thickness={thickness} />}
    </>
  );
}

/**
 * A flat cap on the top of a cut wall. A box has one material for all faces, so the cut face is a
 * separate plane just above the wall top. Cheaper than per-face materials or bevelled geometry.
 */
function CutTop({
  along,
  coord,
  from,
  to,
  y1,
  thickness,
}: {
  along: "x" | "z";
  coord: number;
  from: number;
  to: number;
  y1: number;
  thickness: number;
}) {
  const length = to - from;
  const mid = (from + to) / 2;
  const position: Vec3 = along === "x" ? [mid, y1 + 0.002, coord] : [coord, y1 + 0.002, mid];
  const rotationY = along === "x" ? 0 : Math.PI / 2;
  return (
    <mesh position={position} rotation={[-Math.PI / 2, rotationY, 0]} receiveShadow>
      <planeGeometry args={[length, thickness]} />
      <meshStandardMaterial color={CUT_TOP_COLOR} roughness={0.95} />
    </mesh>
  );
}

function skirtingPiece(run: WallRun, key: string, from: number, to: number): ReactElement {
  return (
    <Slab
      key={key}
      along={run.along}
      coord={run.coord}
      from={from}
      to={to}
      y0={0}
      y1={SKIRTING_HEIGHT}
      color={SKIRTING_COLOR}
      thickness={SKIRTING_THICKNESS}
      castShadow={false}
    />
  );
}

/**
 * A wall run with its openings cut out. Back walls rise to the full height; every other wall is
 * cut low (see layout.ts), so the top of a cut wall is the top of its pieces.
 */
function WallRunMesh({ run, openings, livingRoom }: { run: WallRun; openings: Opening[]; livingRoom: boolean }) {
  const top = run.tall ? WALL_HEIGHT : CUT_WALL_HEIGHT;
  const sorted = [...openings].sort((a, b) => a.from - b.from);
  const pieces: ReactElement[] = [];
  let cursor = run.start;
  sorted.forEach((opening, index) => {
    if (opening.from > cursor) {
      pieces.push(<Slab key={`${run.key}-p${index}`} along={run.along} coord={run.coord} from={cursor} to={opening.from} y0={0} y1={top} color={WALL_COLOR} plaster />);
    }
    if (opening.bottom > 0) {
      pieces.push(<Slab key={`${run.key}-s${index}`} along={run.along} coord={run.coord} from={opening.from} to={opening.to} y0={0} y1={opening.bottom} color={WALL_COLOR} plaster />);
    }
    if (opening.top < top) {
      pieces.push(<Slab key={`${run.key}-l${index}`} along={run.along} coord={run.coord} from={opening.from} to={opening.to} y0={opening.top} y1={top} color={WALL_COLOR} plaster />);
    }
    cursor = opening.to;
  });
  if (run.end > cursor) {
    pieces.push(<Slab key={`${run.key}-end`} along={run.along} coord={run.coord} from={cursor} to={run.end} y0={0} y1={top} color={WALL_COLOR} plaster />);
  }
  // Skirting runs along the floor, except where a door opening reaches the floor.
  const floorGaps = sorted.filter((opening) => opening.bottom === 0);
  const skirting: ReactElement[] = [];
  let skirtFrom = run.start;
  floorGaps.forEach((gap, index) => {
    if (gap.from > skirtFrom) skirting.push(skirtingPiece(run, `${run.key}-k${index}`, skirtFrom, gap.from));
    skirtFrom = gap.to;
  });
  if (run.end > skirtFrom) skirting.push(skirtingPiece(run, `${run.key}-kend`, skirtFrom, run.end));
  return (
    <>
      {pieces}
      {skirting}
      {sorted.map((opening, index) =>
        opening.kind === "door" ? (
          livingRoom ? (
            <LivingRoomDoor key={`${run.key}-door${index}`} run={run} opening={opening} fallback={<Door run={run} opening={opening} />} />
          ) : (
            <Door key={`${run.key}-door${index}`} run={run} opening={opening} />
          )
        ) : (
          <Window key={`${run.key}-win${index}`} run={run} opening={opening} />
        ),
      )}
    </>
  );
}

/** A door: a leaf with a brass handle, set in a painted casing. The casing top shows only on a full-height wall. */
function Door({ run, opening }: { run: WallRun; opening: Opening }) {
  const width = opening.to - opening.from - 0.04;
  const leafHeight = DOOR_HEAD - 0.03;
  const handleAlong = opening.center + width / 2 - 0.12;
  return (
    <group>
      <WallBox run={run} along={opening.center} up={leafHeight / 2 + 0.015} span={width} height={leafHeight} depth={0.04} castShadow>
        <meshStandardMaterial color={opening.leafColor} roughness={0.55} />
      </WallBox>
      <WallBox run={run} along={opening.from - 0.03} up={DOOR_HEAD / 2} span={0.06} height={DOOR_HEAD} depth={0.12}>
        <meshStandardMaterial color={TRIM_COLOR} roughness={0.6} />
      </WallBox>
      <WallBox run={run} along={opening.to + 0.03} up={DOOR_HEAD / 2} span={0.06} height={DOOR_HEAD} depth={0.12}>
        <meshStandardMaterial color={TRIM_COLOR} roughness={0.6} />
      </WallBox>
      {run.tall && (
        <WallBox run={run} along={opening.center} up={DOOR_HEAD + 0.03} span={width + 0.12} height={0.06} depth={0.12}>
          <meshStandardMaterial color={TRIM_COLOR} roughness={0.6} />
        </WallBox>
      )}
      <WallBox run={run} along={handleAlong} up={1.0} offset={0.06} span={0.03} height={0.03} depth={0.05} castShadow={false}>
        <meshStandardMaterial color="#c8a165" metalness={0.8} roughness={0.3} />
      </WallBox>
    </group>
  );
}

/**
 * The living room door from the Blender asset (door_living_room.glb). Materials are matched by name
 * and take the palette colours, so the asset stays a single neutral file. The head casing is hidden on
 * cut walls, as the procedural door does. Shown in place of the procedural door while the file loads.
 */
function LivingRoomDoor({ run, opening, fallback }: { run: WallRun; opening: Opening; fallback: ReactNode }) {
  return (
    <Suspense fallback={fallback}>
      <LoadedLivingRoomDoor run={run} centre={opening.center} leafColor={opening.leafColor} />
    </Suspense>
  );
}

function LoadedLivingRoomDoor({ run, centre, leafColor }: { run: WallRun; centre: number; leafColor: string }) {
  const { scene } = useGLTF(EXPERIMENT_MODEL.livingDoor);
  const copy = useMemo(() => {
    const clone = scene.clone(true);
    const materials = new Map<string, MeshStandardMaterial>([
      ["Leaf", new MeshStandardMaterial({ color: leafColor, roughness: 0.55 })],
      ["Trim", new MeshStandardMaterial({ color: TRIM_COLOR, roughness: 0.6 })],
      ["Hardware", new MeshStandardMaterial({ color: "#c8a165", metalness: 0.8, roughness: 0.3 })],
    ]);
    clone.traverse((object) => {
      const mesh = object as Mesh;
      if (!mesh.isMesh) return;
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      const material = materials.get((mesh.material as MeshStandardMaterial).name);
      if (material !== undefined) mesh.material = material;
    });
    const head = clone.getObjectByName("Casing_Head");
    if (head !== undefined) head.visible = run.tall;
    return clone;
  }, [scene, leafColor, run.tall]);
  // The asset is authored along +X with its origin at the opening centre. A wall along z turns it by -90 degrees.
  const at: [number, number, number] = run.along === "x" ? [centre, 0, run.coord] : [run.coord, 0, centre];
  const rotationY = run.along === "x" ? 0 : -Math.PI / 2;
  return <primitive object={copy} position={at} rotation={[0, rotationY, 0]} />;
}

/** A window: sky-blue glass in a white frame with a centre mullion and transom, on a projecting sill. */
function Window({ run, opening }: { run: WallRun; opening: Opening }) {
  const width = opening.to - opening.from;
  const top = Math.min(opening.top, WALL_HEIGHT);
  const height = top - opening.bottom;
  const mid = (top + opening.bottom) / 2;
  const bar = 0.05;
  return (
    <group>
      <WallBox run={run} along={opening.center} up={mid} span={width - bar} height={height - bar} depth={0.02}>
        <meshStandardMaterial color="#cfe9f7" transparent opacity={0.3} roughness={0.05} metalness={0.1} />
      </WallBox>
      <WallBox run={run} along={opening.center} up={top - bar / 2} span={width} height={bar} depth={0.1}>
        <meshStandardMaterial color={FRAME_COLOR} roughness={0.5} />
      </WallBox>
      <WallBox run={run} along={opening.center} up={opening.bottom + bar / 2} span={width} height={bar} depth={0.1}>
        <meshStandardMaterial color={FRAME_COLOR} roughness={0.5} />
      </WallBox>
      <WallBox run={run} along={opening.from + bar / 2} up={mid} span={bar} height={height} depth={0.1}>
        <meshStandardMaterial color={FRAME_COLOR} roughness={0.5} />
      </WallBox>
      <WallBox run={run} along={opening.to - bar / 2} up={mid} span={bar} height={height} depth={0.1}>
        <meshStandardMaterial color={FRAME_COLOR} roughness={0.5} />
      </WallBox>
      <WallBox run={run} along={opening.center} up={mid} span={bar} height={height} depth={0.06}>
        <meshStandardMaterial color={FRAME_COLOR} roughness={0.5} />
      </WallBox>
      <WallBox run={run} along={opening.center} up={opening.bottom - 0.02} span={width + 0.14} height={0.04} depth={0.22}>
        <meshStandardMaterial color={FRAME_COLOR} roughness={0.4} />
      </WallBox>
    </group>
  );
}

function FloorSlab({ footprint }: { footprint: Footprint }) {
  const [x, z, w, d] = footprint;
  return (
    <Suspense
      fallback={
        <mesh position={[x + w / 2, 0.005, z + d / 2]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
          <planeGeometry args={[w, d]} />
          <meshStandardMaterial color="#d9c9a8" roughness={0.8} />
        </mesh>
      }
    >
      <WoodFloor footprint={footprint} />
    </Suspense>
  );
}

function WoodFloor({ footprint }: { footprint: Footprint }) {
  const [x, z, w, d] = footprint;
  const maps = usePbrMaps(WOOD_FLOOR_URLS);
  const tiled = useMemo(
    () => tiledMaps(maps, w / FLOOR_TILE_METRES, d / FLOOR_TILE_METRES),
    [maps, w, d],
  );
  return (
    <mesh position={[x + w / 2, 0.005, z + d / 2]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
      <planeGeometry args={[w, d]} />
      <meshStandardMaterial color="#ffffff" map={tiled.map} normalMap={tiled.normalMap} roughnessMap={tiled.roughnessMap} roughness={1} />
    </mesh>
  );
}

/** Architecture: floors, walls with openings, windows, doors. Derived from footprints and placements. */
export function Architecture({ rooms, devices }: Props) {
  const footprints = useMemo(() => rooms.map((r) => r.footprint), [rooms]);
  const runs = useMemo(() => wallRuns(footprints), [footprints]);
  // The Blender door is an opt-in experiment: the default render never loads it.
  const livingFootprint = BLENDER_DOOR_EXPERIMENT
    ? rooms.find((room) => room.name.toLowerCase().includes("khách"))?.footprint
    : undefined;

  // Doors: a shared wall gets one in its middle; the entrance door sits where the lock is mounted.
  const doorAt = new Map<string, { center: number; leaf: string }>();
  for (const run of runs) {
    if (run.shared) doorAt.set(run.key, { center: (run.start + run.end) / 2, leaf: "#9a7656" });
  }
  for (const device of devices.filter((d) => d.type === "lock" && d.placement !== null)) {
    const room = roomOf(rooms, device.room_id);
    if (room === undefined || device.placement === null) continue;
    const mount = snapToWall(device.placement.position, room.footprint);
    doorAt.set(mount.wallKey, { center: mount.at, leaf: "#3f3a36" });
  }

  const openingsFor = (run: WallRun): Opening[] => {
    const door = doorAt.get(run.key);
    if (door !== undefined) {
      return [
        {
          from: door.center - DOOR_WIDTH / 2,
          to: door.center + DOOR_WIDTH / 2,
          bottom: 0,
          top: DOOR_HEAD,
          kind: "door",
          center: door.center,
          leafColor: door.leaf,
        },
      ];
    }
    // Windows only on the back walls: the near facade is cut low for the cutaway, and a window
    // there would be cut to a slit.
    if (run.tall && run.end - run.start >= MIN_WINDOW_RUN) {
      const center = (run.start + run.end) / 2;
      return [{ from: center - 0.7, to: center + 0.7, bottom: WINDOW_SILL, top: WINDOW_HEAD, kind: "window", center, leafColor: "" }];
    }
    return [];
  };

  return (
    <>
      <mesh position={[(footprints.length ? Math.min(...footprints.map((f) => f[0])) : 0) + 5, -0.06, 2.5]} receiveShadow>
        <boxGeometry args={[11, 0.12, 6.2]} />
        <meshStandardMaterial color="#d6dae3" />
      </mesh>
      {rooms.map((room) => (
        <FloorSlab key={`floor-${room.id}`} footprint={room.footprint} />
      ))}
      {runs.map((run) => (
        <WallRunMesh
          key={run.key}
          run={run}
          openings={openingsFor(run)}
          livingRoom={livingFootprint !== undefined && runTouchesFootprint(run, livingFootprint)}
        />
      ))}
    </>
  );
}

/** Furniture by room kind (named by the home data). Orientation only; not device data. */
export function Furniture({ rooms }: { rooms: HomeSummary["rooms"] }) {
  return (
    <Suspense fallback={null}>
      {rooms.map((room) => {
        const [x, z] = room.footprint;
        const name = room.name.toLowerCase();
        if (name.includes("khách")) return <LivingFurniture key={room.id} x={x} z={z} />;
        if (name.includes("ngủ")) return <BedroomFurniture key={room.id} x={x} z={z} />;
        return null;
      })}
    </Suspense>
  );
}

interface RoomOrigin {
  x: number;
  z: number;
}

/** A flat rectangle lying on the floor, used for rugs. */
function Rug({ x, z, width, depth, color }: { x: number; z: number; width: number; depth: number; color: string }) {
  return (
    <mesh position={[x, 0.006, z]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
      <planeGeometry args={[width, depth]} />
      <meshStandardMaterial color={color} roughness={1} />
    </mesh>
  );
}

/** Living room (6 m x 5 m): sofa facing the TV on the near wall, low table, rug and a corner plant. */
function LivingFurniture({ x, z }: RoomOrigin) {
  return (
    <>
      <Rug x={x + 3} z={z + 2.5} width={3.4} depth={2.5} color="#d7cbb6" />
      <GltfModel
        url={MODEL.sofa}
        at={[x + 3, 0, z + 1.2]}
        tint="#8a9a8c"
        fallback={<SofaStandIn at={[x + 3, 0, z + 1.2]} color="#8a9a8c" />}
      />
      <GltfModel
        url={MODEL.coffeeTable}
        at={[x + 3, 0, z + 2.6]}
        fallback={<TableStandIn at={[x + 3, 0, z + 2.6]} size={[1.0, 0.42, 0.6]} color="#6b5a48" />}
      />
      <GltfModel
        url={MODEL.sideTable}
        at={[x + 5.1, 0, z + 1.2]}
        fallback={<TableStandIn at={[x + 5.1, 0, z + 1.2]} size={[0.5, 0.55, 0.5]} color="#6b5a48" />}
      />
      <GltfModel url={MODEL.plant} at={[x + 5.3, 0, z + 4.3]} fallback={<PlantStandIn at={[x + 5.3, 0, z + 4.3]} />} />
    </>
  );
}

/**
 * Bedroom (4 m x 5 m): bed with the headboard against the back wall, two bedside tables, a rug
 * and a plant. The bed is built from boxes: a wooden base, mattress, duvet and two pillows.
 */
function BedroomFurniture({ x, z }: RoomOrigin) {
  const bedX = x + 2;
  const headZ = z + 0.2;
  return (
    <>
      <Rug x={bedX} z={z + 3.6} width={2.2} depth={1.6} color="#cfc5b5" />
      <Box at={[bedX, 0.16, z + 1.3]} size={[1.7, 0.32, 2.1]} color="#b48f66" />
      <Box at={[bedX, 0.5, headZ]} size={[1.72, 1.0, 0.08]} color="#a67e56" />
      <Box at={[bedX, 0.42, z + 1.3]} size={[1.6, 0.2, 2.0]} color="#fbfaf7" />
      <Box at={[bedX, 0.56, z + 1.65]} size={[1.64, 0.1, 1.5]} color="#e4ddd0" />
      <Box at={[bedX, 0.6, z + 0.95]} size={[1.64, 0.12, 0.22]} color="#d4c9b7" />
      <Box at={[bedX - 0.42, 0.66, headZ + 0.35]} size={[0.55, 0.14, 0.36]} color="#fdfcfa" />
      <Box at={[bedX + 0.42, 0.66, headZ + 0.35]} size={[0.55, 0.14, 0.36]} color="#fdfcfa" />
      <GltfModel
        url={MODEL.sideTable}
        at={[x + 0.6, 0, z + 0.8]}
        fallback={<TableStandIn at={[x + 0.6, 0, z + 0.8]} size={[0.5, 0.55, 0.5]} color="#6b5a48" />}
      />
      <GltfModel
        url={MODEL.sideTable}
        at={[x + 3.4, 0, z + 0.8]}
        fallback={<TableStandIn at={[x + 3.4, 0, z + 0.8]} size={[0.5, 0.55, 0.5]} color="#6b5a48" />}
      />
      <GltfModel url={MODEL.plant} at={[x + 0.5, 0, z + 4.4]} fallback={<PlantStandIn at={[x + 0.5, 0, z + 4.4]} />} />
    </>
  );
}

/** Plain box with a material colour: used for furniture and small parts of appliances. */
function Box({ at, size, color }: { at: Vec3; size: Vec3; color: string }) {
  return (
    <mesh position={at} castShadow receiveShadow>
      <boxGeometry args={size} />
      <meshStandardMaterial color={color} roughness={0.75} />
    </mesh>
  );
}

/**
 * Procedural stand-ins for the Legacy furniture files. They are drawn only when a file failed to load, from the
 * same position, and use boxes only (about 2 m x 0.85 m sofa, seat and back facing the coffee table).
 */
function SofaStandIn({ at, color }: { at: Vec3; color: string }) {
  const [x, , z] = at;
  return (
    <>
      <Box at={[x, 0.22, z]} size={[2.0, 0.44, 0.8]} color={color} />
      <Box at={[x, 0.62, z - 0.34]} size={[2.0, 0.6, 0.18]} color={color} />
      <Box at={[x - 0.91, 0.45, z]} size={[0.18, 0.3, 0.8]} color={color} />
      <Box at={[x + 0.91, 0.45, z]} size={[0.18, 0.3, 0.8]} color={color} />
    </>
  );
}

function TableStandIn({ at, size, color }: { at: Vec3; size: Vec3; color: string }) {
  const [x, , z] = at;
  return <Box at={[x, size[1] / 2, z]} size={size} color={color} />;
}

function PlantStandIn({ at }: { at: Vec3 }) {
  const [x, , z] = at;
  return (
    <>
      <Box at={[x, 0.2, z]} size={[0.3, 0.4, 0.3]} color="#7a5a44" />
      <Box at={[x, 0.7, z]} size={[0.4, 0.6, 0.4]} color="#4f7a4f" />
    </>
  );
}

/**
 * Appliances and sensors. Each is drawn at its visual anchor (see anchors.ts), which keeps the
 * placed room and wall and only lowers a device that would float above a cut wall.
 */
export function Appliances({ rooms, devices, anchors }: Props & { anchors: ReadonlyMap<string, readonly [number, number, number]> }) {
  return (
    <>
      {devices.map((device) => {
        const anchor = anchors.get(device.id);
        if (device.placement === null || anchor === undefined) return null;
        const room = roomOf(rooms, device.room_id);
        const visual = deviceVisual(device);
        const [px, py, pz] = anchor;
        if (room === undefined) return null;
        const mount = snapToWall(device.placement.position, room.footprint);
        const inset = (distance: number) => mount.coord + mount.inward * distance;
        const wallPoint = (distance: number, height: number): Vec3 =>
          mount.along === "x" ? [mount.at, height, inset(distance)] : [inset(distance), height, mount.at];
        const wallSize = (depth: number, span: number, height: number): Vec3 =>
          mount.along === "x" ? [span, height, depth] : [depth, height, span];

        switch (device.type) {
          case "light":
            return <CeilingLight key={device.id} at={[px, py, pz]} visual={visual} />;
          case "curtain":
            return <Curtain key={device.id} wallPoint={wallPoint} mount={mount} visual={visual} />;
          case "air_conditioner":
            return (
              <group key={device.id}>
                <mesh position={wallPoint(0.13, py)} castShadow>
                  <boxGeometry args={wallSize(0.26, 1.0, 0.32)} />
                  <meshStandardMaterial color="#f8fafc" roughness={0.5} />
                </mesh>
                <mesh position={wallPoint(0.265, py - 0.1)}>
                  <sphereGeometry args={[0.03, 8, 8]} />
                  <meshStandardMaterial color={visual.acOn ? "#22c55e" : "#9ca3af"} emissive={visual.acOn ? "#22c55e" : "#000000"} emissiveIntensity={visual.acOn ? 1.2 : 0} />
                </mesh>
              </group>
            );
          case "tv":
            return (
              <group key={device.id}>
                <mesh position={wallPoint(0.07, py)} castShadow>
                  <boxGeometry args={wallSize(0.04, 1.2, 0.7)} />
                  <meshStandardMaterial color={visual.tvOn ? "#1d4ed8" : "#0b1020"} emissive={visual.tvOn ? "#60a5fa" : "#000000"} emissiveIntensity={visual.tvOn ? 0.9 : 0} roughness={0.2} />
                </mesh>
                <Box at={[mount.along === "x" ? mount.at : inset(0.25), 0.2, mount.along === "x" ? inset(0.25) : mount.at]} size={mount.along === "x" ? [1.5, 0.4, 0.42] : [0.42, 0.4, 1.5]} color="#2f2a26" />
              </group>
            );
          case "lock":
            return (
              <mesh key={device.id} position={wallPoint(0.07, py)}>
                <boxGeometry args={[0.06, 0.14, 0.06]} />
                <meshStandardMaterial color={visual.lock === "locked" ? "#15803d" : visual.lock === "unlocked" ? "#b91c1c" : visual.lock === "hidden" ? "#9ca3af" : "#6b7280"} emissive={visual.lock === "locked" ? "#15803d" : visual.lock === "unlocked" ? "#b91c1c" : "#000000"} emissiveIntensity={0.6} />
              </mesh>
            );
          case "water_heater":
            return <WaterHeater key={device.id} x={px} z={pz} visual={visual} />;
          case "sensor":
            return (
              <mesh key={device.id} position={wallPoint(0.07, py)} castShadow>
                <boxGeometry args={wallSize(0.06, 0.16, 0.16)} />
                <meshStandardMaterial color="#ffffff" roughness={0.4} />
              </mesh>
            );
          default:
            return null;
        }
      })}
    </>
  );
}

/**
 * Floor-standing storage water heater: a white tank on a dark base, two copper-coloured pipes and a
 * status lamp on the front. The tank stands on the floor at the placed x and z.
 */
function WaterHeater({ x, z, visual }: { x: number; z: number; visual: DeviceVisual }) {
  const tankTop = WATER_HEATER_HEIGHT;
  return (
    <group position={[x, 0, z]}>
      <mesh position={[0, 0.04, 0]} receiveShadow>
        <cylinderGeometry args={[0.25, 0.26, 0.08, 24]} />
        <meshStandardMaterial color="#3f3f46" roughness={0.6} />
      </mesh>
      <mesh position={[0, tankTop / 2 + 0.08, 0]} castShadow receiveShadow>
        <cylinderGeometry args={[0.22, 0.22, tankTop - 0.08, 28]} />
        <meshStandardMaterial color="#f5f5f4" roughness={0.35} />
      </mesh>
      <mesh position={[0, tankTop - 0.02, 0]} castShadow>
        <cylinderGeometry args={[0.2, 0.22, 0.05, 28]} />
        <meshStandardMaterial color="#e7e5e4" roughness={0.35} />
      </mesh>
      {[-0.09, 0.09].map((offset) => (
        <mesh key={offset} position={[offset, tankTop + 0.1, 0]} castShadow>
          <cylinderGeometry args={[0.018, 0.018, 0.2, 10]} />
          <meshStandardMaterial color="#b87333" metalness={0.7} roughness={0.35} />
        </mesh>
      ))}
      <mesh position={[0, 1.0, 0.225]}>
        <sphereGeometry args={[0.03, 10, 10]} />
        <meshStandardMaterial color={visual.heaterOn ? "#fb923c" : "#9ca3af"} emissive={visual.heaterOn ? "#fb923c" : "#000000"} emissiveIntensity={visual.heaterOn ? 1.2 : 0} />
      </mesh>
    </group>
  );
}

/** Lit: warm bright shade, a soft halo and a point light. Off: dark matte shade, no glow at all. */
function CeilingLight({ at, visual }: { at: Vec3; visual: DeviceVisual }) {
  const [x, y, z] = at;
  return (
    <group position={[x, y, z]}>
      <mesh>
        <cylinderGeometry args={[0.28, 0.2, 0.16, 24]} />
        <meshStandardMaterial
          color={visual.lit ? "#fff7d6" : "#4b5563"}
          roughness={visual.lit ? 0.3 : 0.7}
          emissive={visual.lit ? "#fbbf24" : "#000000"}
          emissiveIntensity={visual.lit ? 1.1 * visual.intensity + 0.4 : 0}
        />
      </mesh>
      {visual.lit && (
        <>
          <mesh position={[0, -0.1, 0]}>
            <sphereGeometry args={[0.55, 16, 12]} />
            <meshBasicMaterial color="#fde68a" transparent opacity={0.18 + 0.2 * visual.intensity} depthWrite={false} />
          </mesh>
          <pointLight intensity={1.6 * visual.intensity + 0.3} distance={6} decay={2} color="#fde3a7" castShadow={false} />
        </>
      )}
    </group>
  );
}

function Curtain({
  wallPoint,
  mount,
  visual,
}: {
  wallPoint: (distance: number, height: number) => Vec3;
  mount: ReturnType<typeof snapToWall>;
  visual: DeviceVisual;
}) {
  // Fully open pulls both panels to the edges of a 1.4 m window; closed meets them in the middle.
  const offset = 0.25 + visual.curtainOpen * 0.4;
  const rodStart = wallPoint(0.1, 2.3);
  // Each panel is three pleat strips with slightly different tones, so the fabric reads as folded.
  const panel = (sign: -1 | 1) => {
    const along = sign * offset;
    const strips = [-0.17, 0, 0.17];
    return (
      <group key={sign}>
        {strips.map((strip, index) => {
          const pos: Vec3 =
            mount.along === "x"
              ? [mount.at + along + strip, 1.2, mount.coord + mount.inward * 0.1]
              : [mount.coord + mount.inward * 0.1, 1.2, mount.at + along + strip];
          const size: Vec3 = mount.along === "x" ? [0.17, 2.2, 0.04] : [0.04, 2.2, 0.17];
          const tone = index === 1 ? "#ebe2d2" : "#e2d8c6";
          return (
            <mesh key={strip} position={pos} castShadow>
              <boxGeometry args={size} />
              <meshStandardMaterial color={tone} roughness={1} />
            </mesh>
          );
        })}
      </group>
    );
  };
  return (
    <group>
      {panel(-1)}
      {panel(1)}
      <mesh position={rodStart}>
        <boxGeometry args={mount.along === "x" ? [1.6, 0.03, 0.03] : [0.03, 0.03, 1.6]} />
        <meshStandardMaterial color="#4b5563" metalness={0.6} roughness={0.4} />
      </mesh>
    </group>
  );
}
