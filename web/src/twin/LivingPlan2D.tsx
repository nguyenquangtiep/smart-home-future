import { houseBounds } from "./cameraViews";
import { type FloorView, floorsShown } from "./housePreview";
import { LIVING_HOME, type FloorFinish, type HouseConfig } from "./houseModel";
import { floorPlates, stairSteps, wallPieces, type WallPiece } from "./livingGeometry";
import { WALL_THICKNESS } from "./layout";

const FINISH_FILL: Record<FloorFinish, string> = { wood: "#e7d3b8", tile: "#f1efea", stone: "#d6d8cc" };
const WALL_FILL = "#3b3530";
const GLASS_STROKE = "#60a5fa";
const DOOR_FILL = "#8b5e3c";
const RAILING_STROKE = "#6b7280";
const SELECTED_STROKE = "#d97706";
const PAD_M = 0.8;
/** Approximate width of one label character in metres at the label size used below. */
const LABEL_CHAR_M = 0.27;
const LABEL_SIZE_M = 0.4;

interface Props {
  floorView: FloorView;
  selectedRoomId: string | null;
  onSelectRoom: (roomId: string) => void;
}

/** One rectangle of a wall piece, in plan coordinates (x right, z down). */
function wallRect(piece: WallPiece): { x: number; y: number; w: number; h: number } {
  const half = WALL_THICKNESS / 2;
  if (piece.along === "x") return { x: piece.from, y: piece.line - half, w: piece.to - piece.from, h: WALL_THICKNESS };
  return { x: piece.line - half, y: piece.from, w: WALL_THICKNESS, h: piece.to - piece.from };
}

function FloorSvg({
  house,
  floorId,
  label,
  viewBox,
  selectedRoomId,
  onSelectRoom,
}: {
  house: HouseConfig;
  floorId: string;
  label: string;
  viewBox: { x: number; y: number; w: number; h: number };
  selectedRoomId: string | null;
  onSelectRoom: (roomId: string) => void;
}) {
  const plates = floorPlates(house, floorId);
  const walls = wallPieces(house, floorId);
  const steps = stairSteps(house).filter((step) => house.stairs.some((s) => s.id === step.stairId && s.fromFloorId === floorId));
  const rooms = house.rooms.filter((room) => room.floorId === floorId);

  return (
    <figure className="plan2d__floor">
      <figcaption className="plan2d__caption">{label}</figcaption>
      <svg
        className="plan2d__svg"
        viewBox={`${viewBox.x} ${viewBox.y} ${viewBox.w} ${viewBox.h}`}
        role="img"
        aria-label={`${label}: sơ đồ kiến trúc, không hiển thị thiết bị`}
      >
        {plates.map((plate, index) => {
          const [x, z, w, d] = plate.footprint;
          const isRoom = rooms.some((room) => room.id === plate.id);
          const selected = isRoom && plate.id === selectedRoomId;
          const fill = isRoom ? FINISH_FILL[plate.finish] : "#c9a77c";
          return (
            <rect
              key={`plate-${plate.id}-${index}`}
              x={x}
              y={z}
              width={w}
              height={d}
              fill={fill}
              stroke={selected ? SELECTED_STROKE : "none"}
              strokeWidth={selected ? 0.12 : 0}
              onClick={isRoom ? () => onSelectRoom(plate.id) : undefined}
              className={isRoom ? "plan2d__room" : undefined}
            />
          );
        })}
        {steps.map((step, index) => {
          const [x, z, w, d] = step.footprint;
          return <rect key={`step-${index}`} x={x} y={z} width={w} height={d} fill="none" stroke="#9a7650" strokeWidth={0.03} />;
        })}
        {walls.map((piece, index) => {
          const rect = wallRect(piece);
          if (piece.kind === "wall") {
            return <rect key={`wall-${index}`} x={rect.x} y={rect.y} width={rect.w} height={rect.h} fill={WALL_FILL} />;
          }
          if (piece.kind === "door") {
            return <rect key={`door-${index}`} x={rect.x} y={rect.y} width={rect.w} height={rect.h} fill={DOOR_FILL} />;
          }
          if (piece.kind === "glass") {
            return (
              <rect key={`glass-${index}`} x={rect.x} y={rect.y} width={rect.w} height={rect.h} fill={GLASS_STROKE} fillOpacity={0.5} />
            );
          }
          return (
            <line
              key={`rail-${index}`}
              x1={piece.along === "x" ? piece.from : piece.line}
              y1={piece.along === "x" ? piece.line : piece.from}
              x2={piece.along === "x" ? piece.to : piece.line}
              y2={piece.along === "x" ? piece.line : piece.to}
              stroke={RAILING_STROKE}
              strokeWidth={0.06}
              strokeDasharray="0.3 0.2"
            />
          );
        })}
        {rooms.map((room) => {
          const [x, z, w, d] = room.footprint;
          const fits = room.name.length * LABEL_CHAR_M <= w - 0.4 && d >= LABEL_SIZE_M * 2;
          if (!fits) return null;
          return (
            <text
              key={`label-${room.id}`}
              x={x + w / 2}
              y={z + d / 2}
              fontSize={LABEL_SIZE_M}
              textAnchor="middle"
              dominantBaseline="middle"
              fill="#1f2937"
              pointerEvents="none"
            >
              {room.name}
            </text>
          );
        })}
      </svg>
      <ul className="plan2d__rooms" aria-label={`Không gian ở ${label.toLowerCase()}`}>
        {rooms.map((room) => (
          <li key={room.id}>
            <button
              type="button"
              className="plan2d__room-button"
              aria-pressed={room.id === selectedRoomId}
              onClick={() => onSelectRoom(room.id)}
            >
              {room.name}
              {room.kind === "outdoor" ? " (ngoài trời)" : ""}
            </button>
          </li>
        ))}
      </ul>
    </figure>
  );
}

/**
 * Plan view of the Living House. It draws the same wall, door, window and floor pieces as the 3D
 * view. It draws no controls and sends no commands.
 */
export function LivingPlan2D({ floorView, selectedRoomId, onSelectRoom }: Props) {
  const house = LIVING_HOME;
  const bounds = houseBounds(house.rooms.map((room) => room.footprint));
  const viewBox = {
    x: bounds.minX - PAD_M,
    y: bounds.minZ - PAD_M,
    w: bounds.maxX - bounds.minX + 2 * PAD_M,
    h: bounds.maxZ - bounds.minZ + 2 * PAD_M,
  };
  const shown = floorsShown(house, floorView);

  return (
    <div className="plan2d" data-testid="living-plan-2d">
      {house.floors
        .filter((floor) => shown.includes(floor.id))
        .map((floor) => (
          <FloorSvg
            key={floor.id}
            house={house}
            floorId={floor.id}
            label={floor.name}
            viewBox={viewBox}
            selectedRoomId={selectedRoomId}
            onSelectRoom={onSelectRoom}
          />
        ))}
    </div>
  );
}
