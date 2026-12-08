import { useMemo } from "react";
import { Canvas, type ThreeEvent } from "@react-three/fiber";
import { Html, OrbitControls } from "@react-three/drei";
import type { DeviceView, HomeSummary } from "../api/types";
import { primaryCapability, capabilityText } from "../home/deviceView";

const WALL_HEIGHT = 2.6;
const WALL_THICKNESS = 0.12;

/** Marker colors come from the backend status, never from a command that was just sent. */
const STATUS_COLOR: Record<string, string> = {
  confirmed: "#15803d",
  simulated: "#6d28d9",
  pending: "#b45309",
  stale: "#4b5563",
  unknown: "#6b7280",
  offline: "#b91c1c",
};

export function markerColor(device: DeviceView): string {
  if (device.connectivity === "offline") return STATUS_COLOR.offline ?? "#b91c1c";
  const main = primaryCapability(device);
  return STATUS_COLOR[main?.status ?? "unknown"] ?? "#6b7280";
}

interface Props {
  home: HomeSummary;
  devices: DeviceView[];
  selectedId: string | null;
  onSelect: (deviceId: string) => void;
}

export function HouseScene({ home, devices, selectedId, onSelect }: Props) {
  const placed = useMemo(() => devices.filter((d) => d.placement !== null), [devices]);

  return (
    <Canvas camera={{ position: [9, 9, 12], fov: 45 }} shadows={false} dpr={[1, 2]}>
      <color attach="background" args={["#0f1115"]} />
      <ambientLight intensity={0.7} />
      <directionalLight position={[6, 10, 6]} intensity={0.8} />

      {home.rooms.map((room) => {
        const [x, z, w, d] = room.footprint;
        return (
          <group key={room.id}>
            <mesh position={[x + w / 2, 0, z + d / 2]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
              <planeGeometry args={[w, d]} />
              <meshStandardMaterial color="#2a2f3a" />
            </mesh>
            <Walls x={x} z={z} w={w} d={d} />
            <Html position={[x + w / 2, WALL_HEIGHT + 0.3, z + d / 2]} center>
              <span className="twin-label">{room.name}</span>
            </Html>
          </group>
        );
      })}

      <Furniture rooms={home.rooms} />

      {placed.map((device) => {
        const position = device.placement?.position ?? [0, 0, 0];
        const selected = device.id === selectedId;
        const color = markerColor(device);
        const main = primaryCapability(device);
        const lit = main?.kind === "on_off" && main.value === true;
        return (
          <group key={device.id} position={position}>
            <mesh
              onPointerDown={(event: ThreeEvent<PointerEvent>) => {
                event.stopPropagation();
                onSelect(device.id);
              }}
              scale={selected ? 1.4 : 1}
            >
              <sphereGeometry args={[0.13, 20, 20]} />
              <meshStandardMaterial color={color} emissive={lit ? "#fde68a" : "#000000"} emissiveIntensity={lit ? 0.9 : 0} />
            </mesh>
            {selected && (
              <Html center distanceFactor={10} position={[0, 0.35, 0]}>
                <span className="twin-label twin-label--selected">
                  {device.name}
                  {main !== undefined && `: ${capabilityText(main)}`}
                </span>
              </Html>
            )}
          </group>
        );
      })}

      <OrbitControls makeDefault enableDamping dampingFactor={0.1} minDistance={4} maxDistance={30} />
    </Canvas>
  );
}

function Walls({ x, z, w, d }: { x: number; z: number; w: number; d: number }) {
  const segments: { position: [number, number, number]; size: [number, number, number] }[] = [
    { position: [x + w / 2, WALL_HEIGHT / 2, z], size: [w, WALL_HEIGHT, WALL_THICKNESS] },
    { position: [x + w / 2, WALL_HEIGHT / 2, z + d], size: [w, WALL_HEIGHT, WALL_THICKNESS] },
    { position: [x, WALL_HEIGHT / 2, z + d / 2], size: [WALL_THICKNESS, WALL_HEIGHT, d] },
    { position: [x + w, WALL_HEIGHT / 2, z + d / 2], size: [WALL_THICKNESS, WALL_HEIGHT, d] },
  ];
  return (
    <>
      {segments.map((segment, index) => (
        <mesh key={index} position={segment.position}>
          <boxGeometry args={segment.size} />
          <meshStandardMaterial color="#8b93a7" transparent opacity={0.35} />
        </mesh>
      ))}
    </>
  );
}

interface FurnitureItem {
  key: string;
  position: [number, number, number];
  size: [number, number, number];
}

/** Simple furniture boxes for orientation only. Not device data. */
function Furniture({ rooms }: { rooms: HomeSummary["rooms"] }) {
  const items: FurnitureItem[] = rooms.flatMap((room): FurnitureItem[] => {
    const [x, z, w, d] = room.footprint;
    if (room.name.toLowerCase().includes("khách")) {
      return [
        { key: `${room.id}-sofa`, position: [x + w / 2, 0.3, z + d - 0.7], size: [2.2, 0.6, 0.9] },
        { key: `${room.id}-table`, position: [x + w / 2, 0.2, z + d / 2], size: [1.2, 0.4, 0.7] },
      ];
    }
    return [
      { key: `${room.id}-bed`, position: [x + w / 2, 0.3, z + d / 2], size: [1.8, 0.6, 2.1] },
    ];
  });
  return (
    <>
      {items.map((item) => (
        <mesh key={item.key} position={item.position}>
          <boxGeometry args={item.size} />
          <meshStandardMaterial color="#4b5563" />
        </mesh>
      ))}
    </>
  );
}
