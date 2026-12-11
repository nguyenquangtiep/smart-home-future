// Original monochrome artwork for the framed print above the sofa. It is drawn from a short list of
// marks, not copied from any photograph, so no third-party rights are involved.

import { NEUTRAL } from "./livingPalette";

export type ArtMark =
  | { kind: "disc"; x: number; y: number; radius: number; fill: string }
  | { kind: "arc"; x: number; y: number; radius: number; start: number; end: number; stroke: string; width: number }
  | { kind: "line"; x0: number; y0: number; x1: number; y1: number; stroke: string; width: number };

/** Marks in normalised coordinates: (0, 0) top-left, (1, 1) bottom-right. */
export const ARTWORK_MARKS: readonly ArtMark[] = [
  { kind: "disc", x: 0.42, y: 0.52, radius: 0.22, fill: NEUTRAL.stoneGrey },
  { kind: "arc", x: 0.42, y: 0.52, radius: 0.3, start: Math.PI * 1.1, end: Math.PI * 1.9, stroke: NEUTRAL.textileGrey, width: 0.006 },
  { kind: "line", x0: 0.08, y0: 0.74, x1: 0.92, y1: 0.74, stroke: NEUTRAL.graphite, width: 0.004 },
  { kind: "disc", x: 0.7, y: 0.36, radius: 0.045, fill: NEUTRAL.graphite },
];

/** Background of the print: the pearl-white tone of the ceiling. */
export const ARTWORK_BACKGROUND = NEUTRAL.ceilingWhite;

/** Paints the marks onto a canvas of the given pixel size. Only the renderer calls this. */
export function paintArtwork(context: CanvasRenderingContext2D, width: number, height: number): void {
  context.fillStyle = ARTWORK_BACKGROUND;
  context.fillRect(0, 0, width, height);
  const unit = Math.min(width, height);
  for (const mark of ARTWORK_MARKS) {
    if (mark.kind === "disc") {
      context.beginPath();
      context.arc(mark.x * width, mark.y * height, mark.radius * unit, 0, Math.PI * 2);
      context.fillStyle = mark.fill;
      context.fill();
    } else if (mark.kind === "arc") {
      context.beginPath();
      context.arc(mark.x * width, mark.y * height, mark.radius * unit, mark.start, mark.end);
      context.strokeStyle = mark.stroke;
      context.lineWidth = mark.width * unit;
      context.stroke();
    } else {
      context.beginPath();
      context.moveTo(mark.x0 * width, mark.y0 * height);
      context.lineTo(mark.x1 * width, mark.y1 * height);
      context.strokeStyle = mark.stroke;
      context.lineWidth = mark.width * unit;
      context.stroke();
    }
  }
}
