// Keeps the confirmed curtain closures for the Living Home scene. The rule lives in livingDevices.ts
// (heldCurtainClosures), where it is tested without a renderer. This hook only holds the previous result between
// renders, so a pending or failed command leaves a curtain where it was.

import { useMemo, useRef } from "react";
import type { DeviceView } from "../api/types";
import { heldCurtainClosures, type LivingDeviceBinding } from "./livingDevices";

export function useConfirmedCurtainClosures(
  bindings: readonly LivingDeviceBinding[],
  devices: readonly DeviceView[],
  livingActive: boolean,
): ReadonlyMap<string, number> {
  const held = useRef<ReadonlyMap<string, number>>(new Map());
  return useMemo(() => {
    held.current = heldCurtainClosures(held.current, bindings, devices, livingActive);
    return held.current;
  }, [bindings, devices, livingActive]);
}
