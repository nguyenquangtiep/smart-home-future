// Retest 5: the dashboard "Cần chú ý" list warns about a door lock whose fresh reported state is unlocked, for the
// roles that may see lock state. Only the lock capability's own fresh report counts (status "confirmed" for a real
// report, "simulated" for the simulator): never a pending target, a stale, offline or unknown reading, a redacted view
// or a guest. The existing items stay as they were, and a device is listed once.
import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { CapabilityView, DeviceView, Role } from "../api/types";
import { AttentionList } from "../components/AttentionList";
import { attentionItems, unlockedLockStatus } from "./attention";

function capability(overrides: Partial<CapabilityView> & Pick<CapabilityView, "kind">): CapabilityView {
  return {
    status: "simulated",
    value: null,
    source: "simulated",
    observed_at: "2026-12-16T10:00:00Z",
    pending_value: null,
    pending_command_id: null,
    quality_reason: null,
    ...overrides,
  };
}

function device(overrides: Partial<DeviceView> & Pick<DeviceView, "id" | "capabilities">): DeviceView {
  return {
    name: overrides.id,
    type: "sensor",
    room_id: "room-living",
    manufacturer: "Simulator",
    model: "sim",
    gateway: "simulator",
    placement: null,
    connectivity: "online",
    last_seen: null,
    ...overrides,
  };
}

function lock(lockCapability: Partial<CapabilityView>, overrides: Partial<DeviceView> = {}): DeviceView {
  return device({
    id: "dev-front-lock",
    name: "Khóa cửa chính",
    type: "lock",
    capabilities: [capability({ kind: "lock", ...lockCapability })],
    ...overrides,
  });
}

const staleSensor = device({
  id: "dev-living-climate",
  name: "Cảm biến phòng khách",
  capabilities: [capability({ kind: "temperature", value: 30.5, status: "stale" })],
});

const reasons = (devices: DeviceView[], role: Role) => attentionItems(devices, role).map((item) => [item.device.id, item.reason]);

describe("fresh unlocked lock state", () => {
  it("is reported for the simulator's fresh report and for a real fresh report, and says which", () => {
    expect(unlockedLockStatus(lock({ value: "unlocked", status: "simulated" }), "owner")).toBe("simulated");
    expect(unlockedLockStatus(lock({ value: "unlocked", status: "confirmed", source: "reported" }), "owner")).toBe("confirmed");
    expect(unlockedLockStatus(lock({ value: "unlocked", status: "simulated" }), "member")).toBe("simulated");
  });

  it("is not reported for a locked lock", () => {
    expect(unlockedLockStatus(lock({ value: "locked", status: "simulated" }), "owner")).toBeNull();
    expect(unlockedLockStatus(lock({ value: "locked", status: "confirmed" }), "owner")).toBeNull();
  });

  it("is never inferred from a pending command, in either direction", () => {
    // Unlocked, re-lock in flight: the report is still unlocked but the status is pending.
    const relocking = lock({ value: "unlocked", status: "pending", pending_value: "locked", pending_command_id: "c1" });
    // Locked, unlock in flight: the pending target is unlocked but nothing has reported it.
    const unlocking = lock({ value: "locked", status: "pending", pending_value: "unlocked", pending_command_id: "c2" });
    expect(unlockedLockStatus(relocking, "owner")).toBeNull();
    expect(unlockedLockStatus(unlocking, "owner")).toBeNull();
  });

  it("is not reported for a stale, unknown or offline reading", () => {
    expect(unlockedLockStatus(lock({ value: "unlocked", status: "stale" }), "owner")).toBeNull();
    expect(unlockedLockStatus(lock({ value: "unlocked", status: "unknown" }), "owner")).toBeNull();
    expect(unlockedLockStatus(lock({ value: "unlocked", status: "offline" }, { connectivity: "offline" }), "owner")).toBeNull();
    // A device marked offline never warns, whatever its capability status says.
    expect(unlockedLockStatus(lock({ value: "unlocked", status: "simulated" }, { connectivity: "offline" }), "owner")).toBeNull();
  });

  it("is never reported to a guest, even when a fixture hands the guest an unredacted reading", () => {
    expect(unlockedLockStatus(lock({ value: "unlocked", status: "simulated" }), "guest")).toBeNull();
    expect(unlockedLockStatus(lock({ value: "unlocked", status: "confirmed" }), "guest")).toBeNull();
  });

  it("reads the lock capability itself, not the device's first capability or another kind", () => {
    const lockSecond = device({
      id: "dev-gate",
      type: "lock",
      capabilities: [capability({ kind: "power", value: 3 }), capability({ kind: "lock", value: "unlocked" })],
    });
    expect(unlockedLockStatus(lockSecond, "owner")).toBe("simulated");
    const notALock = device({ id: "dev-x", capabilities: [capability({ kind: "hvac_mode", value: "unlocked" })] });
    expect(unlockedLockStatus(notALock, "owner")).toBeNull();
  });

  it("is not reported for a redacted lock without a lock reading", () => {
    expect(unlockedLockStatus(device({ id: "dev-front-lock", type: "lock", capabilities: [] }), "owner")).toBeNull();
  });
});

