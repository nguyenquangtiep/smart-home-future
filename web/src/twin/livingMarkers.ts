// Plain data for the device markers of the Living House. The 2D plan and the 3D scene draw these markers and report a
// click by device id. They read no device view, no command and no API, so a marker can never send a command itself.
// Colour alone never carries the state: every state also has a text label, used for the accessible name.

import type { Vec3 } from "./livingPrimitives";
import { floorElevationOfRoom, type HouseConfig } from "./houseModel";

/**
 * Confirmed by the backend, pending, waiting for owner approval, denied by policy or permission, cancelled, expired,
 * failed, outcome not verified, offline, stale, unknown, or not registered. The command states stay apart from the
 * confirmed device state: a denied or cancelled command never changes the marker of a confirmed device.
 */
export type MarkerState =
  | "confirmed"
  | "pending"
  | "approval"
  | "denied"
  | "cancelled"
  | "expired"
  | "failed"
  | "unverified"
  | "offline"
  | "stale"
  | "unknown"
  | "unregistered";

export interface SceneMarker {
  deviceId: string;
  roomId: string;
  at: Vec3;
  /** Vietnamese device name, from the contract. */
  label: string;
  state: MarkerState;
  stateLabel: string;
  /** The value the backend reported, for example "Bật" or "Đã khóa". A pending value is shown with its target. */
  valueLabel: string;
}

/**
 * Where a marker is drawn in the scene. The contract stores its height relative to the floor of its room, so the
 * floor elevation of that room is added here. The 2D plan uses only the horizontal position and does not call this.
 */
export function markerScenePosition(house: HouseConfig, marker: { readonly at: Vec3; readonly roomId: string }): Vec3 {
  const [x, y, z] = marker.at;
  return [x, y + floorElevationOfRoom(house, marker.roomId), z];
}

/** Every state, in the order the legend shows them. */
export const MARKER_STATES: readonly MarkerState[] = [
  "confirmed",
  "pending",
  "approval",
  "denied",
  "cancelled",
  "expired",
  "failed",
  "unverified",
  "offline",
  "stale",
  "unknown",
  "unregistered",
];

export const MARKER_LABEL: Readonly<Record<MarkerState, string>> = {
  confirmed: "Đã xác nhận (mô phỏng)",
  pending: "Đang chờ xác minh",
  approval: "Cần chủ nhà xác nhận",
  denied: "Không được phép",
  cancelled: "Đã hủy lệnh",
  expired: "Hết hạn phê duyệt",
  failed: "Lệnh gần nhất thất bại",
  unverified: "Chưa xác minh kết quả",
  offline: "Mất kết nối",
  stale: "Trạng thái cũ",
  unknown: "Chưa rõ trạng thái",
  unregistered: "Chưa đăng ký với máy chủ",
};

/** Restrained signal colours. They mark state only; the house materials are not recoloured. */
export const MARKER_COLOUR: Readonly<Record<MarkerState, string>> = {
  confirmed: "#4f8a6b",
  pending: "#c9a227",
  approval: "#3b6ea8",
  denied: "#7a4a6e",
  cancelled: "#6f7a84",
  expired: "#a8855a",
  failed: "#b3412e",
  unverified: "#6b5fa0",
  offline: "#5f6368",
  stale: "#8f7a3a",
  unknown: "#9aa0a6",
  unregistered: "#d0d3d4",
};

/**
 * How device markers are shown. "all" draws every marker; "smart" (the default) draws only what needs attention, the
 * selected device and room, and hides confirmed markers in the room being inspected; "hidden" draws none. The mode
 * changes presentation only: it never sends a command, and attention states are reported in text whatever the mode.
 */
export type MarkerDisplay = "all" | "smart" | "hidden";
export const MARKER_DISPLAY_DEFAULT: MarkerDisplay = "smart";
export const MARKER_DISPLAY_LABEL: Readonly<Record<MarkerDisplay, string>> = {
  all: "Hiện tất cả",
  smart: "Thông minh",
  hidden: "Ẩn điểm đánh dấu",
};

/** States that need the owner's attention. Their markers stay visible in every mode except hidden, and are counted in text. */
const ATTENTION_STATES: ReadonlySet<MarkerState> = new Set<MarkerState>([
  "pending",
  "approval",
  "denied",
  "cancelled",
  "expired",
  "failed",
  "unverified",
  "offline",
  "stale",
  "unknown",
]);

export interface MarkerFocus {
  /** Room chosen on the plan or in the room selector, or null. */
  roomId: string | null;
  /** Device chosen for focus or in the drawer, or null. */
  deviceId: string | null;
  /** True while an eye-level room or device view is open; its room's confirmed markers would cover the devices. */
  inspectingRoomId: string | null;
}

export function needsAttention(marker: Pick<SceneMarker, "state">): boolean {
  return ATTENTION_STATES.has(marker.state);
}

/** Whether one marker is drawn in the given mode. Pure: the page and the scene call it with the same inputs. */
export function markerIsVisible(marker: SceneMarker, display: MarkerDisplay, focus: MarkerFocus): boolean {
  if (display === "all") return true;
  if (display === "hidden") return false;
  if (needsAttention(marker) || marker.deviceId === focus.deviceId) return true;
  if (focus.inspectingRoomId !== null) return false;
  return marker.roomId === focus.roomId;
}

/** Number of markers that need attention, shown as text so a hidden marker never hides a warning. */
export function attentionCount(markers: readonly SceneMarker[]): number {
  return markers.filter(needsAttention).length;
}
