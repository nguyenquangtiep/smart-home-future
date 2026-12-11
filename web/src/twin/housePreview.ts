// House-preview selection shared by the 2D plan and the 3D view. This is a frontend choice of which
// architectural model to show. It is not a backend home property and it changes no device data.
// Legacy Home stays the default; a stored value that is not recognised falls back to it.

import { useState } from "react";
import { LIVING_HOME, type HouseConfig, type RoomDef } from "./houseModel";

export type HouseChoice = "legacy" | "living";

/** Which floors are shown: both (overview), only the ground floor, or only the upper floor. */
export type FloorView = "overview" | "ground" | "upper";

export const HOUSE_CHOICES: readonly HouseChoice[] = ["legacy", "living"];
export const FLOOR_VIEWS: readonly FloorView[] = ["overview", "ground", "upper"];

const STORAGE_KEY = "smarthome.twin.house";

/** Maps any stored or user-supplied value to a known house choice. Unknown values give Legacy Home. */
export function parseHouseChoice(value: unknown): HouseChoice {
  return value === "living" ? "living" : "legacy";
}

export function parseFloorView(value: unknown): FloorView {
  return value === "ground" || value === "upper" ? value : "overview";
}

/** The floor ids a floor view shows. Overview shows everything. */
export function floorsShown(house: HouseConfig, view: FloorView): string[] {
  if (view === "overview") return house.floors.map((floor) => floor.id);
  const level = view === "ground" ? 0 : 1;
  return house.floors.filter((floor) => floor.level === level).map((floor) => floor.id);
}

/** True when a room is part of the selected view, so a room selection stays meaningful. */
export function roomVisibleInView(house: HouseConfig, roomId: string, view: FloorView): boolean {
  const room: RoomDef | undefined = house.rooms.find((candidate) => candidate.id === roomId);
  return room !== undefined && floorsShown(house, view).includes(room.floorId);
}

/** Configuration for a house choice. The legacy house is rendered from backend data, so it has none here. */
export function livingConfig(choice: HouseChoice): HouseConfig | null {
  return choice === "living" ? LIVING_HOME : null;
}

function readStored(): HouseChoice {
  try {
    return parseHouseChoice(window.localStorage.getItem(STORAGE_KEY));
  } catch {
    // Storage can be unavailable (private mode): the choice then lasts for this visit only.
    return "legacy";
  }
}

/** The house choice for this browser. Switching is local and never touches the backend home. */
export function useHouseChoice(): [HouseChoice, (choice: HouseChoice) => void] {
  const [choice, setChoice] = useState<HouseChoice>(readStored);
  const update = (next: HouseChoice) => {
    try {
      window.localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // Not persisted: the choice still applies for this visit.
    }
    setChoice(next);
  };
  return [choice, update];
}
