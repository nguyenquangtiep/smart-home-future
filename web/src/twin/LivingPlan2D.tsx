import { houseBounds } from "./cameraViews";
import { type FloorView, floorsShown } from "./housePreview";
import { LIVING_HOME, type HouseConfig } from "./houseModel";
import { floorPlates, stairSteps, wallPieces, type WallPiece } from "./livingGeometry";
import { WALL_THICKNESS } from "./layout";
import { FINISH_COLOR, NEUTRAL, PLAN, STAIR_COLOR, SELECTED_STROKE } from "./livingPalette";
import { furniturePlanShapes } from "./livingFurnishing";
import { MARKER_COLOUR, type SceneMarker } from "./livingMarkers";

const PAD_M = 0.8;
/** Approximate width of one label character in metres at the label size used below. */
const LABEL_CHAR_M = 0.27;
const LABEL_SIZE_M = 0.34;
/** Room labels sit in the top-left corner, inside the wall, so furniture in the middle of a room does not hide them. */
const LABEL_INSET_M = 0.22;
/** A white halo keeps a label legible over a piece of furniture that crosses it. */
const LABEL_HALO = "#FFFFFF";

interface Props {
  floorView: FloorView;
  selectedRoomId: string | null;
  onSelectRoom: (roomId: string) => void;
  /** Device markers from the backend binding. Empty when Living Home is only a preview. */
  markers?: readonly SceneMarker[];
  onSelectMarker?: (deviceId: string) => void;
}

function floorOfRoom(roomId: string): string | undefined {
  return LIVING_HOME.rooms.find((room) => room.id === roomId)?.floorId;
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
  markers,
  onSelectMarker,
}: {
  house: HouseConfig;
  floorId: string;
  label: string;
  viewBox: { x: number; y: number; w: number; h: number };
  selectedRoomId: string | null;
  onSelectRoom: (roomId: string) => void;
  markers: readonly SceneMarker[];
  onSelectMarker: ((deviceId: string) => void) | undefined;
}) {
  const plates = floorPlates(house, floorId);
  const walls = wallPieces(house, floorId);
  const steps = stairSteps(house).filter((step) => house.stairs.some((s) => s.id === step.stairId && s.fromFloorId === floorId));
  const rooms = house.rooms.filter((room) => room.floorId === floorId);
  const furniture = furniturePlanShapes(house, floorId);
  const floorMarkers = markers.filter((marker) => floorOfRoom(marker.roomId) === floorId);
  const interactive = onSelectMarker !== undefined && floorMarkers.length > 0;

  return (
    <figure className="plan2d__floor">
      <figcaption className="plan2d__caption">{label}</figcaption>
      <svg
        className="plan2d__svg"
        viewBox={`${viewBox.x} ${viewBox.y} ${viewBox.w} ${viewBox.h}`}
        role={interactive ? "group" : "img"}
        aria-label={interactive ? `${label}: sơ đồ có điểm thiết bị` : `${label}: sơ đồ kiến trúc, không hiển thị thiết bị`}
      >
        {plates.map((plate, index) => {
          const [x, z, w, d] = plate.footprint;
          const isRoom = rooms.some((room) => room.id === plate.id);
          const selected = isRoom && plate.id === selectedRoomId;
          const fill = isRoom ? FINISH_COLOR[plate.finish] : STAIR_COLOR;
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
          return <rect key={`step-${index}`} x={x} y={z} width={w} height={d} fill="none" stroke={PLAN.stair} strokeWidth={0.03} />;
        })}
        {furniture.map((shape) =>
          shape.kind === "rect" ? (
            <rect
              key={`furniture-${shape.id}`}
              x={shape.x}
              y={shape.z}
              width={shape.w}
              height={shape.d}
              fill={shape.color}
              stroke={NEUTRAL.darkGrey}
              strokeWidth={0.02}
            />
          ) : (
            <ellipse
              key={`furniture-${shape.id}`}
              cx={shape.x}
              cy={shape.z}
              rx={shape.rx}
              ry={shape.rz}
              fill={shape.color}
              stroke={NEUTRAL.darkGrey}
              strokeWidth={0.02}
            />
          ),
        )}
        {walls.map((piece, index) => {
          const rect = wallRect(piece);
          if (piece.kind === "wall") {
            return <rect key={`wall-${index}`} x={rect.x} y={rect.y} width={rect.w} height={rect.h} fill={PLAN.wall} />;
          }
          if (piece.kind === "door") {
            return <rect key={`door-${index}`} x={rect.x} y={rect.y} width={rect.w} height={rect.h} fill={PLAN.door} />;
          }
          if (piece.kind === "glass") {
            return (
              <rect key={`glass-${index}`} x={rect.x} y={rect.y} width={rect.w} height={rect.h} fill={PLAN.glass} fillOpacity={0.6} />
            );
          }
          return (
            <line
              key={`rail-${index}`}
              x1={piece.along === "x" ? piece.from : piece.line}
              y1={piece.along === "x" ? piece.line : piece.from}
              x2={piece.along === "x" ? piece.to : piece.line}
              y2={piece.along === "x" ? piece.line : piece.to}
              stroke={PLAN.railing}
              strokeWidth={0.06}
              strokeDasharray="0.3 0.2"
            />
          );
        })}
        {floorMarkers.map((marker) => {
          const clickable = onSelectMarker !== undefined && marker.state !== "unregistered";
          const select = () => onSelectMarker?.(marker.deviceId);
          return (
            <g
              key={`marker-${marker.deviceId}`}
              className="plan2d__marker"
              role={clickable ? "button" : undefined}
              tabIndex={clickable ? 0 : undefined}
              aria-label={clickable ? `${marker.label}: ${marker.stateLabel}. ${marker.valueLabel}` : undefined}
              aria-disabled={clickable ? undefined : true}
              onClick={clickable ? select : undefined}
              onKeyDown={
                clickable
                  ? (event) => {
                      if (event.key === "Enter" || event.key === " ") {
                        event.preventDefault();
                        select();
                      }
                    }
                  : undefined
              }
            >
              <circle cx={marker.at[0]} cy={marker.at[2]} r={0.2} fill={MARKER_COLOUR[marker.state]} stroke="#ffffff" strokeWidth={0.04} />
              <text
                x={marker.at[0]}
                y={marker.at[2] + 0.5}
                fontSize={0.22}
                textAnchor="middle"
                fill={PLAN.label}
                stroke={LABEL_HALO}
                strokeWidth={0.06}
                paintOrder="stroke"
                aria-hidden="true"
              >
                {marker.valueLabel}
              </text>
            </g>
          );
        })}
        {rooms.map((room) => {
          const [x, z, w, d] = room.footprint;
          const fits = room.name.length * LABEL_CHAR_M <= w - 0.4 && d >= LABEL_SIZE_M * 2;
          if (!fits) return null;
          return (
            <text
              key={`label-${room.id}`}
              x={x + LABEL_INSET_M}
              y={z + LABEL_INSET_M + LABEL_SIZE_M * 0.5}
              fontSize={LABEL_SIZE_M}
              textAnchor="start"
              dominantBaseline="middle"
              fill={PLAN.label}
              stroke={LABEL_HALO}
              strokeWidth={0.07}
              paintOrder="stroke"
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
export function LivingPlan2D({ floorView, selectedRoomId, onSelectRoom, markers = [], onSelectMarker }: Props) {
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
            markers={markers}
            onSelectMarker={onSelectMarker}
          />
        ))}
    </div>
  );
}
