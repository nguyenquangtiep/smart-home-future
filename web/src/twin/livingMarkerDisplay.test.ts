import { describe, expect, it } from "vitest";
import { attentionCount, markerIsVisible, type MarkerFocus, type MarkerState, type SceneMarker } from "./livingMarkers";

function marker(deviceId: string, roomId: string, state: MarkerState): SceneMarker {
  return { deviceId, roomId, at: [0, 0, 0], label: deviceId, state, stateLabel: state, valueLabel: "" };
}
const nothing: MarkerFocus = { roomId: null, deviceId: null, inspectingRoomId: null };
const confirmedTv = marker("lh-tv-living", "lh-living", "confirmed");
const failedLock = marker("lh-lock-front-door", "lh-foyer", "failed");

describe("marker display modes", () => {
  it("all mode shows every marker and hidden mode shows none", () => {
    expect(markerIsVisible(confirmedTv, "all", nothing)).toBe(true);
    expect(markerIsVisible(confirmedTv, "hidden", nothing)).toBe(false);
  });

  it("smart mode hides confirmed markers when nothing is selected", () => {
    expect(markerIsVisible(confirmedTv, "smart", nothing)).toBe(false);
  });

  it("smart mode shows the markers of the selected room and the selected device", () => {
    expect(markerIsVisible(confirmedTv, "smart", { ...nothing, roomId: "lh-living" })).toBe(true);
    expect(markerIsVisible(confirmedTv, "smart", { ...nothing, deviceId: "lh-tv-living" })).toBe(true);
  });

  it("smart mode hides confirmed markers in the room being inspected, so they do not cover its devices", () => {
    expect(markerIsVisible(confirmedTv, "smart", { roomId: "lh-living", deviceId: null, inspectingRoomId: "lh-living" })).toBe(false);
  });

  it("smart mode always shows attention states, even in another room", () => {
    expect(markerIsVisible(failedLock, "smart", { ...nothing, inspectingRoomId: "lh-living" })).toBe(true);
  });

  it("counts attention states for a text warning in every mode", () => {
    expect(attentionCount([confirmedTv, failedLock])).toBe(1);
  });
});
