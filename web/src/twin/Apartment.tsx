import { Suspense, useMemo } from "react";
import type { ReactElement } from "react";
import type { DeviceView, HomeSummary } from "../api/types";

type RoomView = HomeSummary["rooms"][number];
import { deviceVisual, type DeviceVisual } from "./deviceVisual";
import { snapToWall, wallRuns, WALL_THICKNESS, DOOR_WIDTH, type WallRun } from "./layout";
import { carpetTexture, woodFloorTexture } from "./textures";
import { GltfModel, MODEL } from "./Models";
import type { Footprint } from "./cameraViews";

// Warm off-white plaster, not cold grey: reads as a finished interior under the warm key light.
const WALL_COLOR = "#f3eee6";
/** Dollhouse cutaway: walls stop at this height so furniture and floor stay readable. Openings
 *  are cut at the same height, so no window or door floats above a wall. Device positions are
 *  unchanged; the backend still decides where every device is. */
const CUT_HEIGHT = 1.35;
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

/** Box helper: a slab from a to b on a wall line, between heights y0 and y1. */
function Slab({
  along,
  coord,
  from,
  to,
  y0,
  y1,
  color,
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
  castShadow?: boolean;
  thickness?: number;
}) {
  const length = to - from;
  const height = y1 - y0;
  const mid = (from + to) / 2;
  const position: [number, number, number] =
    along === "x" ? [mid, y0 + height / 2, coord] : [coord, y0 + height / 2, mid];
  const size: [number, number, number] =
    along === "x" ? [length, height, thickness] : [thickness, height, length];
  return (
    <mesh position={position} castShadow={castShadow} receiveShadow>
      <boxGeometry args={size} />
      <meshStandardMaterial color={color} roughness={0.9} />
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

/** A wall run with its openings cut out: full-height pieces between openings, sills and lintels. */
function WallRunMesh({ run, openings }: { run: WallRun; openings: Opening[] }) {
  const sorted = [...openings].sort((a, b) => a.from - b.from);
  const pieces: ReactElement[] = [];
  let cursor = run.start;
  sorted.forEach((opening, index) => {
    if (opening.from > cursor) {
      pieces.push(<Slab key={`${run.key}-p${index}`} along={run.along} coord={run.coord} from={cursor} to={opening.from} y0={0} y1={CUT_HEIGHT} color={WALL_COLOR} />);
    }
    if (opening.bottom > 0) {
      pieces.push(<Slab key={`${run.key}-s${index}`} along={run.along} coord={run.coord} from={opening.from} to={opening.to} y0={0} y1={opening.bottom} color={WALL_COLOR} />);
    }
    if (opening.top < CUT_HEIGHT) {
      pieces.push(<Slab key={`${run.key}-l${index}`} along={run.along} coord={run.coord} from={opening.from} to={opening.to} y0={opening.top} y1={CUT_HEIGHT} color={WALL_COLOR} />);
    }
    cursor = opening.to;
  });
  if (run.end > cursor) {
    pieces.push(<Slab key={`${run.key}-end`} along={run.along} coord={run.coord} from={cursor} to={run.end} y0={0} y1={CUT_HEIGHT} color={WALL_COLOR} />);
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
          <Door key={`${run.key}-door${index}`} run={run} opening={opening} />
        ) : (
          <Window key={`${run.key}-win${index}`} run={run} opening={opening} />
        ),
      )}
    </>
  );
}

function Door({ run, opening }: { run: WallRun; opening: Opening }) {
  const width = opening.to - opening.from - 0.04;
  const mid = opening.center;
  const leafHeight = Math.min(DOOR_HEAD, CUT_HEIGHT) - 0.02;
  const position: [number, number, number] =
    run.along === "x" ? [mid, leafHeight / 2 + 0.01, run.coord] : [run.coord, leafHeight / 2 + 0.01, mid];
  const size: [number, number, number] =
    run.along === "x" ? [width, leafHeight, 0.05] : [0.05, leafHeight, width];
  return (
    <mesh position={position} castShadow>
      <boxGeometry args={size} />
      <meshStandardMaterial color={opening.leafColor} roughness={0.6} />
    </mesh>
  );
}

