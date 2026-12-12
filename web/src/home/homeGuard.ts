import type { CommandRecord, HomeResponse } from "../api/types";

/**
 * Stale-response guard. A REST or realtime answer may change the open home only when it names
 * that home. The provider is also remounted for every home (see App.tsx), so this is a second line
 * of defence: it still holds if a response arrives late, or if a payload names another home.
 */
export function belongsToHome(record: Pick<CommandRecord, "home_id">, homeId: string): boolean {
  return record.home_id === homeId;
}

/** Keeps only the command records that belong to the home being shown. */
export function recordsForHome(records: readonly CommandRecord[], homeId: string): CommandRecord[] {
  return records.filter((record) => belongsToHome(record, homeId));
}

/** A home response is accepted only when it describes the home that was requested. */
export function responseForHome(response: HomeResponse, homeId: string): HomeResponse | null {
  return response.home.id === homeId ? response : null;
}
