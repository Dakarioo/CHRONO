/** Shapes that several painters need. They take the place and the size of a car from the race. */

import type { Placed, Scene } from './plotter';

/** Scale from which a car is drawn at its real size, in pixels per metre. */
export const REAL_SCALE = 3.6;

/** Outline of a car seen from above, at its real size, turned like the car. */
export function body(scene: Scene, { at, pose, who }: Placed, grow = 0): Path2D {
  const { length_m, width_m } = scene.race.starters[who.car].vehicle;
  const { scale } = scene.camera;
  const [half, side] = [0.5 * length_m * scale + grow, 0.5 * width_m * scale + grow];
  const angle = pose.heading - scene.camera.turn;
  const [cos, sin] = [Math.cos(angle), Math.sin(angle)];
  const path = new Path2D();
  const points = [
    [-half, -side],
    [half - 0.7 * side, -side],
    [half, -0.45 * side],
    [half, 0.45 * side],
    [half - 0.7 * side, side],
    [-half, side],
  ];
  points.forEach(([x, y], rank) => {
    // Angles go the other way on a screen, where Y goes down.
    const [px, py] = [at.x + x * cos + y * sin, at.y - x * sin + y * cos];
    if (rank) path.lineTo(px, py);
    else path.moveTo(px, py);
  });
  path.closePath();
  return path;
}

/** Ends on the screen of a line across the road, given in metres. */
export function across(scene: Scene, line: readonly (readonly number[])[]) {
  const [from, to] = line.map(([x, y]) => scene.screen(x, y));
  return { from, to };
}

/** Point beyond one end of a line across the road: where the text of a corner goes. */
export function beyond(
  scene: Scene,
  line: readonly (readonly number[])[],
  side: 0 | 1,
  away: number,
): { x: number; y: number } {
  const { from, to } = across(scene, line);
  const [a, b] = side ? [from, to] : [to, from];
  const length = Math.hypot(b.x - a.x, b.y - a.y) || 1;
  return { x: b.x + ((b.x - a.x) / length) * away, y: b.y + ((b.y - a.y) / length) * away };
}

export const stroke = (
  context: CanvasRenderingContext2D,
  points: readonly { x: number; y: number }[],
): void => {
  context.beginPath();
  points.forEach(({ x, y }, rank) => {
    if (rank) context.lineTo(x, y);
    else context.moveTo(x, y);
  });
  context.stroke();
};

/** The selected car last, the cars at the front of the race above the others. */
export function byImportance(scene: Scene): Placed[] {
  const { view, race, time } = scene;
  const slice = race.positions.peek(time);
  const rank = (item: Placed) => {
    if (item.who.car === view.selected || view.pair?.includes(item.who.car)) return -1;
    return slice ? slice.position(item.pose.row) : 0;
  };
  return [...scene.cars].sort((a, b) => rank(b) - rank(a));
}

/** Whether a car is one of those that the screen is about. */
export const matters = ({ view }: Scene, { who }: Placed): boolean =>
  who.car === view.selected || (view.pair?.includes(who.car) ?? false);
