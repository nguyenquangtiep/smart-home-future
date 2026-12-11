import { Component, Suspense, useMemo, type ReactNode } from "react";
import { RoundedBox } from "@react-three/drei";
import {
  BufferGeometry,
  CanvasTexture,
  CatmullRomCurve3,
  DoubleSide,
  Float32BufferAttribute,
  PlaneGeometry,
  SRGBColorSpace,
  TubeGeometry,
  Vector3,
  type Texture,
} from "three";
import { LIVING_ROOM_FURNITURE, type Primitive } from "./livingFurniture";
import { curtainFoldProfile, MATERIAL_SPECS, type MaterialRole } from "./livingMaterials";
import { paintArtwork } from "./livingArtwork";
import { equatorLoop, softBlockMesh } from "./livingShapes";
import { LIVING_FABRIC_URLS, tiledMaps, usePbrMaps, type PbrMaps } from "./materials";
import { NEUTRAL } from "./livingPalette";

/** Number of columns the curtain surface is split into; enough for smooth pleats. */
const CURTAIN_COLUMNS = 48;

/** Tile count of the linen across one furniture face. */
const FABRIC_TILES = 2;

/** Latitude and longitude segments of a curved upholstery block. */
const SOFT_SEGMENTS: readonly [number, number] = [24, 40];

/** Radius of the piping cord around a cushion, in metres. */
const PIPING_RADIUS = 0.007;

/**
 * Material for one primitive. With `maps` the fabric uses the woven linen; otherwise it falls back to
 * the flat palette colour, so the scene stays readable when textures are missing or still loading.
 */
function surfaceProps(role: MaterialRole, color: string, maps: PbrMaps | null) {
  const spec = MATERIAL_SPECS[role];
  if (role === "fabric" && maps !== null) {
    return {
      color,
      map: maps.map,
      normalMap: maps.normalMap,
      roughnessMap: maps.roughnessMap,
      roughness: 1,
      metalness: 0,
    };
  }
  return { color, roughness: spec.roughness, metalness: spec.metalness };
}

/** A curtain panel: a flat plane bent into pleats, so the folds catch the light and cast shade. */
function useCurtainGeometry(width: number, height: number, folds: number, amplitude: number): BufferGeometry {
  return useMemo(() => {
    const geometry = new PlaneGeometry(width, height, CURTAIN_COLUMNS, 1);
    const profile = curtainFoldProfile(folds, amplitude, CURTAIN_COLUMNS + 1);
    const positions = geometry.getAttribute("position");
    for (let i = 0; i < positions.count; i += 1) {
      const column = i % (CURTAIN_COLUMNS + 1);
      positions.setZ(i, profile[column] ?? 0);
    }
    geometry.computeVertexNormals();
    return geometry;
  }, [width, height, folds, amplitude]);
}

/** Curved block geometry (crown, lean, rounded edges) built from the pure mesh in livingShapes.ts. */
function useSoftGeometry(primitive: Extract<Primitive, { shape: "soft" }>): BufferGeometry {
  return useMemo(() => {
    const mesh = softBlockMesh({
      halfSize: primitive.halfSize,
      exponent: primitive.exponent,
      crown: primitive.crown,
      lean: primitive.lean,
      segments: SOFT_SEGMENTS,
    });
    const geometry = new BufferGeometry();
    geometry.setAttribute("position", new Float32BufferAttribute(mesh.positions, 3));
    geometry.setIndex(mesh.indices);
    geometry.computeVertexNormals();
    return geometry;
  }, [primitive]);
}

