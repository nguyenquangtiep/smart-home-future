// Window frame for a full-height glass wall. The frame is drawn as slim metal bars: head and sill rails,
// end jambs, and evenly spaced mullions. Pure geometry, so the layout can be tested without WebGL.

export interface FrameBar {
  /** Centre of the bar, in metres (x, y, z). */
  centre: [number, number, number];
  /** Full size of the bar, in metres (x, y, z). */
  size: [number, number, number];
}

export interface GlazingSpec {
  /** Start and end of the glass along the wall, in metres. */
  from: number;
  to: number;
  /** Position of the wall face the glass sits in, across the wall (z when along x, x when along z). */
  line: number;
  /** Bottom and top of the glass, in metres above the floor. */
  bottom: number;
  top: number;
  /** Wall the glass lies in. */
  along: "x" | "z";
  /** Distance between mullions, in metres. */
  mullionSpacing: number;
  /** Width of a frame bar, in metres. */
  barWidth: number;
}

/** Frame bars for one glass wall: head, sill, two jambs, and the interior mullions. */
export function glazingFrame(spec: GlazingSpec): FrameBar[] {
  const { from, to, line, bottom, top, along, mullionSpacing, barWidth } = spec;
  const length = to - from;
  const height = top - bottom;
  const mid = (from + to) / 2;

  // Coordinates are built in (along, across, up) and mapped to (x, y, z) at the end.
  const toXyz = (a: number, _across: number, up: number): [number, number, number] =>
    along === "x" ? [a, up, line] : [line, up, a];
  const toSize = (alongSize: number, acrossSize: number, upSize: number): [number, number, number] =>
    along === "x" ? [alongSize, upSize, acrossSize] : [acrossSize, upSize, alongSize];

  const bars: FrameBar[] = [
    { centre: toXyz(mid, 0, top - barWidth / 2), size: toSize(length, barWidth, barWidth) },
    { centre: toXyz(mid, 0, bottom + barWidth / 2), size: toSize(length, barWidth, barWidth) },
    { centre: toXyz(from + barWidth / 2, 0, bottom + height / 2), size: toSize(barWidth, barWidth, height) },
    { centre: toXyz(to - barWidth / 2, 0, bottom + height / 2), size: toSize(barWidth, barWidth, height) },
  ];

  const count = Math.max(0, Math.ceil(length / mullionSpacing) - 1);
  for (let i = 1; i <= count; i += 1) {
    const position = from + (length * i) / (count + 1);
    bars.push({ centre: toXyz(position, 0, bottom + height / 2), size: toSize(barWidth, barWidth, height) });
  }
  return bars;
}
