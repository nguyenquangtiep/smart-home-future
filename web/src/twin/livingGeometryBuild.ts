// Builds furniture geometry from primitives and merges the pieces that need no separate identity. A primitive is
// one drawable part of a furniture item (livingPrimitives.ts). Drawing each primitive as its own mesh costs one draw
// call each, and the house has several hundred. Static parts that no device will ever control are therefore merged
// into one mesh per room (or floor) and material. Parts that a device attachment point refers to stay separate, so a
// future device can address them, and so do curtains, artwork and glowing parts, which have their own materials.
// Pure functions: the geometry is built with three.js but no WebGL context is needed, so this is tested in Node.

import { BoxGeometry, BufferGeometry, CatmullRomCurve3, Color, CylinderGeometry, Euler, Float32BufferAttribute, Matrix4, Quaternion, SphereGeometry, TubeGeometry, Vector3 } from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import type { MaterialRole } from "./livingMaterials";
import { NEUTRAL } from "./livingPalette";
import type { Primitive } from "./livingPrimitives";
import { equatorLoop, softBlockMesh } from "./livingShapes";
import type { DetailLevel, LodSegments } from "./livingLod";
import { segmentsFor } from "./livingLod";

/** Radius of the piping cord around a cushion, in metres. */
const PIPING_RADIUS = 0.007;
/** Points used to trace the piping loop, and the segments of the tube along it. */
const PIPING_POINTS = 48;
const PIPING_TUBE_SEGMENTS = 96;
const PIPING_TUBE_SIDES = 6;
/** Edge rounding segments for rounded boxes, the same as the drei RoundedBox used before merging. */
const ROUNDED_SMOOTHNESS = 4;

/** One piece of geometry with its material role and colour, in house coordinates. */
export interface PieceGeometry {
  geometry: BufferGeometry;
  role: MaterialRole;
  color: string;
}

/** Attributes every piece keeps, so pieces of different shapes can be merged. */
const KEPT_ATTRIBUTES = ["position", "normal", "uv"] as const;

/**
 * Makes a geometry mergeable: non-indexed, with position, normal and uv, and a per-vertex colour. A soft block has
 * no uv set, so it gets zeros, which samples the texture at one texel, as the unmerged mesh always did.
 */
function normalise(source: BufferGeometry, color: string, vertexColor: boolean): BufferGeometry {
  const geometry = source.index ? source.toNonIndexed() : source;
  if (geometry !== source) source.dispose();
  if (geometry.getAttribute("normal") === undefined) geometry.computeVertexNormals();
  const count = geometry.getAttribute("position").count;
  if (geometry.getAttribute("uv") === undefined) {
    geometry.setAttribute("uv", new Float32BufferAttribute(new Float32Array(count * 2), 2));
  }
  for (const name of Object.keys(geometry.attributes)) {
    if (!(KEPT_ATTRIBUTES as readonly string[]).includes(name)) geometry.deleteAttribute(name);
  }
  if (vertexColor) {
    // Color(hex) converts the sRGB palette value to the linear working space, which vertex colours expect.
    const linear = new Color(color);
    const colors = new Float32Array(count * 3);
    for (let i = 0; i < count; i += 1) {
      colors[i * 3] = linear.r;
      colors[i * 3 + 1] = linear.g;
      colors[i * 3 + 2] = linear.b;
    }
    geometry.setAttribute("color", new Float32BufferAttribute(colors, 3));
  }
  return geometry;
}

/** Places local geometry at the primitive's position, with its rotation and scale. */
function place(geometry: BufferGeometry, at: readonly [number, number, number], rotationY: number, scale: readonly [number, number, number]): void {
  const matrix = new Matrix4().compose(
    new Vector3(at[0], at[1], at[2]),
    new Quaternion().setFromEuler(new Euler(0, rotationY, 0)),
    new Vector3(scale[0], scale[1], scale[2]),
  );
  geometry.applyMatrix4(matrix);
}

function softBody(p: Extract<Primitive, { shape: "soft" }>, segments: LodSegments): BufferGeometry {
  const mesh = softBlockMesh({ halfSize: p.halfSize, exponent: p.exponent, crown: p.crown, lean: p.lean, segments: segments.soft });
  const geometry = new BufferGeometry();
  geometry.setAttribute("position", new Float32BufferAttribute(mesh.positions, 3));
  geometry.setIndex(mesh.indices);
  geometry.computeVertexNormals();
  return geometry;
}

function piping(p: Extract<Primitive, { shape: "soft" }>): BufferGeometry {
  const loop = equatorLoop(p.halfSize[0], p.halfSize[2], p.exponent, PIPING_POINTS, 0.02);
  const curve = new CatmullRomCurve3(loop.map(([x, y, z]) => new Vector3(x, y, z)), true);
  return new TubeGeometry(curve, PIPING_TUBE_SEGMENTS, PIPING_RADIUS, PIPING_TUBE_SIDES, true);
}

/**
 * The geometry of one primitive, in house coordinates, as one or more pieces. A soft block with piping gives two
 * pieces: the body with its own material, and the cord with the plain material, as the separate mesh did before.
 */
