import { useState } from "react";
import type { DeviceView } from "../api/types";
import { resolveFavorites } from "./quickControl";

function storageKey(scope: string): string {
  return `smarthome.favorites.${scope}`;
}

/**
 * Pinned devices for this browser, kept per scope (the signed-in user and home), so pins of one
 * account are never shown to another. Storage can be unavailable (private mode): then pins last
 * for the visit.
 */
export function useFavorites(scope: string, devices: DeviceView[]) {
  const [stored, setStored] = useState<string | null>(() => {
    try {
      return window.localStorage.getItem(storageKey(scope));
    } catch {
      return null;
    }
  });
  const favorites = resolveFavorites(stored, devices);

  const toggle = (deviceId: string) => {
    const next = favorites.includes(deviceId) ? favorites.filter((id) => id !== deviceId) : [...favorites, deviceId];
    const value = JSON.stringify(next);
    try {
      window.localStorage.setItem(storageKey(scope), value);
    } catch {
      // Not persisted: the pin still applies for this visit.
    }
    setStored(value);
  };

  return { favorites, toggle };
}
