// Camera presets for the Living House. Pure data so that the tests can check them against the house.
import type { CameraPose } from "./cameraViews";

/** Eye-level pose inside the living room, facing the sofa from the east side; the TV wall stays behind the camera. */
export const EYE_POSE: CameraPose = { position: [7.5, 1.3, 2.3], target: [3.7, 0.95, 1.9] };

/** Vertical field of view of the eye-level view, in degrees. Wide enough for the room, narrow enough to avoid distortion. */
export const EYE_FOV = 60;