function Window({ run, opening }: { run: WallRun; opening: Opening }) {
  const width = opening.to - opening.from;
  const top = Math.min(opening.top, CUT_HEIGHT);
  const height = top - opening.bottom;
  const y = (top + opening.bottom) / 2;
  const glass: [number, number, number] = run.along === "x" ? [width - 0.1, height - 0.1, 0.02] : [0.02, height - 0.1, width - 0.1];
  const glassPos: [number, number, number] =
    run.along === "x" ? [opening.center, y, run.coord] : [run.coord, y, opening.center];
  // Sky-blue glass with a white frame; the frame is two thin bars across the opening.
  return (
    <group>
      <mesh position={glassPos}>
        <boxGeometry args={glass} />
        <meshStandardMaterial color="#bfe6ff" transparent opacity={0.35} roughness={0.1} metalness={0.2} />
      </mesh>
      <mesh position={run.along === "x" ? [opening.center, y, run.coord] : [run.coord, y, opening.center]}>
        <boxGeometry args={run.along === "x" ? [width, 0.05, WALL_THICKNESS + 0.02] : [WALL_THICKNESS + 0.02, 0.05, width]} />
        <meshStandardMaterial color="#f8fafc" />
      </mesh>
    </group>
  );
}

function FloorSlab({ footprint, texture }: { footprint: Footprint; texture: "wood" | "carpet" }) {
  const [x, z, w, d] = footprint;
  const map = useMemo(() => {
    const t = texture === "wood" ? woodFloorTexture() : carpetTexture();
    t.repeat.set(w / 2, d / 2);
    return t;
  }, [texture, w, d]);
  return (
    <mesh position={[x + w / 2, 0.005, z + d / 2]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
      <planeGeometry args={[w, d]} />
      <meshStandardMaterial map={map} roughness={0.8} />
    </mesh>
  );
}

/** Architecture: floors, walls with openings, windows, doors. Derived from footprints and placements. */
export function Architecture({ rooms, devices }: Props) {
  const footprints = useMemo(() => rooms.map((r) => r.footprint), [rooms]);
  const runs = useMemo(() => wallRuns(footprints), [footprints]);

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
    if (run.outer && run.end - run.start >= MIN_WINDOW_RUN) {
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
      {rooms.map((room) => {
        const isBedroom = room.name.toLowerCase().includes("ngủ");
        return <FloorSlab key={`floor-${room.id}`} footprint={room.footprint} texture={isBedroom ? "carpet" : "wood"} />;
      })}
      {runs.map((run) => (
        <WallRunMesh key={run.key} run={run} openings={openingsFor(run)} />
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

/** Living room (6 m x 5 m): sofa facing the TV on the north wall, low table, rug. */
function LivingFurniture({ x, z }: RoomOrigin) {
  return (
    <>
      <mesh position={[x + 3, 0.006, z + 2.5]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
        <planeGeometry args={[3.4, 2.5]} />
        <meshStandardMaterial color="#d8cbb4" roughness={1} />
      </mesh>
      <GltfModel url={MODEL.sofa} at={[x + 3, 0, z + 1.2]} tint="#8a9a8c" />
      <GltfModel url={MODEL.coffeeTable} at={[x + 3, 0, z + 2.6]} />
      <GltfModel url={MODEL.sideTable} at={[x + 5.1, 0, z + 1.2]} />
    </>
  );
}

/** Bedroom (4 m x 5 m): bed with the headboard on the south wall, bedside table. */
function BedroomFurniture({ x, z }: RoomOrigin) {
  return (
    <>
      <GltfModel url={MODEL.bedFrame} at={[x + 2, 0, z + 2.3]} />
      <mesh position={[x + 2, 0.5, z + 2.3]} castShadow receiveShadow>
        <boxGeometry args={[1.7, 0.2, 1.9]} />
        <meshStandardMaterial color="#f4f4f5" roughness={0.9} />
      </mesh>
      <GltfModel url={MODEL.sideTable} at={[x + 0.6, 0, z + 0.8]} />
    </>
  );
}

/** Plain box with a material colour: used for small parts of appliances. */
function Box({ at, size, color }: { at: [number, number, number]; size: [number, number, number]; color: string }) {
  return (
    <mesh position={at} castShadow receiveShadow>
      <boxGeometry args={size} />
      <meshStandardMaterial color={color} roughness={0.75} />
    </mesh>
  );
}

/** Appliances and sensors placed where the backend says each device is. Visual state from verified data. */
export function Appliances({ rooms, devices }: Props) {
  return (
    <>
      {devices.map((device) => {
        if (device.placement === null) return null;
        const room = roomOf(rooms, device.room_id);
        const visual = deviceVisual(device);
        const [px, py, pz] = device.placement.position;
        if (room === undefined) return null;
        const mount = snapToWall(device.placement.position, room.footprint);
        const inset = (distance: number) => mount.coord + mount.inward * distance;
        const wallPoint = (distance: number, height: number): [number, number, number] =>
          mount.along === "x" ? [mount.at, height, inset(distance)] : [inset(distance), height, mount.at];
        const wallSize = (depth: number, span: number, height: number): [number, number, number] =>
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
                  <boxGeometry args={wallSize(0.05, 1.6, 0.9)} />
                  <meshStandardMaterial color={visual.tvOn ? "#1d4ed8" : "#0b1020"} emissive={visual.tvOn ? "#60a5fa" : "#000000"} emissiveIntensity={visual.tvOn ? 0.9 : 0} roughness={0.2} />
                </mesh>
                <Box at={[mount.along === "x" ? mount.at : inset(0.25), 0.2, mount.along === "x" ? inset(0.25) : mount.at]} size={mount.along === "x" ? [1.8, 0.4, 0.42] : [0.42, 0.4, 1.8]} color="#2f2a26" />
              </group>
            );
          case "lock":
            return (
              <mesh key={device.id} position={wallPoint(0.07, py)}>
                <boxGeometry args={[0.06, 0.14, 0.06]} />
                <meshStandardMaterial color={visual.lock === "locked" ? "#15803d" : visual.lock === "unlocked" ? "#b91c1c" : "#6b7280"} emissive={visual.lock === "locked" ? "#15803d" : visual.lock === "unlocked" ? "#b91c1c" : "#000000"} emissiveIntensity={0.6} />
              </mesh>
            );
          case "water_heater":
            return (
              <group key={device.id} position={[px, 0, pz]}>
                <mesh position={[0, 0.65, 0]} castShadow>
                  <cylinderGeometry args={[0.22, 0.22, 1.3, 20]} />
                  <meshStandardMaterial color="#f3f4f6" roughness={0.4} />
                </mesh>
                <mesh position={[0, 1.33, 0]}>
                  <sphereGeometry args={[0.05, 8, 8]} />
                  <meshStandardMaterial color={visual.heaterOn ? "#fb923c" : "#9ca3af"} emissive={visual.heaterOn ? "#fb923c" : "#000000"} emissiveIntensity={visual.heaterOn ? 1.2 : 0} />
                </mesh>
              </group>
            );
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

/** Lit: warm bright shade, a soft halo and a point light. Off: dark matte shade, no glow at all. */
function CeilingLight({ at, visual }: { at: [number, number, number]; visual: DeviceVisual }) {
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
  wallPoint: (distance: number, height: number) => [number, number, number];
  mount: ReturnType<typeof snapToWall>;
  visual: DeviceVisual;
}) {
  // Fully open pulls both panels to the edges of a 1.4 m window; closed meets them in the middle.
  const offset = 0.25 + visual.curtainOpen * 0.4;
  const rodStart = wallPoint(0.1, 2.3);
  const panel = (sign: -1 | 1) => {
    const along = sign * offset;
    const pos: [number, number, number] =
      mount.along === "x"
        ? [mount.at + along, 1.2, mount.coord + mount.inward * 0.1]
        : [mount.coord + mount.inward * 0.1, 1.2, mount.at + along];
    const size: [number, number, number] = mount.along === "x" ? [0.5, 2.2, 0.04] : [0.04, 2.2, 0.5];
    return (
      <mesh key={sign} position={pos} castShadow>
        <boxGeometry args={size} />
        <meshStandardMaterial color="#e9dfcf" roughness={1} />
      </mesh>
    );
  };
  return (
    <group>
      {panel(-1)}
      {panel(1)}
      <mesh position={rodStart}>
        <boxGeometry args={mount.along === "x" ? [1.6, 0.03, 0.03] : [0.03, 0.03, 1.6]} />
        <meshStandardMaterial color="#4b5563" />
      </mesh>
    </group>
  );
}
