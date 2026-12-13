import { useEffect, useMemo, useRef, useState, type ComponentRef, type RefObject } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { ContactShadows, Html, OrbitControls } from "@react-three/drei";
import { Vector3 } from "three";
import { Blinds, Flame, Lightbulb, Lock, Snowflake, Thermometer, Tv, type LucideIcon } from "lucide-react";
import type { DeviceView, DisplayStatus, HomeSummary } from "../api/types";
import { primaryCapability, capabilityText } from "../home/deviceView";
import { DISPLAY_STATUS_LABEL } from "../home/labels";
import { Appliances, Architecture, Furniture } from "./Apartment";
import { visualAnchors } from "./anchors";
import { isLitLight } from "./deviceVisual";
import { DEFAULT_SIMULATED_HOUR, environmentAt } from "./environment";
import { FOV_DEGREES, houseBounds, poseFor, type CameraPose, type CameraView, type HouseBounds, type Vec3 } from "./cameraViews";

const ICON: Record<string, LucideIcon> = {
  light: Lightbulb,
  curtain: Blinds,
  air_conditioner: Snowflake,
  tv: Tv,
  lock: Lock,
  water_heater: Flame,
  sensor: Thermometer,
};

/** The hotspot button sits this far above its drawn anchor, so it does not cover the object itself. */
const HOTSPOT_LIFT = 0.25;
/** Two hotspots closer than this (CSS pixels) cannot both show their icon; the lower priority one shrinks. */
const CLASH_PIXELS = 26;
/** A room name is hidden when a visible hotspot centre is within this distance of its box. */
const LABEL_CLEARANCE_PIXELS = 18;

/** Hotspot tone comes from the backend display status: a pending command is never drawn as done. */
function hotspotStatus(device: DeviceView): DisplayStatus {
  if (device.connectivity === "offline") return "offline";
  return primaryCapability(device)?.status ?? "unknown";
}

type OrbitControlsRef = ComponentRef<typeof OrbitControls>;

/**
 * The camera pose at the last rendered frame. The Living house unmounts this scene, so the pose is kept here and restored
 * when the scene mounts again. Before the scene was unmounted in Living mode, its canvas kept the camera, and a return to
 * this house showed the same view. Kept for the page session only.
 */
type RememberedPose = { position: Vec3; target: Vec3 };
let rememberedPose: RememberedPose | null = null;

/**
 * Applies the requested pose: snaps to it on the first frame, then eases toward each new pose
 * (a reset, a top view, a room focus) and stops once both camera and orbit target have arrived.
 */
function CameraRig({
  view,
  bounds,
  anchors,
  token,
  controlsRef,
}: {
  view: CameraView;
  bounds: HouseBounds;
  anchors: readonly Vec3[];
  token: number;
  controlsRef: RefObject<OrbitControlsRef | null>;
}) {
  const size = useThree((state) => state.size);
  const aspect = size.height > 0 ? size.width / size.height : 1;
  const pose = useMemo<CameraPose>(() => poseFor(view, bounds, aspect, anchors), [view, bounds, aspect, anchors]);
  // A mount after the scene was hidden by the Living house restores the last pose at once, with no easing.
  const restored = useRef(rememberedPose !== null);
  const goalPosition = useRef(new Vector3(...(rememberedPose?.position ?? pose.position)));
  const goalTarget = useRef(new Vector3(...(rememberedPose?.target ?? pose.target)));
  const started = useRef(false);
  const moving = useRef(!restored.current);
  const firstEffect = useRef(true);
  useEffect(() => {
    if (firstEffect.current) {
      firstEffect.current = false;
      if (restored.current) return;
    }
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
    if (moving.current) {
      const k = 1 - Math.exp(-delta * 6);
      state.camera.position.lerp(goalPosition.current, k);
      controls.target.lerp(goalTarget.current, k);
      controls.update();
      const settled =
        state.camera.position.distanceTo(goalPosition.current) < 0.01 && controls.target.distanceTo(goalTarget.current) < 0.01;
      if (settled) moving.current = false;
    }
    const position = state.camera.position;
    const target = controls.target;
    rememberedPose = { position: [position.x, position.y, position.z], target: [target.x, target.y, target.z] };
  });
  return null;
}

/**
 * Keeps the 3D overlay readable. A hotspot that would sit on a higher-priority one shrinks to a dot
 * (it keeps its touch target and label). A room name that would cover a visible hotspot is hidden:
 * the room is still reachable from the room chips and the Phòng page.
 */
