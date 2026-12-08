import { useMemo, useState } from "react";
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
  const [hoveredId, setHoveredId] = useState<string | null>(null);

  const hover = (deviceId: string | null) => {
    setHoveredId(deviceId);
    document.body.style.cursor = deviceId === null ? "" : "pointer";
  };

  return (
    <Canvas camera={{ position: [13, 12, 15], fov: 45 }} shadows={false} dpr={[1, 2]}>
      <color attach="background" args={["#0f1115"]} />
      <ambientLight intensity={0.7} />
      <directionalLight position={[6, 10, 6]} intensity={0.8} />

      {home.rooms.map((room) => {
        const [x, z, w, d] = room.footprint;
        return (
          <group key={room.id}>
            <mesh position={[x + w / 2, 0, z + d / 2]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
              <planeGeometry args={[w, d]} />
              <meshStandardMaterial color={floorColor(room.name)} />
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
        const hovered = device.id === hoveredId;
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
              onPointerOver={(event: ThreeEvent<PointerEvent>) => {
                event.stopPropagation();
                hover(device.id);
              }}
              onPointerOut={() => hover(null)}
              scale={selected || hovered ? 1.3 : 1}
            >
              <sphereGeometry args={[0.13, 20, 20]} />
              <meshStandardMaterial color={color} emissive={lit ? "#fde68a" : "#000000"} emissiveIntensity={lit ? 0.9 : 0} />
            </mesh>
            {(selected || hovered) && (
              <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.12, 0]}>
                <ringGeometry args={[0.2, 0.26, 32]} />
                <meshBasicMaterial color={selected ? "#60a5fa" : "#e5e7eb"} transparent opacity={0.85} />
              </mesh>
            )}
            {(selected || hovered) && (
              <Html center distanceFactor={10} position={[0, 0.35, 0]} style={{ pointerEvents: "none" }}>
                <span className={`twin-label${selected ? " twin-label--selected" : ""}`}>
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

function floorColor(roomName: string): string {
  return roomName.toLowerCase().includes("khách") ? "#2f3a33" : "#2e2a3a";
}

interface FurnitureItem {
  key: string;
  position: [number, number, number];
  size: [number, number, number];
  color: string;
}

/** Simple furniture boxes for orientation only. Not device data. */
function Furniture({ rooms }: { rooms: HomeSummary["rooms"] }) {
  const items: FurnitureItem[] = rooms.flatMap((room): FurnitureItem[] => {
    const [x, z, w, d] = room.footprint;
    if (room.name.toLowerCase().includes("khách")) {
      return [
        { key: `${room.id}-rug`, position: [x + w / 2, 0.01, z + d / 2], size: [2.6, 0.02, 1.8], color: "#4d5b4f" },
        { key: `${room.id}-sofa`, position: [x + w / 2, 0.3, z + d - 0.7], size: [2.2, 0.6, 0.9], color: "#6b7280" },
        { key: `${room.id}-table`, position: [x + w / 2, 0.2, z + d / 2], size: [1.2, 0.4, 0.7], color: "#8b6f4e" },
        { key: `${room.id}-tv`, position: [x + w / 2, 0.6, z + 0.25], size: [1.6, 0.9, 0.08], color: "#111827" },
        { key: `${room.id}-tvunit`, position: [x + w / 2, 0.22, z + 0.35], size: [1.8, 0.44, 0.45], color: "#5b4636" },
      ];
    }
    return [
      { key: `${room.id}-bed`, position: [x + w / 2, 0.3, z + d / 2], size: [1.8, 0.6, 2.1], color: "#4b5563" },
      { key: `${room.id}-head`, position: [x + w / 2, 0.75, z + 0.25], size: [1.9, 0.9, 0.12], color: "#5b4636" },
      { key: `${room.id}-wardrobe`, position: [x + w - 0.45, 0.95, z + d / 2], size: [0.8, 1.9, 1.6], color: "#5b4636" },
      { key: `${room.id}-night`, position: [x + 0.35, 0.3, z + 0.5], size: [0.5, 0.6, 0.5], color: "#6b5843" },
    ];
  });
  return (
    <>
      {items.map((item) => (
        <mesh key={item.key} position={item.position}>
          <boxGeometry args={item.size} />
          <meshStandardMaterial color={item.color} />
        </mesh>
      ))}
    </>
  );
}
