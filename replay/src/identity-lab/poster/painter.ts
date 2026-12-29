import { type Painter, type Placed, type Scene, Tags } from '../kit/plotter';
import { across, beyond, body, byImportance, matters, REAL_SCALE, stroke } from '../kit/shapes';
import { fontOf, type Token } from '../kit/tokens';

const discs = new Tags(27, 25, 25, 0, [0, 1, -1, 1.9, -1.9, 2.8, -2.8]);
const smallDiscs = new Tags(22, 20, 20, 0, [0, 1, -1, 1.9, -1.9, 2.8, -2.8]);
const isSmall = ({ size }: Scene) => size.width < 480;
const closeDiscs = new Tags(38, 40, 38, 12);
const MODELS: Token[] = ['--model-1', '--model-2', '--model-3'];

const corners = (scene: Scene, away: number) =>
  scene.race.track.corners.map(({ number, apex, direction }) => ({
    number,
    at: beyond(scene, apex, direction === 'left' ? 1 : 0, away),
  }));

/** The circuit as a sign: one thick band, as wide on a poster as on a stamp. */
function track(scene: Scene): void {
  const { context, race, tokens, camera } = scene;
  const near = camera.scale >= REAL_SCALE;
  scene.metres();
  context.lineJoin = 'round';
  context.fillStyle = tokens['--road'];
  context.strokeStyle = tokens['--road'];
  context.fill(scene.road);
  if (!near) {
    // The band is as wide as a number: the road itself is a third of it.
    context.lineWidth = (isSmall(scene) ? 19 : 26) / camera.scale;
    context.stroke(scene.axis);
  }
  scene.pixels();
  const half = near ? 0 : isSmall(scene) ? 11 : 15;
  const across2 = (place: number, reach: number) => [
    scene.along(place, -reach / camera.scale),
    scene.along(place, reach / camera.scale),
  ];
  for (const sector of race.track.sectors.slice(1)) {
    const { from, to } = across(scene, sector.line);
    context.strokeStyle = tokens['--surface'];
    context.lineWidth = 3;
    stroke(context, near ? [from, to] : across2(sector.start_m, half));
  }
  const { from, to } = across(scene, race.track.start_line);
  context.strokeStyle = tokens['--accent'];
  context.lineWidth = near ? 10 : 7;
  stroke(context, near ? [from, to] : across2(0, 21));
  context.textAlign = 'center';
  context.textBaseline = 'middle';
  context.fillStyle = tokens['--text'];
  context.font = `900 ${near ? 34 : 19}px ${tokens['--font-display']}`;
  for (const { number, at } of corners(scene, near ? 30 : isSmall(scene) ? 20 : 24)) {
    context.fillText(`${number}`, at.x, at.y);
  }
}

function colours(scene: Scene, item: Placed): [string, string] {
  const { tokens, view } = scene;
  if (item.who.car === view.pair?.[0]) return [tokens['--attack'], tokens['--on-attack']];
  if (item.who.car === view.selected || item.who.car === view.pair?.[1]) {
    return [tokens['--select'], tokens['--on-select']];
  }
  return [tokens[MODELS[item.who.model % 3]], tokens['--on-model']];
}

function cars(scene: Scene): void {
  const { context, tokens, camera } = scene;
  const near = camera.scale >= REAL_SCALE;
  context.textAlign = 'center';
  context.textBaseline = 'middle';
  const first = (item: Placed) => (matters(scene, item) ? -1 : item.who.car);
  if (near) {
    for (const item of byImportance(scene)) {
      context.fillStyle = colours(scene, item)[0];
      context.fill(body(scene, item, 2));
    }
    for (const { car, x, y } of closeDiscs.place(scene.cars, first, camera.turn)) {
      const [fill, ink] = colours(scene, car);
      context.fillStyle = fill;
      context.fillRect(x - 19, y - 18, 38, 36);
      context.fillStyle = ink;
      context.font = fontOf(tokens, 24, '--font-display', 900);
      context.fillText(`${car.who.number}`, x, y + 1);
    }
    return;
  }
  // The number of a corner is a landmark: no car may hide it.
  const small = isSmall(scene);
  const blocked = corners(scene, small ? 20 : 24).map(({ at }) => ({ ...at, w: 7, h: 8 }));
  const places = (small ? smallDiscs : discs).place(scene.cars, first, 0, blocked);
  context.strokeStyle = tokens['--road'];
  context.lineWidth = 5;
  for (const { car, x, y } of places) {
    if (x !== car.at.x || y !== car.at.y) stroke(context, [car.at, { x, y }]);
  }
  for (const { car, x, y } of places.reverse()) {
    const [fill, ink] = colours(scene, car);
    const main = matters(scene, car);
    context.beginPath();
    context.arc(x, y, (small ? 0.8 : 1) * (main ? 19 : 12.5), 0, 2 * Math.PI);
    context.fillStyle = fill;
    context.fill();
    context.lineWidth = main ? 4 : 2.5;
    context.strokeStyle = main ? tokens['--on-select'] : tokens['--road'];
    context.stroke();
    context.fillStyle = ink;
    context.font = fontOf(tokens, (small ? 0.84 : 1) * (main ? 20 : 14), '--font-display', 900);
    context.fillText(`${car.who.number}`, x, y + 1);
  }
}

export const painter: Painter = {
  insets: ({ width }) => {
    const side = width < 480 ? 40 : 48;
    return { top: 42, right: side, bottom: 44, left: side };
  },
  closest: 9,
  track,
  cars,
};
