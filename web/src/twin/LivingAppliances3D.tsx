// Drawn television, ceiling fan and air conditioners of the Living Home. Each one follows its confirmed power state
// (livingAppliances.ts). A stale, unknown or offline reading is drawn as "unknown", never as off. Nothing here sends a
// command or changes a state.
//
// Attachment heights are relative to the floor, so each appliance adds its room's floor elevation. The fan spins only
// while it is confirmed on and the room is shown, and only with the render pump requested from outside the render loop
// (the same pattern as the curtains). Reduced motion keeps the blades still and keeps the power light.

import { useEffect, useRef } from "react";
import { useThree } from "@react-three/fiber";
import type { Group } from "three";
import { useReducedMotion } from "./livingCurtainMotion";
import { fanAngleAfter, furnitureDrawsBody, type AirMode, type ApplianceState, type ApplianceSwitch } from "./livingAppliances";
import type { HouseConfig, RoomDef } from "./houseModel";
import { NEUTRAL } from "./livingPalette";
import { TELEVISION_SCREEN_SIZE, screenTexture } from "./livingScreenContent";
import type { Vec3 } from "./livingPrimitives";

/** Screen colour per confirmed power state. "unknown" is a dull grey, not the dark of "off". */
const SCREEN_COLOUR: Readonly<Record<ApplianceSwitch, string>> = { on: "#7fb6ff", off: "#06080f", unknown: "#262b36" };
/** Status light colour of an air conditioner per confirmed operating mode. */
const MODE_LIGHT: Readonly<Record<AirMode, string>> = { cool: "#38bdf8", dry: "#f59e0b", fan_only: "#a3e635", auto: "#c084fc" };
const LIGHT_OFF = "#374151";
const LIGHT_UNKNOWN = "#6b7280";
const LIGHT_ON_NO_MODE = "#e5e7eb";
const FAN_LIGHT: Readonly<Record<ApplianceSwitch, string>> = { on: "#86efac", off: "#374151", unknown: "#6b7280" };

/** Small local glow of the screen, in candela like the room lights (livingLights.ts). Zero when the TV is not on. */
const SCREEN_GLOW_CANDELA = 3;
/** Size of the air-conditioner body. Same as the approved living-room unit (livingFurniture.ts, part "ac-body"). */
const AC_BODY_SIZE: Vec3 = [0.22, 0.26, 0.9];
const STATUS_STRIP_THICKNESS = 0.01;

interface Props {
  house: HouseConfig;
  appliances: readonly ApplianceState[];
  /** Rooms on the floors on screen. An appliance in any other room is hidden. */
  visibleRooms: ReadonlySet<string>;
}

function roomOf(house: HouseConfig, roomId: string): RoomDef | undefined {
  return house.rooms.find((room) => room.id === roomId);
}

function floorElevationOf(house: HouseConfig, room: RoomDef): number {
  return house.floors.find((floor) => floor.id === room.floorId)?.elevation ?? 0;
}

export function LivingAppliances3D({ house, appliances, visibleRooms }: Props) {
  return (
    <>
      {appliances.map((appliance) => {
        const room = roomOf(house, appliance.roomId);
        if (room === undefined) return null;
        const [x, y, z] = appliance.at;
        const at: Vec3 = [x, y + floorElevationOf(house, room), z];
        const shown = visibleRooms.has(appliance.roomId);
        switch (appliance.kind) {
          case "television":
            return <Television key={appliance.deviceId} at={at} power={appliance.power} shown={shown} />;
          case "fan":
            return <CeilingFan key={appliance.deviceId} at={at} power={appliance.power} shown={shown} />;
          case "air-conditioner":
            return <AirConditioner key={appliance.deviceId} at={at} drawBody={!furnitureDrawsBody(appliance.roomId)} power={appliance.power} mode={appliance.mode} shown={shown} />;
        }
      })}
    </>
  );
}

/** The screen lies on the room side of the TV body (the body is thin along x), facing west into the room. Only a confirmed
 *  on screen shows the picture (livingScreenContent.ts); off stays dark and unknown stays grey. */
