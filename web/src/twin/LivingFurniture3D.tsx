import { Component, Suspense, createContext, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import {
  BufferGeometry,
  CanvasTexture,
  DoubleSide,
  Group,
  Mesh,
  MeshStandardMaterial,
  PlaneGeometry,
  SRGBColorSpace,
  type Texture,
} from "three";
import type { HouseConfig } from "./houseModel";
import { floorPrimitives } from "./livingFurnishing";
import { LIVING_ASSETS, assetsEnabled, proceduralPrimitives, type AssetId } from "./livingAssets";
import { useAssetStates } from "./livingAssetLoader";
import { FURNITURE_ATTACHMENTS } from "./livingAttachments";
import { buildFurnitureChunks, primitivePieces, type FurnitureChunk } from "./livingGeometryBuild";
import { detailFor, segmentsFor } from "./livingLod";
import { MATERIAL_SPECS, type MaterialRole } from "./livingMaterials";
import { paintArtwork } from "./livingArtwork";
import { liftedCurtainPanel } from "./livingCurtains";
import { CURTAIN_COLUMNS, shapeCurtainGeometry } from "./livingCurtainGeometry";
import { approachClosure, prefersReducedMotion } from "./livingCurtainMotion";
import type { CurtainPrimitive, Primitive } from "./livingPrimitives";
import { LIVING_FABRIC_URLS, tiledMaps, usePbrMaps, type PbrMaps } from "./materials";
import type { AssetPolicy, QualityProfile } from "./livingQuality";
import { LIGHT_FIXTURE_REFS } from "./livingLights";


/** Tile count of the linen across one furniture face. */
const FABRIC_TILES = 2;

/**
 * Surface properties for one material. A merged chunk takes its colour per vertex (`colour` is null); a separate
 * part takes its palette colour. With `maps` the fabric uses the woven linen; without them the surface is flat, so
 * the scene stays readable while textures load or when the quality level turns them off.
 */
function surfaceProps(role: MaterialRole, colour: string | null, maps: PbrMaps | null) {
  const spec = MATERIAL_SPECS[role];
  const colourProps = colour === null ? { vertexColors: true } : { color: colour };
  if (role === "fabric" && maps !== null) {
    return {
      ...colourProps,
      map: maps.map,
      normalMap: maps.normalMap,
      roughnessMap: maps.roughnessMap,
      roughness: 1,
      metalness: 0,
    };
  }
  return { ...colourProps, roughness: spec.roughness, metalness: spec.metalness };
}

/**
 * Curtain panels as they are drawn this frame, keyed by panel id. The daylight rig reads it, so the window light follows
 * the fabric while it moves. Null outside the Living scene, where no curtain is drawn.
 */
export const CurtainPresentationContext = createContext<Map<string, number> | null>(null);

/**
 * Frees the GPU buffers of a furniture set that has been replaced or unmounted. three.js re-uploads a
 * geometry if it is drawn again, so this only ever releases memory; it cannot blank a visible mesh.
 */
function disposeFurnitureSet(set: FurnitureSet): void {
  for (const chunk of set.chunks) chunk.geometry.dispose();
  for (const piece of set.pieces) piece.geometry.dispose();
}

/** Painted artwork texture, drawn once from the mark list in livingArtwork.ts. */
let artworkCache: Texture | null = null;
function artworkTexture(): Texture {
  if (artworkCache !== null) return artworkCache;
  const canvas = document.createElement("canvas");
  canvas.width = 720;
  canvas.height = 512;
  const context = canvas.getContext("2d");
  if (context !== null) paintArtwork(context, canvas.width, canvas.height);
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  artworkCache = texture;
  return texture;
}

/** Moves one panel's mesh and pleats to a drawn closure. Only this panel's transform and vertices change. */
function placeCurtainPanel(mesh: Mesh, geometry: BufferGeometry, primitive: CurtainPrimitive, closure: number): void {
  const panel = liftedCurtainPanel(primitive, closure);
  mesh.position.set(panel.at[0], panel.at[1], panel.at[2]);
  mesh.rotation.set(0, panel.rotationY ?? 0, 0);
  shapeCurtainGeometry(geometry, panel.width, panel.folds, panel.amplitude);
}

/**
 * One curtain panel. It mounts at its confirmed closure and eases toward each new confirmed closure over about a
 * second (livingCurtainMotion). The drawn closure is presentation only: it is published for the daylight rig, and it
 * never changes the confirmed value passed in. The position is set imperatively, not as a prop, so a re-render cannot
 * snap a panel that is still moving.
 */
function CurtainMesh({ primitive, closure, maps }: { primitive: CurtainPrimitive; closure: number; maps: PbrMaps | null }) {
  const presentation = useContext(CurtainPresentationContext);
  const invalidate = useThree((state) => state.invalidate);
  const [geometry] = useState(() => new PlaneGeometry(1, primitive.height, CURTAIN_COLUMNS, 1));
  const meshRef = useRef<Mesh>(null);
  const drawn = useRef(closure);
  const target = useRef(closure);
  target.current = closure;
  const reducedMotion = useRef(prefersReducedMotion());
  const moving = useRef(false);

  // Mount at the confirmed closure without replaying an earlier movement. Cleanup frees the buffers and the entry.
  useLayoutEffect(() => {
    const mesh = meshRef.current;
    if (mesh !== null) placeCurtainPanel(mesh, geometry, primitive, drawn.current);
    presentation?.set(primitive.id, drawn.current);
    return () => {
      presentation?.delete(primitive.id);
      geometry.dispose();
    };
  }, [geometry, primitive, presentation]);

  // A new confirmed target starts the motion. The request pump below asks for one frame per animation tick and stops
  // as soon as the panel reports that it has settled. The render loop is not relied on to continue by itself: a frame
  // requested from inside useFrame stopped after a few steps in the probe, so each step is requested from outside.
  useEffect(() => {
    moving.current = true;
    let frameId = 0;
    const pump = () => {
      invalidate();
      if (moving.current) frameId = window.requestAnimationFrame(pump);
    };
    pump();
    return () => window.cancelAnimationFrame(frameId);
  }, [closure, invalidate]);

  useFrame((_state, delta) => {
    const mesh = meshRef.current;
    if (mesh === null) return;
    const next = approachClosure(drawn.current, target.current, delta, reducedMotion.current);
    if (next === drawn.current) {
      moving.current = false;
      return;
    }
    drawn.current = next;
    placeCurtainPanel(mesh, geometry, primitive, next);
    presentation?.set(primitive.id, next);
    moving.current = next !== target.current;
  });

  return (
    <mesh ref={meshRef} castShadow receiveShadow geometry={geometry}>
      <meshStandardMaterial {...surfaceProps(primitive.material, primitive.color, maps)} side={DoubleSide} />
    </mesh>
  );
}

/**
 * A part that keeps its own mesh: a device attachment part, a glowing part, or artwork. Its geometry is already
 * placed in house coordinates, so the mesh sits at the origin.
 */
interface SeparatePiece {
  id: string;
  geometry: BufferGeometry;
  role: MaterialRole;
  colour: string;
  glow: boolean;
  artwork: boolean;
}

function SeparateMesh({ piece, maps }: { piece: SeparatePiece; maps: PbrMaps | null }) {
  if (piece.artwork) {
    return (
      <mesh geometry={piece.geometry} castShadow receiveShadow>
        <meshStandardMaterial color="#ffffff" map={artworkTexture()} roughness={0.9} metalness={0} />
      </mesh>
    );
  }
  // A registered light's part is lit from its confirmed state (LivingLights3D), so it has no fixed glow here.
  const fixture = LIGHT_FIXTURE_REFS.has(piece.id);
  const glow = piece.glow && !fixture ? { emissive: "#ffffff", emissiveIntensity: 0.9 } : {};
  return (
    <mesh name={piece.id} geometry={piece.geometry} castShadow receiveShadow>
      <meshStandardMaterial {...surfaceProps(piece.role, piece.colour, maps)} {...glow} />
    </mesh>
  );
}

/** Everything the furniture draws: merged chunks, separate parts and curtains. */
interface FurnitureSet {
  chunks: readonly FurnitureChunk[];
  pieces: readonly SeparatePiece[];
  curtains: readonly CurtainPrimitive[];
}

/** Closure of each curtain panel, keyed by panel id. A panel with no entry keeps its architectural default. */
type CurtainClosures = ReadonlyMap<string, number>;

function FurnitureMeshes({ set, maps, curtainClosures }: { set: FurnitureSet; maps: PbrMaps | null; curtainClosures: CurtainClosures }) {
  return (
    <group>
      {set.chunks.map((chunk) => (
        <mesh key={chunk.key} geometry={chunk.geometry} castShadow receiveShadow>
          <meshStandardMaterial {...surfaceProps(chunk.role, null, maps)} />
        </mesh>
      ))}
      {set.pieces.map((piece, index) => (
        <SeparateMesh key={`${piece.id}-${index}`} piece={piece} maps={maps} />
      ))}
      {set.curtains.map((curtain) => (
        <CurtainMesh
          key={curtain.id}
          primitive={curtain}
          closure={curtainClosures.get(curtain.id) ?? curtain.curtain.spec.closure ?? 0}
          maps={maps}
        />
      ))}
    </group>
  );
}

/** Loads the linen maps and tiles them across the furniture. Suspends until the images arrive. */
function TexturedFurniture({ set, curtainClosures }: { set: FurnitureSet; curtainClosures: CurtainClosures }) {
  const maps = usePbrMaps(LIVING_FABRIC_URLS);
  const tiled = useMemo(() => tiledMaps(maps, FABRIC_TILES, FABRIC_TILES), [maps]);
  return <FurnitureMeshes set={set} maps={tiled} curtainClosures={curtainClosures} />;
}

/**
 * Shows the flat furniture until the linen maps arrive, then the textured furniture. A texture that fails to load
 * keeps the flat furniture, so a missing image never switches the page to a fallback view.
 */
function FurnitureSurface({ set, textured, curtainClosures }: { set: FurnitureSet; textured: boolean; curtainClosures: CurtainClosures }) {
  const flat = <FurnitureMeshes set={set} maps={null} curtainClosures={curtainClosures} />;
  if (!textured) return flat;
  return (
    <TextureBoundary fallback={flat}>
      <Suspense fallback={flat}>
        <TexturedFurniture set={set} curtainClosures={curtainClosures} />
      </Suspense>
    </TextureBoundary>
  );
}

/** Material names that take the linen maps when they come from a GLB. Colours stay as exported. */
const FABRIC_MATERIAL_NAMES = new Set(["Upholstery", "Cushion", "Piping"]);

/**
 * Copies a loaded GLB scene for this slot and gives its fabric materials the linen maps. The copy shares
 * geometry with the cached file, and only the materials are replaced.
 */
function preparedScene(source: Group, maps: PbrMaps | null): Group {
  const scene = source.clone(true);
  scene.traverse((node) => {
    if (!(node instanceof Mesh)) return;
    node.castShadow = true;
    node.receiveShadow = true;
    const material = node.material;
    if (maps !== null && material instanceof MeshStandardMaterial && FABRIC_MATERIAL_NAMES.has(material.name)) {
      node.material = new MeshStandardMaterial({
        color: material.color,
        map: maps.map,
        normalMap: maps.normalMap,
        roughnessMap: maps.roughnessMap,
        roughness: 1,
        metalness: 0,
      });
    }
  });
  return scene;
}

function TexturedGlb({ source }: { source: Group }) {
  const maps = usePbrMaps(LIVING_FABRIC_URLS);
  const prepared = useMemo(() => preparedScene(source, tiledMaps(maps, FABRIC_TILES, FABRIC_TILES)), [source, maps]);
  return <primitive object={prepared} />;
}

/**
 * A loaded GLB asset. Its geometry shows at once, with flat materials; the linen maps follow when they arrive. A
 * texture failure keeps the flat asset.
 */
function GlbAssetMesh({ source }: { source: Group }) {
  const flat = useMemo(() => preparedScene(source, null), [source]);
  return (
    <TextureBoundary fallback={<primitive object={flat} />}>
      <Suspense fallback={<primitive object={flat} />}>
        <TexturedGlb source={source} />
      </Suspense>
    </TextureBoundary>
  );
}

interface BoundaryProps {
  children: ReactNode;
  fallback: ReactNode;
}

/**
 * Shows the fallback when a texture fails to load. Without it, a missing image would throw into the
 * scene boundary and switch the whole page to the 2D plan.
 */
export class TextureBoundary extends Component<BoundaryProps, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError(): { failed: boolean } {
    return { failed: true };
  }

  render(): ReactNode {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}

/** Ids of the parts that a device attachment point refers to. They stay separate meshes. */
const ATTACHED_PARTS: ReadonlySet<string> = new Set(FURNITURE_ATTACHMENTS.map((point) => point.visualRef).filter((ref) => !ref.includes(":")));

/** The GLB assets' public URLs, in the order of LIVING_ASSETS. Stable across renders. */
const ASSET_URLS: readonly string[] = LIVING_ASSETS.map((asset) => `${import.meta.env.BASE_URL}${asset.path}`);

/**
 * Whether the GLB assets may be drawn under the quality preset. The procedural twin is drawn whenever they may not.
 * `medium` draws them only while the living room is inspected, so a whole-house view stays light.
 */
export function assetPolicyAllows(policy: AssetPolicy, livingFloorShown: boolean, inspectedRoomId: string | null): boolean {
  if (policy === "procedural") return false;
  if (!livingFloorShown) return false;
  if (policy === "always") return true;
  return inspectedRoomId === "lh-living";
}

interface Props {
  house: HouseConfig;
  floorIds: readonly string[];
  /** The room being inspected, or null. Its furniture is drawn in detail. */
  inspectedRoomId: string | null;
  quality: QualityProfile;
  /** Confirmed closure of each curtain panel, keyed by panel id. Only confirmed positions are passed in. */
  curtainClosures?: CurtainClosures;
}

const NO_CURTAIN_CLOSURES: CurtainClosures = new Map();

/**
 * The furniture of the floors on screen, from livingFurnishing.ts. Static parts are merged into chunks per room or
 * floor, detail level and material. Parts a device attachment refers to, curtains, artwork and glowing parts keep
 * their own meshes. A GLB asset replaces its procedural twin only once it has loaded and the quality preset allows
 * it; otherwise the twin is drawn.
 */
export function LivingFurniture3D({ house, floorIds, inspectedRoomId, quality, curtainClosures = NO_CURTAIN_CLOSURES }: Props) {
  const useAssets = useMemo(() => assetsEnabled(window.location.search), []);
  const shownKey = floorIds.join(",");
  // A glass screen in the room being inspected is left out, so it does not fill the eye-level frame of that room.
  const primitives = useMemo(
    () =>
      floorPrimitives(house, shownKey.split(",").filter((id) => id !== "")).filter(
        (primitive) => !(primitive.inspectionHidden === true && primitive.roomId === inspectedRoomId),
      ),
    [house, shownKey, inspectedRoomId],
  );
  const livingFloor = house.rooms.find((room) => room.id === "lh-living")?.floorId;
  const livingFloorShown = livingFloor !== undefined && floorIds.includes(livingFloor);
  const assetStates = useAssetStates(ASSET_URLS);
  const allowed = useAssets && assetPolicyAllows(quality.assets, livingFloorShown, inspectedRoomId);

  const readyAssets = LIVING_ASSETS.flatMap((asset, index) => {
    const state = assetStates[index];
    return allowed && state?.status === "ready" ? [{ asset, scene: state.scene }] : [];
  });
  const readyKey = readyAssets.map((entry) => entry.asset.id).join(",");
  const readyIds = useMemo(() => new Set(readyKey.split(",").filter((id) => id !== "") as AssetId[]), [readyKey]);

  const plan = useMemo(() => {
    const floorOfRoom = new Map(house.rooms.map((room) => [room.id, room.floorId]));
    const detailOf = (p: Primitive) => detailFor(p.roomId, inspectedRoomId, quality);
    return {
      groupOf: (p: Primitive) => (detailOf(p) === "detail" ? p.roomId : (floorOfRoom.get(p.roomId) ?? p.roomId)),
      detailOf,
      kept: ATTACHED_PARTS,
    };
  }, [house, inspectedRoomId, quality]);

  const set = useMemo<FurnitureSet>(() => {
    const input = proceduralPrimitives(readyIds, primitives);
    const { chunks, separate } = buildFurnitureChunks(input, plan);
    const pieces: SeparatePiece[] = [];
    const curtains: CurtainPrimitive[] = [];
    for (const p of separate) {
      if (p.shape === "curtain") {
        curtains.push(p);
        continue;
      }
      const segments = segmentsFor(plan.detailOf(p));
      for (const piece of primitivePieces(p, segments, false)) {
        pieces.push({
          id: p.id,
          geometry: piece.geometry,
          role: piece.role,
          colour: piece.color,
          glow: p.glow === true,
          artwork: p.shape === "box" && p.texture === "artwork",
        });
      }
    }
    return { chunks, pieces, curtains };
  }, [primitives, readyIds, plan]);
  useEffect(() => () => disposeFurnitureSet(set), [set]);

  return (
    <>
      <FurnitureSurface set={set} textured={quality.furnitureMaps} curtainClosures={curtainClosures} />
      {readyAssets.map(({ asset, scene }) => (
        <GlbAssetMesh key={asset.id} source={scene} />
      ))}
    </>
  );
}
