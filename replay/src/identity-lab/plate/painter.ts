import { boundsOf } from '../../rendering/camera';
import { type Box, type Painter, type Placed, type Scene, Tags } from '../kit/plotter';
import { across, beyond, body, matters, REAL_SCALE, stroke } from '../kit/shapes';
import { fontOf } from '../kit/tokens';
import { annotated, letterOf } from './letters';

const balloons = new Tags(25, 23, 23, 5);
const smallBalloons = new Tags(23, 19, 19, 5);
const closeBalloons = new Tags(40, 28, 28, 14);

interface XY {
  x: number;
  y: number;
}

/** Arrow head of a dimension line: long and thin, as drawn with a pen. */
function arrow(context: CanvasRenderingContext2D, at: XY, angle: number): void {
  context.save();
  context.translate(at.x, at.y);
  context.rotate(angle);
  context.beginPath();
  context.moveTo(0, 0);
  context.lineTo(-10, -2.6);
  context.lineTo(-10, 2.6);
  context.closePath();
  context.fill();
  context.restore();
}

/** Length written between two arrows. The value is the one of the outline of the track. */
function dimension(scene: Scene, a: XY, b: XY, text: string): void {
  const { context, tokens } = scene;
  const angle = Math.atan2(b.y - a.y, b.x - a.x);
  context.strokeStyle = tokens['--line-strong'];
  context.fillStyle = tokens['--line-strong'];
  context.lineWidth = 0.75;
  stroke(context, [a, b]);
  arrow(context, b, angle);
  arrow(context, a, angle + Math.PI);
  context.save();
  context.translate((a.x + b.x) / 2, (a.y + b.y) / 2);
  context.rotate(angle);
  context.font = fontOf(tokens, 12, '--font-figure', 500);
  const half = context.measureText(text).width / 2 + 5;
  context.fillStyle = tokens['--surface'];
  context.fillRect(-half, -8, 2 * half, 16);
  context.fillStyle = tokens['--text'];
  context.fillText(text, 0, 1);
  context.restore();
}

function dimensions(scene: Scene): void {
  const { race, screen, context, tokens } = scene;
  const { minX, maxX, minY, maxY } = boundsOf(race.track.left, race.track.right);
  const [low, high] = [screen(minX, minY), screen(maxX, maxY)];
  const [below, aside] = [low.y + 52, low.x - 52];
  context.strokeStyle = tokens['--line'];
  context.lineWidth = 0.75;
  stroke(context, [
    { x: low.x, y: low.y + 8 },
    { x: low.x, y: below + 6 },
  ]);
  stroke(context, [
    { x: high.x, y: low.y + 8 },
    { x: high.x, y: below + 6 },
  ]);
  stroke(context, [
    { x: low.x - 8, y: low.y },
    { x: aside - 6, y: low.y },
  ]);
  stroke(context, [
    { x: low.x - 8, y: high.y },
    { x: aside - 6, y: high.y },
  ]);
  dimension(scene, { x: low.x, y: below }, { x: high.x, y: below }, `${Math.round(maxX - minX)} m`);
  dimension(scene, { x: aside, y: low.y }, { x: aside, y: high.y }, `${Math.round(maxY - minY)} m`);
}

const isRoomy = ({ size }: Scene) => size.width >= 620;

/** Circle of each corner, inside the bend, where the cars do not go. */
const corners = (scene: Scene) =>
  scene.race.track.corners.map((corner) => {
    const inner = corner.direction === 'left' ? 0 : 1;
    const at = beyond(scene, corner.apex, inner, isRoomy(scene) ? 34 : 22);
    return { corner, inner, at };
  });

function distance({ context, tokens }: Scene, place: number, at: XY): void {
  context.font = fontOf(tokens, 11, '--font-figure', 400);
  context.fillStyle = tokens['--text-muted'];
  context.fillText(`${place} m`, at.x, at.y);
}

/** Distances written along the road, on the side where no corner is in the way. */
const stations = (scene: Scene) =>
  [500, 1000, 1500]
    .filter((place) => place < scene.race.track.length_m)
    .map((place) => {
      const sides = [-25, 25].map((px) => scene.along(place, px / scene.camera.scale));
      const room = sides.map((side) =>
        Math.min(...corners(scene).map(({ at }) => Math.hypot(at.x - side.x, at.y - side.y))),
      );
      return { place, at: sides[room[0] > 34 || room[0] >= room[1] ? 0 : 1] };
    });