function Television({ at, power, shown }: { at: Vec3; power: ApplianceSwitch; shown: boolean }) {
  const [x, y, z] = at;
  const [width, height] = TELEVISION_SCREEN_SIZE;
  return (
    <group visible={shown}>
      <mesh position={[x - 0.03, y, z]} rotation={[0, -Math.PI / 2, 0]}>
        <planeGeometry args={[width, height]} />
        {/* Keyed by power: switching between a picture and a plain colour needs a fresh material, or the picture is not bound. */}
        <meshBasicMaterial key={power} color={power === "on" ? "#ffffff" : SCREEN_COLOUR[power]} map={power === "on" ? screenTexture() : null} toneMapped={false} />
      </mesh>
      <pointLight position={[x - 0.3, y, z]} color="#9fc4ff" intensity={power === "on" ? SCREEN_GLOW_CANDELA : 0} distance={2.5} decay={2} />
    </group>
  );
}

const BLADE_COUNT = 3;
const BLADE_RADIUS = 0.42;

function CeilingFan({ at, power, shown }: { at: Vec3; power: ApplianceSwitch; shown: boolean }) {
  const groupRef = useRef<Group>(null);
  const invalidate = useThree((state) => state.invalidate);
  const angle = useRef(0);
  const reducedMotion = useReducedMotion();

  // Spins only while confirmed on, shown and not reduced-motion. The pump stops when any of these change, so an idle
  // or reduced-motion fan adds no frames.
  useEffect(() => {
    if (power !== "on" || !shown || reducedMotion) return;
    let frameId = 0;
    let last = performance.now();
    const pump = () => {
      const now = performance.now();
      angle.current = fanAngleAfter(angle.current, (now - last) / 1000, "on");
      last = now;
      if (groupRef.current !== null) groupRef.current.rotation.y = angle.current;
      invalidate();
      frameId = window.requestAnimationFrame(pump);
    };
    frameId = window.requestAnimationFrame(pump);
    return () => window.cancelAnimationFrame(frameId);
  }, [power, shown, reducedMotion, invalidate]);

  const [x, y, z] = at;
  return (
    <group ref={groupRef} position={[x, y, z]} visible={shown}>
      <mesh>
        <cylinderGeometry args={[0.05, 0.05, 0.06, 12]} />
        <meshStandardMaterial color={NEUTRAL.darkGrey} />
      </mesh>
      {Array.from({ length: BLADE_COUNT }, (_, index) => {
        const theta = (index * 2 * Math.PI) / BLADE_COUNT;
        return (
          <mesh key={index} position={[Math.sin(theta) * BLADE_RADIUS, -0.02, Math.cos(theta) * BLADE_RADIUS]} rotation={[0, theta, 0]}>
            <boxGeometry args={[0.12, 0.02, 0.84]} />
            <meshStandardMaterial color={NEUTRAL.ceilingWhite} roughness={0.6} />
          </mesh>
        );
      })}
      <mesh position={[0, -0.05, 0]}>
        <sphereGeometry args={[0.035, 10, 8]} />
        <meshBasicMaterial color={FAN_LIGHT[power]} toneMapped={false} />
      </mesh>
    </group>
  );
}

/** The status strip is a thin light on the room-side face of the unit. The body is drawn here only where the furniture
 *  draws none. The strip shows the confirmed mode; the temperature is not drawn on the unit (drawer and plan show it). */
function AirConditioner({ at, drawBody, power, mode, shown }: { at: Vec3; drawBody: boolean; power: ApplianceSwitch; mode: AirMode | null; shown: boolean }) {
  const [x, y, z] = at;
  const light = power === "on" ? (mode === null ? LIGHT_ON_NO_MODE : MODE_LIGHT[mode]) : power === "off" ? LIGHT_OFF : LIGHT_UNKNOWN;
  const roomFaceX = x - AC_BODY_SIZE[0] / 2;
  return (
    <group visible={shown}>
      {drawBody && (
        <mesh position={at}>
          <boxGeometry args={AC_BODY_SIZE} />
          <meshStandardMaterial color={NEUTRAL.ceilingWhite} roughness={0.5} />
        </mesh>
      )}
      <mesh position={[roomFaceX - STATUS_STRIP_THICKNESS / 2 - 0.002, y - 0.05, z]}>
        <boxGeometry args={[STATUS_STRIP_THICKNESS, 0.04, 0.5]} />
        <meshBasicMaterial color={light} toneMapped={false} />
      </mesh>
    </group>
  );
}