export function primitivePieces(p: Primitive, segments: LodSegments, vertexColor: boolean): PieceGeometry[] {
  const rotation = p.rotationY ?? 0;
  if (p.shape === "box") {
    const [sx, sy, sz] = p.size;
    const source = p.radius > 0 ? new RoundedBoxGeometry(sx, sy, sz, ROUNDED_SMOOTHNESS, p.radius) : new BoxGeometry(sx, sy, sz);
    place(source, p.at, rotation, [1, 1, 1]);
    return [{ geometry: normalise(source, p.color, vertexColor), role: p.material, color: p.color }];
  }
  if (p.shape === "cylinder") {
    const source = new CylinderGeometry(p.topRadius ?? p.radius, p.radius, p.height, segments.cylinder);
    place(source, p.at, 0, [p.scale[0], 1, p.scale[1]]);
    return [{ geometry: normalise(source, p.color, vertexColor), role: p.material, color: p.color }];
  }
  if (p.shape === "sphere") {
    const source = new SphereGeometry(p.radius, segments.sphere[0], segments.sphere[1]);
    const squash = p.squash ?? [1, 1, 1];
    place(source, p.at, 0, squash);
    return [{ geometry: normalise(source, p.color, vertexColor), role: p.material, color: p.color }];
  }
  if (p.shape === "soft") {
    const body = softBody(p, segments);
    place(body, p.at, rotation, [1, 1, 1]);
    const pieces: PieceGeometry[] = [{ geometry: normalise(body, p.color, vertexColor), role: p.material, color: p.color }];
    if (p.piped) {
      const cord = piping(p);
      place(cord, p.at, rotation, [1, 1, 1]);
      pieces.push({ geometry: normalise(cord, NEUTRAL.upholsteryGrey, vertexColor), role: "plain", color: NEUTRAL.upholsteryGrey });
    }
    return pieces;
  }
  throw new Error(`primitivePieces: a curtain has its own geometry and is not built here (${p.id})`);
}

/** A curtain, artwork or glowing part keeps its own mesh and material. */
export function isMergeable(p: Primitive, kept: ReadonlySet<string>): boolean {
  if (p.shape === "curtain") return false;
  if (p.shape === "box" && p.texture === "artwork") return false;
  if (p.glow === true) return false;
  return !kept.has(p.id);
}

export interface FurnitureChunk {
  /** Stable key: group, detail level and material role. */
  key: string;
  role: MaterialRole;
  geometry: BufferGeometry;
  /** Ids of the primitives inside the chunk, for tests and diagnostics. */
  primitiveIds: readonly string[];
}

export interface ChunkPlan {
  /** Chunk key: the group (room or floor), the detail level and the material role. */
  groupOf: (p: Primitive) => string;
  detailOf: (p: Primitive) => DetailLevel;
  /** Primitives a device attachment refers to, which must stay separate. */
  kept: ReadonlySet<string>;
}

/**
 * Merges the mergeable primitives into one chunk per group, detail level and material role. Returns the chunks and the
 * primitives that stay separate, which the caller draws one by one.
 */
export function buildFurnitureChunks(primitives: readonly Primitive[], plan: ChunkPlan): { chunks: FurnitureChunk[]; separate: Primitive[] } {
  const buckets = new Map<string, { role: MaterialRole; pieces: PieceGeometry[]; ids: string[] }>();
  const separate: Primitive[] = [];
  for (const p of primitives) {
    if (!isMergeable(p, plan.kept)) {
      separate.push(p);
      continue;
    }
    const detail = plan.detailOf(p);
    const pieces = primitivePieces(p, segmentsFor(detail), true);
    for (const piece of pieces) {
      const key = `${plan.groupOf(p)}|${detail}|${piece.role}`;
      const bucket = buckets.get(key) ?? { role: piece.role, pieces: [], ids: [] };
      bucket.pieces.push(piece);
      if (!bucket.ids.includes(p.id)) bucket.ids.push(p.id);
      buckets.set(key, bucket);
    }
  }
  const chunks: FurnitureChunk[] = [];
  for (const [key, bucket] of buckets) {
    const merged = mergeGeometries(
      bucket.pieces.map((piece) => piece.geometry),
      false,
    );
    bucket.pieces.forEach((piece) => piece.geometry.dispose());
    if (merged === null) throw new Error(`buildFurnitureChunks: pieces for ${key} do not share attributes`);
    chunks.push({ key, role: bucket.role, geometry: merged, primitiveIds: bucket.ids });
  }
  return { chunks, separate };
}

/** One axis-aligned box in house coordinates: centre, size and palette colour. */
export interface BoxSpec {
  position: readonly [number, number, number];
  size: readonly [number, number, number];
  colour: string;
}

/**
 * Several boxes merged into one geometry with per-vertex colours. Used for static architecture (walls, glazing bars,
 * stair steps), which would otherwise cost one draw call per box. The caller must not pass an empty list.
 */
export function mergeBoxes(boxes: readonly BoxSpec[]): BufferGeometry {
  const pieces = boxes.map((box) => {
    const source = new BoxGeometry(box.size[0], box.size[1], box.size[2]);
    place(source, box.position, 0, [1, 1, 1]);
    return normalise(source, box.colour, true);
  });
  const merged = mergeGeometries(pieces, false);
  pieces.forEach((piece) => piece.dispose());
  if (merged === null) throw new Error("mergeBoxes: boxes do not share attributes");
  return merged;
}

/** Triangles of a geometry, indexed or not. */
export function triangleCount(geometry: BufferGeometry): number {
  return (geometry.index !== null ? geometry.index.count : geometry.getAttribute("position").count) / 3;
}