function track(scene: Scene): void {
  const { context, race, tokens, camera } = scene;
  const near = camera.scale >= REAL_SCALE;
  const roomy = isRoomy(scene);
  scene.metres();
  context.fillStyle = tokens['--road'];
  context.fill(scene.road);
  context.lineWidth = 1.5 / camera.scale;
  context.strokeStyle = tokens['--road-edge'];
  context.stroke(scene.edges);
  // Centre line of a drawing: a long dash, a short one.
  context.lineWidth = 0.75 / camera.scale;
  context.setLineDash([14, 4, 3, 4].map((value) => value / camera.scale));
  context.stroke(scene.axis);
  context.setLineDash([]);
  scene.pixels();
  context.textAlign = 'center';
  context.textBaseline = 'middle';
  const outside = (place: number, px: number) => scene.along(place, px / camera.scale);
  const step = near ? 10 : 100;
  for (let place = step; place < race.track.length_m - 0.3 * step; place += step) {
    const main = Math.round(place / step) % 5 === 0;
    const half = near ? 8 * camera.scale : 9;
    context.strokeStyle = tokens['--line-strong'];
    context.lineWidth = main ? 1 : 0.5;
    stroke(context, [outside(place, -half), outside(place, half)]);
    if (main && near) distance(scene, place, outside(place, half + 12));
  }
  if (!near && roomy) for (const { place, at } of stations(scene)) distance(scene, place, at);
  for (const { corner, inner, at } of corners(scene)) {
    context.strokeStyle = tokens['--line-strong'];
    context.lineWidth = 0.75;
    const ends = across(scene, corner.apex);
    stroke(context, [inner ? ends.to : ends.from, at]);
    context.beginPath();
    context.arc(at.x, at.y, 9, 0, 2 * Math.PI);
    context.fillStyle = tokens['--surface'];
    context.fill();
    context.stroke();
    context.fillStyle = tokens['--text'];
    context.font = fontOf(tokens, 13, '--font-text', 600);
    context.fillText(`${corner.number}`, at.x, at.y + 1);
    if (roomy) {
      context.font = fontOf(tokens, 12, '--font-text', 400, 'italic');
      context.fillStyle = tokens['--text-muted'];
      context.fillText(`R ${Math.round(corner.radius_m)}`, at.x, at.y + 17);
    }
  }
  for (const sector of race.track.sectors.slice(1)) {
    const ends = across(scene, sector.line);
    context.strokeStyle = tokens['--line-strong'];
    context.lineWidth = 1.5;
    stroke(context, [ends.from, ends.to]);
  }
  const { from, to } = across(scene, race.track.start_line);
  context.lineWidth = 3;
  stroke(context, [from, to]);
  if (!near) {
    // The direction of the race: an arrow along the axis, right after the line.
    const [a, b] = [outside(8, -20), outside(66, -20)];
    context.lineWidth = 1;
    stroke(context, [a, b]);
    context.fillStyle = tokens['--line-strong'];
    arrow(context, b, Math.atan2(b.y - a.y, b.x - a.x));
    if (roomy) dimensions(scene);
  }
}

/** The events of the notes, marked where they happened: a cross and its letter. */
function notes(scene: Scene): XY[] {
  const { context, race, tokens, camera, time } = scene;
  const events = annotated(race, time).filter((event) => event.place_m !== null);
  // The distances written along the road keep their place.
  const taken: XY[] = isRoomy(scene) ? stations(scene).map(({ at }) => at) : [];
  context.lineWidth = 1.25;
  events.reverse().forEach((event, rank) => {
    const at = scene.along(event.place_m ?? 0, 0);
    // Outside the track first, then inside it, further and further until there is room.
    const spots = [-1, 1].flatMap((side) =>
      [30, 39, 48, 57, 66].map((away) =>
        scene.along(event.place_m ?? 0, (side * away) / camera.scale),
      ),
    );
    const clear = (spot: XY) =>
      taken.every((other) => Math.hypot(other.x - spot.x, other.y - spot.y) >= 17);
    const inside = ({ x, y }: XY) =>
      x > 9 && y > 9 && x < scene.size.width - 9 && y < scene.size.height - 9;
    const spot = spots.find((one) => inside(one) && clear(one)) ?? spots[0];
    taken.push(spot);
    const ink = rank === 0 ? tokens['--accent'] : tokens['--line-strong'];
    context.strokeStyle = ink;
    context.fillStyle = ink;
    context.lineWidth = rank === 0 ? 1.5 : 0.75;
    stroke(context, [at, spot]);
    stroke(context, [
      { x: at.x - 4, y: at.y - 4 },
      { x: at.x + 4, y: at.y + 4 },
    ]);
    stroke(context, [
      { x: at.x - 4, y: at.y + 4 },
      { x: at.x + 4, y: at.y - 4 },
    ]);
    context.fillStyle = rank === 0 ? tokens['--accent'] : tokens['--surface'];
    context.fillRect(spot.x - 8, spot.y - 8, 16, 16);
    context.strokeRect(spot.x - 8, spot.y - 8, 16, 16);
    context.fillStyle = rank === 0 ? tokens['--on-accent'] : tokens['--text'];
    context.font = fontOf(tokens, 14, '--font-text', 600, 'italic');
    context.fillText(letterOf(race, event.id), spot.x, spot.y);
  });
  return taken;
}

