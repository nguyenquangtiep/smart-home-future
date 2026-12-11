import { useMemo } from "react";
import { CanvasTexture, type Texture } from "three";
import { furnitureContactDecals, wallBaseDecals } from "./livingContact";
import { LIVING_ROOM_FURNITURE } from "./livingFurniture";
import { WALL_THICKNESS } from "./layout";

/** Soft radial falloff used for every contact decal. Created once and shared. */
let decalCache: Texture | null = null;
function decalTexture(): Texture {
  if (decalCache !== null) return decalCache;
  const canvas = document.createElement("canvas");
  canvas.width = 64;
  canvas.height = 64;
  const context = canvas.getContext("2d");
  if (context !== null) {
    const gradient = context.createRadialGradient(32, 32, 0, 32, 32, 32);
    gradient.addColorStop(0, "rgba(0,0,0,1)");
    gradient.addColorStop(0.55, "rgba(0,0,0,0.6)");
    gradient.addColorStop(1, "rgba(0,0,0,0)");
    context.fillStyle = gradient;
    context.fillRect(0, 0, 64, 64);
  }
  decalCache = new CanvasTexture(canvas);
  return decalCache;
}

interface Props {
  /** Footprint of the room whose walls get base shading: [x, z, width, depth]. */
  footprint: readonly [number, number, number, number];
}

/**
 * Contact shading: dark soft decals under furniture that touches the floor or rug, and along the wall base.
 * They approximate ambient occlusion at a fraction of its cost. Decals are derived from the furniture list,
 * so they follow any change to placement.
 */
export function ContactDecals3D({ footprint }: Props) {
  const decals = useMemo(
    () => [...furnitureContactDecals(LIVING_ROOM_FURNITURE), ...wallBaseDecals(footprint, WALL_THICKNESS)],
    [footprint],
  );
  const texture = decalTexture();
  return (
    <group>
      {decals.map((decal, index) => (
        <mesh
          key={`decal-${index}`}
          rotation={[-Math.PI / 2, 0, 0]}
          position={[decal.x, decal.y, decal.z]}
        >
          <planeGeometry args={[decal.halfX * 2, decal.halfZ * 2]} />
          <meshBasicMaterial
            color="#000000"
            map={texture}
            alphaMap={texture}
            transparent
            opacity={decal.strength}
            depthWrite={false}
            polygonOffset
            polygonOffsetFactor={-2}
          />
        </mesh>
      ))}
    </group>
  );
}