/** A thin seam cord around the equator of a piped cushion. */
function usePipingGeometry(primitive: Extract<Primitive, { shape: "soft" }>): BufferGeometry | null {
  return useMemo(() => {
    if (!primitive.piped) return null;
    const loop = equatorLoop(primitive.halfSize[0], primitive.halfSize[2], primitive.exponent, 48, 0.02);
    const curve = new CatmullRomCurve3(loop.map(([x, y, z]) => new Vector3(x, y, z)), true);
    return new TubeGeometry(curve, 96, PIPING_RADIUS, 6, true);
  }, [primitive]);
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

function CurtainMesh({ primitive, maps }: { primitive: Extract<Primitive, { shape: "curtain" }>; maps: PbrMaps | null }) {
  const geometry = useCurtainGeometry(primitive.width, primitive.height, primitive.folds, primitive.amplitude);
  return (
    <mesh position={primitive.at} rotation={[0, primitive.rotationY ?? 0, 0]} castShadow receiveShadow geometry={geometry}>
      <meshStandardMaterial {...surfaceProps(primitive.material, primitive.color, maps)} side={DoubleSide} />
    </mesh>
  );
}

function SoftMesh({ primitive, maps }: { primitive: Extract<Primitive, { shape: "soft" }>; maps: PbrMaps | null }) {
  const geometry = useSoftGeometry(primitive);
  const piping = usePipingGeometry(primitive);
  const surface = surfaceProps(primitive.material, primitive.color, maps);
  return (
    <group position={primitive.at} rotation={[0, primitive.rotationY ?? 0, 0]}>
      <mesh geometry={geometry} castShadow receiveShadow>
        <meshStandardMaterial {...surface} />
      </mesh>
      {piping !== null && (
        <mesh geometry={piping} castShadow>
          <meshStandardMaterial color={NEUTRAL.upholsteryGrey} roughness={0.9} metalness={0} />
        </mesh>
      )}
    </group>
  );
}

/** Draws one furniture primitive. Upholstery uses curved or rounded blocks; metal and hardware use sharp shapes. */
function PrimitiveMesh({ primitive, maps }: { primitive: Primitive; maps: PbrMaps | null }) {
  if (primitive.shape === "curtain") return <CurtainMesh primitive={primitive} maps={maps} />;
  if (primitive.shape === "soft") return <SoftMesh primitive={primitive} maps={maps} />;

  const { at, color, material, rotationY = 0 } = primitive;
  const glow = primitive.glow === true ? { emissive: "#ffffff", emissiveIntensity: 0.9 } : {};
  const surface = { ...surfaceProps(material, color, maps), ...glow };

  if (primitive.shape === "box") {
    const size: [number, number, number] = [primitive.size[0], primitive.size[1], primitive.size[2]];
    if (primitive.texture === "artwork") {
      return (
        <mesh position={at} rotation={[0, rotationY, 0]} castShadow receiveShadow>
          <boxGeometry args={size} />
          <meshStandardMaterial color="#ffffff" map={artworkTexture()} roughness={0.9} metalness={0} />
        </mesh>
      );
    }
    if (primitive.radius > 0) {
      return (
        <RoundedBox args={size} radius={primitive.radius} smoothness={4} position={at} rotation={[0, rotationY, 0]} castShadow receiveShadow>
          <meshStandardMaterial {...surface} />
        </RoundedBox>
      );
    }
    return (
      <mesh position={at} rotation={[0, rotationY, 0]} castShadow receiveShadow>
        <boxGeometry args={size} />
        <meshStandardMaterial {...surface} />
      </mesh>
    );
  }

  if (primitive.shape === "cylinder") {
    const [sx, sz] = primitive.scale;
    const topRadius = primitive.topRadius ?? primitive.radius;
    return (
      <mesh position={at} scale={[sx, 1, sz]} castShadow receiveShadow>
        <cylinderGeometry args={[topRadius, primitive.radius, primitive.height, 28]} />
        <meshStandardMaterial {...surface} />
      </mesh>
    );
  }

  return (
    <mesh position={at} scale={primitive.squash} castShadow>
      <sphereGeometry args={[primitive.radius, 24, 16]} />
      <meshStandardMaterial {...surface} />
    </mesh>
  );
}

function FurnitureMeshes({ maps }: { maps: PbrMaps | null }) {
  return (
    <group>
      {LIVING_ROOM_FURNITURE.map((primitive) => (
        <PrimitiveMesh key={primitive.id} primitive={primitive} maps={maps} />
      ))}
    </group>
  );
}

/** Loads the linen maps and tiles them across the furniture. Suspends until the images arrive. */
function TexturedFurniture() {
  const maps = usePbrMaps(LIVING_FABRIC_URLS);
  const tiled = useMemo(() => tiledMaps(maps, FABRIC_TILES, FABRIC_TILES), [maps]);
  return <FurnitureMeshes maps={tiled} />;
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

/** The living room's furniture, curtains, artwork and television, drawn from livingFurniture.ts. */
export function LivingFurniture3D() {
  const flat = <FurnitureMeshes maps={null} />;
  return (
    <TextureBoundary fallback={flat}>
      <Suspense fallback={flat}>
        <TexturedFurniture />
      </Suspense>
    </TextureBoundary>
  );
}
