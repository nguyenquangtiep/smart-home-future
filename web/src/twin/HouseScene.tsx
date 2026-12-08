import { useEffect, useMemo, useRef, useState, type ComponentRef, type RefObject } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Html, OrbitControls } from "@react-three/drei";
import { Vector3 } from "three";
import { Blinds, Flame, Lightbulb, Lock, Snowflake, Thermometer, Tv, type LucideIcon } from "lucide-react";
import type { DeviceView, DisplayStatus, HomeSummary } from "../api/types";
import { primaryCapability, capabilityText } from "../home/deviceView";
import { DISPLAY_STATUS_LABEL } from "../home/labels";
import { Appliances, Architecture, Furniture } from "./Apartment";
import { isLitLight } from "./deviceVisual";
import { FOV_DEGREES, houseBounds, poseFor, type CameraPose, type CameraView, type HouseBounds } from "./cameraViews";

const ICON: Record<string, LucideIcon> = {
  light: Lightbulb,
  curtain: Blinds,
  air_conditioner: Snowflake,
  tv: Tv,
  lock: Lock,
  water_heater: Flame,
  sensor: Thermometer,
};

/** Hotspot tone comes from the backend display status: a pending command is never drawn as done. */
function hotspotStatus(device: DeviceView): DisplayStatus {
  if (device.connectivity === "offline") return "offline";
  return primaryCapability(device)?.status ?? "unknown";
}

type OrbitControlsRef = ComponentRef<typeof OrbitControls>;

/**
 * Applies the requested pose: snaps to it on the first frame, then eases toward each new pose
 * (a reset, a top view, a room focus) and stops once both camera and orbit target have arrived.
 */
function CameraRig({ view, bounds, token, controlsRef }: { view: CameraView; bounds: HouseBounds; token: number; controlsRef: RefObject<OrbitControlsRef | null> }) {
  const size = useThree((state) => state.size);
  const aspect = size.height > 0 ? size.width / size.height : 1;
  const pose = useMemo<CameraPose>(() => poseFor(view, bounds, aspect), [view, bounds, aspect]);
  const goalPosition = useRef(new Vector3(...pose.position));
  const goalTarget = useRef(new Vector3(...pose.target));
  const started = useRef(false);
  const moving = useRef(true);
  useEffect(() => {
    goalPosition.current.set(...pose.position);
    goalTarget.current.set(...pose.target);
    moving.current = true;
  }, [pose, token]);
  useFrame((state, delta) => {
    const controls = controlsRef.current;
    if (controls === null) return;
    if (!started.current) {
      started.current = true;
      state.camera.position.copy(goalPosition.current);
      controls.target.copy(goalTarget.current);
      controls.update();
      return;
    }
    if (!moving.current) return;
    const k = 1 - Math.exp(-delta * 6);
    state.camera.position.lerp(goalPosition.current, k);
    controls.target.lerp(goalTarget.current, k);
    controls.update();
    const settled =
      state.camera.position.distanceTo(goalPosition.current) < 0.01 && controls.target.distanceTo(goalTarget.current) < 0.01;
    if (settled) moving.current = false;
  });
  return null;
}

interface Props {
  home: HomeSummary;
  devices: DeviceView[];
  selectedId: string | null;
  /** False while the 2D plan is shown: the canvas stays mounted but stops rendering. */
  active: boolean;
  view: CameraView;
  viewToken: number;
  onSelect: (deviceId: string) => void;
  onFocusRoom: (roomId: string) => void;
}

export function HouseScene({ home, devices, selectedId, active, view, viewToken, onSelect, onFocusRoom }: Props) {
  const footprints = useMemo(() => home.rooms.map((r) => r.footprint), [home.rooms]);
  const bounds = useMemo(() => houseBounds(footprints), [footprints]);
  const controlsRef = useRef<OrbitControlsRef>(null);
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const placed = devices.filter((d) => d.placement !== null);

  return (
    <Canvas
      camera={{ position: [12, 12, 14], fov: FOV_DEGREES, near: 0.1, far: 100 }}
      frameloop={active ? "always" : "never"}
      shadows
      dpr={[1, 2]}
      gl={{ antialias: true }}
    >
      <color attach="background" args={["#eef2f7"]} />
      <hemisphereLight args={["#ffffff", "#e2e8f0", 1.5]} />
      <directionalLight position={[-6, 6, -4]} intensity={0.5} />
      <directionalLight
        position={[6, 12, 5]}
        intensity={1.0}
        castShadow
        shadow-mapSize={[1024, 1024]}
        shadow-camera-left={-8}
        shadow-camera-right={8}
        shadow-camera-top={8}
        shadow-camera-bottom={-8}
        shadow-camera-near={1}
        shadow-camera-far={30}
        shadow-bias={-0.0005}
      />

      <Architecture rooms={home.rooms} devices={devices} />
      <Furniture rooms={home.rooms} />
      <Appliances rooms={home.rooms} devices={devices} />

      {home.rooms.map((room) => {
        const [x, z, w, d] = room.footprint;
        return (
          // Labels sit at floor level, away from ceiling and wall hotspots, in a z-band below every hotspot.
          <Html key={room.id} position={[x + w / 2, 0.2, z + d / 2]} center zIndexRange={[10, 0]}>
            <button type="button" className="room-label" onClick={() => onFocusRoom(room.id)}>
              {room.name}
            </button>
          </Html>
        );
      })}

      {placed.map((device) => {
        const position = device.placement?.position ?? [0, 0, 0];
        const Icon = ICON[device.type] ?? Thermometer;
        const selected = device.id === selectedId;
        const hovered = device.id === hoveredId;
        const status = hotspotStatus(device);
        const main = primaryCapability(device);
        const label = `${device.name}: ${main !== undefined ? capabilityText(main) : "Chưa có số liệu"}, ${DISPLAY_STATUS_LABEL[status]}`;
        return (
          <Html
            key={device.id}
            position={[position[0], position[1] + 0.25, position[2]]}
            center
            zIndexRange={selected ? [40, 31] : [30, 20]}
          >
            <button
              type="button"
              className={`hotspot hotspot--${status}${isLitLight(device) ? " hotspot--lit" : ""}${selected ? " hotspot--selected" : ""}`}
              aria-label={label}
              aria-pressed={selected}
              title={label}
              onClick={() => onSelect(device.id)}
              onPointerEnter={() => setHoveredId(device.id)}
              onPointerLeave={() => setHoveredId(null)}
              onFocus={() => setHoveredId(device.id)}
              onBlur={() => setHoveredId(null)}
            >
              <Icon size={18} aria-hidden="true" />
              {(selected || hovered) && <span className="hotspot__label">{device.name}</span>}
            </button>
          </Html>
        );
      })}

      <CameraRig view={view} bounds={bounds} token={viewToken} controlsRef={controlsRef} />
      <OrbitControls
        ref={controlsRef}
        makeDefault
        enablePan={false}
        enableDamping
        dampingFactor={0.12}
        minDistance={4}
        maxDistance={30}
        minPolarAngle={0.12}
        maxPolarAngle={1.45}
      />
    </Canvas>
  );
}