describe("the attention list", () => {
  it("adds the unlocked lock first and keeps the existing items", () => {
    expect(reasons([staleSensor, lock({ value: "unlocked" })], "owner")).toEqual([
      ["dev-front-lock", "unlocked"],
      ["dev-living-climate", "stale"],
    ]);
    expect(reasons([staleSensor, lock({ value: "unlocked" })], "member")).toEqual([
      ["dev-front-lock", "unlocked"],
      ["dev-living-climate", "stale"],
    ]);
  });

  it("lists a locked lock nowhere and keeps the stale sensors only", () => {
    expect(reasons([staleSensor, lock({ value: "locked" })], "owner")).toEqual([["dev-living-climate", "stale"]]);
  });

  it("lists a lock once: a re-lock in flight shows the existing pending item, not a second warning", () => {
    const relocking = lock({ value: "unlocked", status: "pending", pending_value: "locked", pending_command_id: "c1" });
    expect(reasons([relocking], "owner")).toEqual([["dev-front-lock", "pending"]]);
  });

  it("keeps the existing stale and offline items for a lock that is not fresh", () => {
    expect(reasons([lock({ value: "unlocked", status: "stale" })], "owner")).toEqual([["dev-front-lock", "stale"]]);
    expect(reasons([lock({ value: "unlocked", status: "offline" }, { connectivity: "offline" })], "owner")).toEqual([
      ["dev-front-lock", "offline"],
    ]);
  });

  it("drops the warning once the lock reports locked again", () => {
    expect(reasons([lock({ value: "unlocked" })], "owner")).toEqual([["dev-front-lock", "unlocked"]]);
    expect(reasons([lock({ value: "locked" })], "owner")).toEqual([]);
  });

  it("shows a guest no lock-state item from an unredacted fixture, pending or not, and keeps the guest's other items", () => {
    const pending = lock({ value: "locked", status: "pending", pending_value: "unlocked", pending_command_id: "c2" });
    expect(reasons([staleSensor, lock({ value: "unlocked" })], "guest")).toEqual([["dev-living-climate", "stale"]]);
    expect(reasons([pending], "guest")).toEqual([]);
    // Connectivity is not private: an offline lock is still listed as offline for a guest.
    expect(reasons([device({ id: "dev-front-lock", type: "lock", capabilities: [], connectivity: "offline" })], "guest")).toEqual([
      ["dev-front-lock", "offline"],
    ]);
  });
});

describe("the rendered warning", () => {
  const roomName = () => "Phòng khách";
  const noop = () => undefined;

  it("names the lock, its room and the unlocked state in Vietnamese, marked as simulated when it is", () => {
    const html = renderToStaticMarkup(
      <AttentionList items={attentionItems([lock({ value: "unlocked" })], "owner")} roomName={roomName} onOpen={noop} />,
    );
    expect(html).toContain("Cần chú ý (1)");
    expect(html).toContain("attention__item--unlocked");
    expect(html).toContain("Khóa cửa chính");
    expect(html).toContain("Phòng khách");
    expect(html).toContain("Đã mở khóa · Giả lập");
    expect(html).toContain("Mở chi tiết để khóa");
  });

  it("writes a real fresh report without the simulated mark", () => {
    const html = renderToStaticMarkup(
      <AttentionList
        items={attentionItems([lock({ value: "unlocked", status: "confirmed", source: "reported" })], "member")}
        roomName={roomName}
        onOpen={noop}
      />,
    );
    expect(html).toContain("Đã mở khóa");
    expect(html).not.toContain("Giả lập");
  });

  it("renders the existing item unchanged and nothing at all when the list is empty", () => {
    const html = renderToStaticMarkup(<AttentionList items={attentionItems([staleSensor], "owner")} roomName={roomName} onOpen={noop} />);
    expect(html).toContain("badge--stale");
    expect(html).toContain("Số liệu cũ");
    expect(html).not.toContain("attention__item--unlocked");
    expect(renderToStaticMarkup(<AttentionList items={[]} roomName={roomName} onOpen={noop} />)).toBe("");
  });

  it("renders no lock warning for a guest given an unredacted reading", () => {
    const html = renderToStaticMarkup(
      <AttentionList items={attentionItems([lock({ value: "unlocked" })], "guest")} roomName={roomName} onOpen={noop} />,
    );
    expect(html).toBe("");
  });
});
