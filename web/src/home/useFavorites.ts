import { useState } from "react";
import type { DeviceView } from "../api/types";
import { resolveFavorites } from "./quickControl";

function storageKey(homeId: string): string {
  return `smarthome.favorites.${homeId}`;
}

/** Pinned devices for this browser. Storage can be unavailable (private mode): then pins last for the visit. */
export function useFavorites(homeId: string, devices: DeviceView[]) {
  const [stored, setStored] = useState<string | null>(() => {
    try {
      return window.localStorage.getItem(storageKey(homeId));
    } catch {
      return null;
    }
  });
  const favorites = resolveFavorites(stored, devices);

  const toggle = (deviceId: string) => {
    const next = favorites.includes(deviceId) ? favorites.filter((id) => id !== deviceId) : [...favorites, deviceId];
    const value = JSON.stringify(next);
    try {
      window.localStorage.setItem(storageKey(homeId), value);
    } catch {
      // Not persisted: the pin still applies for this visit.
    }
    setStored(value);
  };

  return { favorites, toggle };
}
