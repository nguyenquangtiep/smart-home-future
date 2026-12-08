import { describe, expect, it } from "vitest";
import type { DeviceView } from "../api/types";
import {
  applyMessage,
  connectionLost,
  connectionOpened,
  createStreamCache,
  type StreamCache,
} from "./streamCache";

const HOME = "home-demo";
const STREAM = "00000000-0000-4000-8000-000000000001";

function device(id: string, value: boolean): DeviceView {
  return {
    id,
    name: id,
    type: "light",
    room_id: "room-living",
    manufacturer: "Simulator",
    model: "sim",
    gateway: "simulator",
    placement: null,
    connectivity: "online",
    last_seen: null,
    capabilities: [
      {
        kind: "on_off",
        status: "simulated",
        value,
        source: "simulated",
        observed_at: null,
        pending_value: null,
        pending_command_id: null,
        quality_reason: null,
      },
    ],
  };
}

function snapshot(seq: number, devices: DeviceView[] = [device("dev-a", false)]) {
  return {
    schema_version: 1,
    type: "snapshot",
    home_id: HOME,
    stream_id: STREAM,
    seq,
    emitted_at: "2026-12-08T00:00:00Z",
    data: { config_version: 1, generated_at: "2026-12-08T00:00:00Z", devices, active_commands: [], alerts: [] },
  };
}

function deviceEvent(seq: number, value: boolean, home = HOME, stream = STREAM) {
  return {
    schema_version: 1,
    type: "device.view",
    home_id: home,
    stream_id: stream,
    seq,
    emitted_at: "2026-12-08T00:00:01Z",
    data: { device: device("dev-a", value) },
  };
}

function live(): StreamCache {
  return applyMessage(createStreamCache(HOME), snapshot(5)).cache;
}

describe("streamCache", () => {
  it("accepts a snapshot as the first message and marks the stream live", () => {
    const { cache, result } = applyMessage(createStreamCache(HOME), snapshot(5));
    expect(result).toBe("snapshot");
    expect(cache.state).toBe("live");
    expect(cache.seq).toBe(5);
    expect(cache.devices["dev-a"]?.capabilities[0]?.value).toBe(false);
  });

  it("applies the next sequence number only", () => {
    const { cache, result } = applyMessage(live(), deviceEvent(6, true));
    expect(result).toBe("applied");
    expect(cache.seq).toBe(6);
    expect(cache.devices["dev-a"]?.capabilities[0]?.value).toBe(true);
  });

  it("ignores duplicates without changing state", () => {
    const first = applyMessage(live(), deviceEvent(6, true)).cache;
    const again = applyMessage(first, deviceEvent(6, false));
    expect(again.result).toBe("duplicate");
    expect(again.cache.devices["dev-a"]?.capabilities[0]?.value).toBe(true);
  });

  it("desynchronizes on a sequence gap and stops applying", () => {
    const { cache, result } = applyMessage(live(), deviceEvent(8, true));
    expect(result).toBe("desync");
    expect(cache.reason).toBe("SEQ_GAP");
    expect(applyMessage(cache, deviceEvent(6, true)).result).toBe("ignored");
  });

  it("desynchronizes on another home or another stream", () => {
    expect(applyMessage(live(), deviceEvent(6, true, "home-other")).cache.reason).toBe("WRONG_HOME");
    const other = "00000000-0000-4000-8000-000000000002";
    expect(applyMessage(live(), deviceEvent(6, true, HOME, other)).cache.reason).toBe("STREAM_CHANGED");
  });

  it("refuses an event before the snapshot", () => {
    const { cache, result } = applyMessage(createStreamCache(HOME), deviceEvent(6, true));
    expect(result).toBe("desync");
    expect(cache.reason).toBe("EVENT_BEFORE_SNAPSHOT");
  });

  it("treats an unknown schema or type as incompatible, not as a success", () => {
    const badVersion = applyMessage(live(), { ...deviceEvent(6, true), schema_version: 2 });
    expect(badVersion.result).toBe("incompatible");
    const badType = applyMessage(live(), { ...deviceEvent(6, true), type: "command.succeeded" });
    expect(badType.result).toBe("incompatible");
  });

  it("keeps data but is not live after the connection is lost", () => {
    const offline = connectionLost(live());
    expect(offline.state).toBe("offline");
    expect(offline.devices["dev-a"]).toBeDefined();
    const reopened = connectionOpened(offline);
    expect(reopened.state).toBe("connecting");
  });

  it("drops a command from active commands once it reaches a terminal status", () => {
    const command = {
      id: "cmd-1",
      device_id: "dev-a",
      capability: "on_off",
      value: true,
      status: "dispatched",
      created_at: "2026-12-08T00:00:00Z",
      updated_at: "2026-12-08T00:00:00Z",
      reasons: [],
      verification: null,
      verified_value: null,
      confirmation_expires_at: null,
    };
    const running = applyMessage(live(), {
      schema_version: 1,
      type: "command.updated",
      home_id: HOME,
      stream_id: STREAM,
      seq: 6,
      emitted_at: "2026-12-08T00:00:01Z",
      data: { command },
    }).cache;
    expect(running.activeCommands["cmd-1"]).toBeDefined();
    const done = applyMessage(running, {
      schema_version: 1,
      type: "command.updated",
      home_id: HOME,
      stream_id: STREAM,
      seq: 7,
      emitted_at: "2026-12-08T00:00:02Z",
      data: { command: { ...command, status: "succeeded", verification: "state_match" } },
    }).cache;
    expect(done.activeCommands["cmd-1"]).toBeUndefined();
    expect(done.commandUpdates["cmd-1"]?.status).toBe("succeeded");
  });
});
