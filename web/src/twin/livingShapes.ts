// Curved upholstery geometry for the Living House, computed without WebGL so the rules can be tested.
//
// A "soft" block is a superellipsoid: exponent 1 gives an ellipsoid, small exponents give boxes with
// rounded edges. A crown bulges the top face so cushions look filled, and a lean tilts the upper part of a
// backrest. The renderer turns these arrays into BufferGeometry (LivingFurniture3D.tsx).

export interface SoftBlockOptions {
  /** Half extents along x, y and z, in metres. */
  halfSize: readonly [number, number, number];
  /** Edge squareness: about 0.2 for a hard-edged block, 0.45 for a soft cushion. */
  exponent: number;
  /** Top-face bulge as a fraction of the half height at the centre of the face. 0 is flat. */
  crown: number;
  /** Horizontal shift of the top relative to the base, as a fraction of the half height. Negative leans toward -x. */
  lean: number;
  /** Latitude and longitude segments. */
  segments: readonly [number, number];
}

export interface Mesh {
  positions: number[];
  indices: number[];
}

/** Signed power: keeps the sign of the base while raising its magnitude to the exponent. */
function signedPower(value: number, exponent: number): number {
  return Math.sign(value) * Math.abs(value) ** exponent;
}

/**
 * Vertices and triangle indices of a soft block centred on the origin. Points are laid out in latitude
 * rows; the first and last rows are the bottom and top poles.
 */
export function softBlockMesh(options: SoftBlockOptions): Mesh {
  const [a, b, c] = options.halfSize;
  const [latSegments, lonSegments] = options.segments;
  const positions: number[] = [];
  const indices: number[] = [];

  for (let row = 0; row <= latSegments; row += 1) {
    const phi = -Math.PI / 2 + (Math.PI * row) / latSegments;
    const cosPhi = Math.cos(phi);
    const sinPhi = Math.sin(phi);
    for (let col = 0; col <= lonSegments; col += 1) {
      const theta = -Math.PI + (2 * Math.PI * col) / lonSegments;
      const cosTheta = Math.cos(theta);
      const sinTheta = Math.sin(theta);
      const ux = signedPower(cosPhi, options.exponent) * signedPower(cosTheta, options.exponent);
      const uz = signedPower(cosPhi, options.exponent) * signedPower(sinTheta, options.exponent);
      const uy = signedPower(sinPhi, options.exponent);

      let x = a * ux;
      let y = b * uy;
      const z = c * uz;

      if (uy > 0) {
        // The crown is strongest at the centre of the top face and fades to the edges.
        const centre = Math.max(0, 1 - ux * ux - uz * uz);
        y *= 1 + options.crown * centre;
        x += options.lean * b * uy * uy;
      }

      positions.push(x, y, z);
    }
  }

  const stride = lonSegments + 1;
  for (let row = 0; row < latSegments; row += 1) {
    for (let col = 0; col < lonSegments; col += 1) {
      const i = row * stride + col;
      const j = i + stride;
      indices.push(i, j, i + 1, i + 1, j, j + 1);
    }
  }
  return { positions, indices };
}

/**
 * A closed loop along the equator of a soft block, used as piping (the seam around a cushion). It follows
 * the same superellipse as the block, so the seam sits on the surface even at the rounded corners. The loop is
 * pushed out by `offset` (a fraction of the half size) so the tube does not sink into the fabric.
 */
export function equatorLoop(halfWidth: number, halfDepth: number, exponent: number, points: number, offset: number): [number, number, number][] {
  return Array.from({ length: points }, (_, i) => {
    const theta = (2 * Math.PI * i) / points;
    const cosTheta = Math.cos(theta);
    const sinTheta = Math.sin(theta);
    const scale = 1 + offset;
    return [
      halfWidth * scale * signedPower(cosTheta, exponent),
      0,
      halfDepth * scale * signedPower(sinTheta, exponent),
    ];
  });
}
