import { describe, expect, it } from "vitest";
import { HOUSE_FURNITURE } from "./livingFurnishing";

// The shower screens are the only glass pieces that the 3D view leaves out while their own room is inspected.
// Each screen is 1.9 m tall and fills the eye-level frame of its bathroom, so the flag is set on exactly these two.
describe("shower screens during room inspection", () => {
  const flagged = HOUSE_FURNITURE.flatMap((item) => item.primitives).filter((primitive) => primitive.inspectionHidden === true);

  it("flags exactly the two shower glass screens", () => {
    expect(flagged.map((primitive) => primitive.id).sort()).toEqual(["wcg-shower-glass", "wcu-shower-glass"]);
  });

  it("flags only screens of the bathrooms they stand in", () => {
    expect(flagged.map((primitive) => primitive.roomId).sort()).toEqual(["lh-wc-ground", "lh-wc-upper"]);
  });
});