/** Solid, open or half solid: the model of a car without any colour. */
function spot(scene: Scene, { at, who }: Placed, r: number): void {
  const { context, tokens } = scene;
  context.beginPath();
  context.arc(at.x, at.y, r, 0, 2 * Math.PI);
  context.fillStyle = who.model === 0 ? tokens['--text'] : tokens['--surface'];
  context.fill();
  if (who.model === 2) {
    context.beginPath();
    context.arc(at.x, at.y, r, 0, Math.PI);
    context.fillStyle = tokens['--text'];
    context.fill();
  }
  context.beginPath();
  context.arc(at.x, at.y, r, 0, 2 * Math.PI);
  context.lineWidth = 1.25;
  context.strokeStyle = tokens['--text'];
  context.stroke();
}

function cars(scene: Scene): void {
  const { context, tokens, camera, view } = scene;
  const near = camera.scale >= REAL_SCALE;
  context.textAlign = 'center';
  context.textBaseline = 'middle';
  const noted = view.pair ? [] : notes(scene);
  const first = (item: Placed) => (matters(scene, item) ? -1 : item.who.car);
  const blocked: Box[] = near
    ? []
    : [
        // The radius is written under the number of the corner, when there is room for it.
        ...corners(scene).map(({ at }) =>
          isRoomy(scene) ? { x: at.x, y: at.y + 6, w: 12, h: 17 } : { ...at, w: 10, h: 10 },
        ),
        ...noted.map((at) => ({ ...at, w: 9, h: 9 })),
      ];
  const small = !near && !isRoomy(scene);
  const tags = (near ? closeBalloons : small ? smallBalloons : balloons).place(
    scene,
    first,
    camera.turn,
    blocked,
  );
  // Radius of the balloon that holds the number of a car.
  const r = near ? 13 : small ? 9 : 10.5;
  context.strokeStyle = tokens['--line-strong'];
  context.lineWidth = 0.75;
  for (const { car, x, y } of tags) {
    const length = Math.hypot(x - car.at.x, y - car.at.y) || 1;
    const share = (length - r) / length;
    const end = { x: car.at.x + (x - car.at.x) * share, y: car.at.y + (y - car.at.y) * share };
    stroke(context, [car.at, end]);
  }
  for (const item of scene.cars) {
    const attacker = item.who.car === view.pair?.[0];
    if (!near) {
      spot(scene, item, matters(scene, item) ? 5.5 : 4);
      continue;
    }
    const shape = body(scene, item);
    context.fillStyle = attacker ? tokens['--attack'] : tokens['--surface-raised'];
    context.fill(shape);
    context.lineWidth = 1.25;
    context.strokeStyle = tokens['--text'];
    context.stroke(shape);
  }
  for (const { car, x, y } of tags) {
    const main = matters(scene, car);
    const attacker = car.who.car === view.pair?.[0];
    context.beginPath();
    context.arc(x, y, main ? r + 2 : r, 0, 2 * Math.PI);
    context.fillStyle = attacker
      ? tokens['--attack']
      : main
        ? tokens['--text']
        : tokens['--surface-raised'];
    context.fill();
    context.lineWidth = 1;
    context.strokeStyle = attacker ? tokens['--attack'] : tokens['--line-strong'];
    context.stroke();
    context.fillStyle = main ? tokens['--on-attack'] : tokens['--text'];
    context.font = fontOf(tokens, near || main ? 14 : small ? 11 : 12, '--font-figure', 700);
    context.fillText(`${car.who.number}`, x, y + 1);
  }
}

export const painter: Painter = {
  insets: ({ width }) =>
    width < 620
      ? { top: 34, right: 54, bottom: 64, left: 46 }
      : { top: 36, right: 50, bottom: 66, left: 76 },
  closest: 9,
  track,
  cars,
};