function CrowdingPass({
  anchors,
  priority,
  nodes,
  roomLabels,
}: {
  anchors: ReadonlyMap<string, Vec3>;
  priority: ReadonlyMap<string, number>;
  nodes: RefObject<Map<string, HTMLElement>>;
  roomLabels: RefObject<Map<string, HTMLElement>>;
}) {
  const camera = useThree((state) => state.camera);
  const size = useThree((state) => state.size);
  const gl = useThree((state) => state.gl);
  useFrame(() => {
    const order = [...anchors.keys()].sort((a, b) => (priority.get(a) ?? 2) - (priority.get(b) ?? 2));
    const kept: { x: number; y: number }[] = [];
    const crowded = new Set<string>();
    for (const id of order) {
      const point = anchors.get(id);
      if (point === undefined) continue;
      const projected = new Vector3(point[0], point[1] + HOTSPOT_LIFT, point[2]).project(camera);
      if (projected.z < -1 || projected.z > 1) continue;
      const x = ((projected.x + 1) / 2) * size.width;
      const y = ((1 - projected.y) / 2) * size.height;
      if (kept.some((other) => Math.hypot(other.x - x, other.y - y) < CLASH_PIXELS)) crowded.add(id);
      else kept.push({ x, y });
    }
    for (const [id, element] of nodes.current ?? []) {
      const value = crowded.has(id) ? "true" : "false";
      if (element.dataset.crowded !== value) element.dataset.crowded = value;
    }
    // Room names: hidden when their box covers a visible hotspot centre (screen pixels, canvas origin).
    const origin = gl.domElement.getBoundingClientRect();
    for (const [, label] of roomLabels.current ?? []) {
      const box = label.getBoundingClientRect();
      const covers = kept.some(
        (spot) =>
          origin.left + spot.x > box.left - LABEL_CLEARANCE_PIXELS &&
          origin.left + spot.x < box.right + LABEL_CLEARANCE_PIXELS &&
          origin.top + spot.y > box.top - LABEL_CLEARANCE_PIXELS &&
          origin.top + spot.y < box.bottom + LABEL_CLEARANCE_PIXELS,
      );
      const value = covers ? "true" : "false";
      if (label.dataset.covered !== value) label.dataset.covered = value;
    }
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
  const anchors = useMemo(() => visualAnchors(devices, home.rooms), [devices, home.rooms]);
  const anchorPoints = useMemo(() => [...anchors.values()], [anchors]);
  const controlsRef = useRef<OrbitControlsRef>(null);
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const hotspotNodes = useRef(new Map<string, HTMLElement>());
  const roomLabelNodes = useRef(new Map<string, HTMLElement>());
  // Every drei Html mounts into this fixed element instead of its default target. The default comes
  // from R3F's events.connected, which R3F clears while it tears the canvas down; Html then re-ran
  // its mount effect and removed its element twice ("removeChild ... not a child of this node")
  // whenever the whole session view unmounted, for example on a demo role switch or sign-out.
  const labelLayer = useRef<HTMLDivElement>(null!);
  const placed = devices.filter((d) => d.placement !== null);
  const priority = useMemo(() => {
    const ranks = new Map<string, number>();
    for (const device of devices) {
      if (device.placement === null) continue;
      if (device.id === selectedId) ranks.set(device.id, 0);
      else ranks.set(device.id, isLitLight(device) ? 1 : 2);
    }
    return ranks;
  }, [devices, selectedId]);

  const environment = useMemo(() => environmentAt(DEFAULT_SIMULATED_HOUR), []);

  return (
    <>
    <Canvas
      camera={{ position: [12, 12, 14], fov: FOV_DEGREES, near: 0.1, far: 100 }}
      frameloop={active ? "always" : "never"}
      shadows
      dpr={[1, 2]}
      gl={{ antialias: true }}
    >
      {/* Simulated clock (environment.ts): midday keeps the original lighting values. */}
      <color attach="background" args={[environment.skyColor]} />
      <hemisphereLight args={["#ffffff", "#e2e8f0", environment.ambientIntensity]} />
      <directionalLight position={[-6, 6, -4]} intensity={environment.fillIntensity} />
      <directionalLight
        position={[6, 12, 5]}
        intensity={environment.sunIntensity}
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

      {/* Soft contact shadow under the whole apartment, rendered once (frames={1}) so it adds no per-frame cost. */}
      <ContactShadows position={[5, 0.004, 2.5]} scale={14} far={4} blur={2.5} opacity={0.35} frames={1} color="#3d3327" />
      <Architecture rooms={home.rooms} devices={devices} />
      <Furniture rooms={home.rooms} />
      <Appliances rooms={home.rooms} devices={devices} anchors={anchors} />

      {/* Hotspots and labels stay mounted and are hidden by CSS in the clean view: unmounting drei Html
          portals breaks React's DOM bookkeeping (see ModelPage). */}
      {home.rooms.map((room) => {
          const [x, z, w, d] = room.footprint;
          return (
            // Labels sit at floor level, 60% of the way into each room: clear of the bed, the sofa and the
            // water heater in the bedroom corner, so no hotspot is covered on the phone view.
            <Html key={room.id} position={[x + w / 2, 0.2, z + d * 0.6]} center zIndexRange={[10, 0]} portal={labelLayer}>
              <button
                ref={(element) => {
                  if (element !== null) roomLabelNodes.current.set(room.id, element);
                  else roomLabelNodes.current.delete(room.id);
                }}
                type="button"
                className="room-label"
                onClick={() => onFocusRoom(room.id)}
              >
                {room.name}
              </button>
            </Html>
          );
        })}

      {placed.map((device) => {
          const anchor = anchors.get(device.id) ?? [0, 0, 0];
          const Icon = ICON[device.type] ?? Thermometer;
          const selected = device.id === selectedId;
          const hovered = device.id === hoveredId;
          const status = hotspotStatus(device);
          const main = primaryCapability(device);
          const label = `${device.name}: ${main !== undefined ? capabilityText(main) : "Chưa có số liệu"}, ${DISPLAY_STATUS_LABEL[status]}`;
          return (
            <Html
              key={device.id}
              position={[anchor[0], anchor[1] + HOTSPOT_LIFT, anchor[2]]}
              center
              zIndexRange={selected ? [40, 31] : [30, 20]}
              portal={labelLayer}
            >
              <button
                ref={(element) => {
                  if (element !== null) hotspotNodes.current.set(device.id, element);
                  else hotspotNodes.current.delete(device.id);
                }}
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
                <Icon size={15} aria-hidden="true" />
                {(selected || hovered) && <span className="hotspot__label">{device.name}</span>}
              </button>
            </Html>
          );
        })}

      <CrowdingPass anchors={anchors} priority={priority} nodes={hotspotNodes} roomLabels={roomLabelNodes} />
      <CameraRig view={view} bounds={bounds} anchors={anchorPoints} token={viewToken} controlsRef={controlsRef} />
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
    <div ref={labelLayer} className="stage__labels" />
    </>
  );
}
