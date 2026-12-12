// Camera presets for the Living House. Pure data, so the tests can check each preset against the house.
// The eye-level preset matches the approved reference composition; the others are inspection views used to
// check geometry and materials up close. None of them changes device state.
import type { CameraPose } from "./cameraViews";

export type LivingCameraId = "reference" | "sofa" | "floor" | "window" | "table" | "wall" | "overview";

export interface LivingCameraPreset {
  id: LivingCameraId;
  /** Label shown in the inspection control (Vietnamese). */
  label: string;
  pose: CameraPose;
  /** Vertical field of view, in degrees. */
  fov: number;
  /** Near and far clipping planes, in metres. */
  near: number;
  far: number;
}

/** Eye-level pose inside the living room, facing the sofa from the east side; the TV wall stays behind the camera. */
export const EYE_POSE: CameraPose = { position: [7.5, 1.3, 2.3], target: [3.7, 0.95, 1.9] };

export const LIVING_CAMERA_PRESETS: Readonly<Record<LivingCameraId, LivingCameraPreset>> = {
  reference: { id: "reference", label: "Ngang mắt (tham chiếu)", pose: EYE_POSE, fov: 60, near: 0.1, far: 60 },
  sofa: {
    id: "sofa",
    label: "Sofa gần",
    pose: { position: [6.6, 1.05, 0.9], target: [4.2, 0.55, 2.4] },
    fov: 50,
    near: 0.05,
    far: 60,
  },
  floor: {
    id: "floor",
    label: "Sàn và thảm",
    pose: { position: [6.9, 0.35, 4.6], target: [4.8, 0.05, 2.6] },
    fov: 55,
    near: 0.05,
    far: 60,
  },
  window: {
    id: "window",
    label: "Cửa sổ và rèm",
    pose: { position: [6.2, 1.3, 4.2], target: [5.6, 1.45, 0.1] },
    fov: 55,
    near: 0.05,
    far: 60,
  },
  table: {
    id: "table",
    label: "Bàn cà phê",
    pose: { position: [6.9, 0.9, 3.5], target: [5.6, 0.45, 2.6] },
    fov: 50,
    near: 0.05,
    far: 60,
  },
  wall: {
    id: "wall",
    label: "Tường tivi và điều hòa",
    pose: { position: [3.7, 1.35, 3.6], target: [7.8, 1.35, 3.6] },
    fov: 55,
    near: 0.05,
    far: 60,
  },
  overview: {
    id: "overview",
    label: "Tổng quan rộng",
    pose: { position: [8.4, 2.8, 6.6], target: [4.8, 0.9, 2.2] },
    fov: 55,
    near: 0.1,
    far: 80,
  },
};

/** Presets shown in the inspection control, in display order. */
export const INSPECTION_PRESET_ORDER: readonly LivingCameraId[] = ["sofa", "floor", "window", "table", "wall", "overview"];
