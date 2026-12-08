// Where each device is drawn and where its hotspot sits. The backend placement is the source of
// truth for the room and the wall; the height is adjusted only where the drawn geometry would
// otherwise float (a wall-mounted device above a cut wall, a tank hung far above its floor).
import type { DeviceView, HomeSummary } from "../api/types";
import { CUT_WALL_HEIGHT, WALL_HEIGHT, snapToWall, wallRuns } from "./layout";
import type { Vec3 } from "./cameraViews";

/** Height of the floor-standing water heater tank, metres. Drawn in Apartment.tsx. */
export const WATER_HEATER_HEIGHT = 1.3;
/** Ceiling lights hang this far below the wall top, since the cutaway has no ceiling to hold them. */
const CEILING_DROP = 0.25;
/** Space kept between a wall-mounted device and the top of a cut wall, metres. */
const CUT_WALL_CLEARANCE = 0.05;

/** Half the drawn height of each wall-mounted device, so its whole body stays below a cut wall top. */
const WALL_MOUNTED_HALF_HEIGHT: Partial<Record<DeviceView["type"], number>> = {
  air_conditioner: 0.16,
  tv: 0.45,
  sensor: 0.08,
  lock: 0.07,
  curtain: 0,
};

export function visualAnchors(devices: readonly DeviceView[], rooms: HomeSummary["rooms"]): Map<string, Vec3> {
  const tallByWall = new Map(wallRuns(rooms.map((room) => room.footprint)).map((run) => [run.key, run.tall]));
  const anchors = new Map<string, Vec3>();
  for (const device of devices) {
    if (device.placement === null) continue;
    const [x, y, z] = device.placement.position;
    anchors.set(device.id, [x, anchorHeight(device, y, rooms, tallByWall), z]);
  }
  return anchors;
}

function anchorHeight(
  device: DeviceView,
  placedY: number,
  rooms: HomeSummary["rooms"],
  tallByWall: ReadonlyMap<string, boolean>,
): number {
  if (device.type === "water_heater") return Math.min(placedY, WATER_HEATER_HEIGHT + 0.3);
  if (device.type === "light") return Math.min(placedY, WALL_HEIGHT - CEILING_DROP);
  const halfHeight = WALL_MOUNTED_HALF_HEIGHT[device.type];
  if (halfHeight === undefined || device.placement === null) return placedY;
  const room = rooms.find((r) => r.id === device.room_id);
  if (room === undefined) return placedY;
  const wall = snapToWall(device.placement.position, room.footprint);
  const onTallWall = tallByWall.get(wall.wallKey) ?? true;
  if (onTallWall) return placedY;
  return Math.min(placedY, CUT_WALL_HEIGHT - halfHeight - CUT_WALL_CLEARANCE);
}
