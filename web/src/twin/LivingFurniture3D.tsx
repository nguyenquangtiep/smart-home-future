import { RoundedBox } from "@react-three/drei";
import { LIVING_ROOM_FURNITURE, type Primitive } from "./livingFurniture";

/** Draws one furniture primitive. Upholstery uses rounded boxes; metal and hardware use sharp shapes. */
function PrimitiveMesh({ primitive }: { primitive: Primitive }) {
  const { at, color } = primitive;
  if (primitive.shape === "box") {
    if (primitive.radius > 0) {
      return (
        <RoundedBox args={[primitive.size[0], primitive.size[1], primitive.size[2]]} radius={primitive.radius} smoothness={4} position={at} castShadow receiveShadow>
          <meshStandardMaterial color={color} roughness={0.85} metalness={0} />
        </RoundedBox>
      );
    }
    return (
      <mesh position={at} castShadow receiveShadow>
        <boxGeometry args={primitive.size} />
        <meshStandardMaterial color={color} roughness={0.5} metalness={0.2} />
      </mesh>
    );
  }
  if (primitive.shape === "cylinder") {
    const [sx, sz] = primitive.scale;
    return (
      <mesh position={at} scale={[sx, 1, sz]} castShadow receiveShadow>
        <cylinderGeometry args={[primitive.radius, primitive.radius, primitive.height, 28]} />
        <meshStandardMaterial color={color} roughness={0.45} metalness={0.4} />
      </mesh>
    );
  }
  return (
    <mesh position={at} castShadow>
      <sphereGeometry args={[primitive.radius, 24, 16]} />
      <meshStandardMaterial color={color} roughness={0.6} metalness={0.1} />
    </mesh>
  );
}

/** The living room's furniture, curtains, artwork and television, drawn from livingFurniture.ts. */
export function LivingFurniture3D() {
  return (
    <group>
      {LIVING_ROOM_FURNITURE.map((primitive) => (
        <PrimitiveMesh key={primitive.id} primitive={primitive} />
      ))}
    </group>
  );
}
