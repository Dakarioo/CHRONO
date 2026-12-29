import { type Painter, type Placed, type Scene, Tags } from '../kit/plotter';
import { across, beyond, body, byImportance, matters, REAL_SCALE, stroke } from '../kit/shapes';
import { fontOf } from '../kit/tokens';

/** Half-size of the mark of a car, in pixels. */
const MARK = 10;

/** A square, a disc or a diamond: the model is read without any colour. */
export function mark(context: CanvasRenderingContext2D, model: number, r: number): void {
  context.beginPath();
  if (model === 0) context.rect(-r, -r, 2 * r, 2 * r);
  else if (model === 1) context.arc(0, 0, r * 1.12, 0, 2 * Math.PI);
  else {
    const d = 1.42 * r;
    context.moveTo(0, -d);
    context.lineTo(d, 0);
    context.lineTo(0, d);
    context.lineTo(-d, 0);
    context.closePath();
  }
}

const corners = (scene: Scene) =>
  scene.race.track.corners.map(({ number, apex, direction }) => ({
    number,
    at: beyond(scene, apex, direction === 'left' ? 1 : 0, 24),
  }));

function track(scene: Scene): void {
  const { context, race, tokens, camera } = scene;
  scene.metres();
  context.fillStyle = tokens['--road'];
  context.fill(scene.road);
  context.lineWidth = 1 / camera.scale;
  context.strokeStyle = tokens['--road-edge'];
  context.stroke(scene.edges);
  scene.pixels();
  context.textAlign = 'center';
  context.textBaseline = 'middle';
  context.lineWidth = 2;
  context.font = fontOf(tokens, 12, '--font-figure', 400);
  for (const sector of race.track.sectors.slice(1)) {
    const { from, to } = across(scene, sector.line);
    context.strokeStyle = tokens['--line-strong'];
    stroke(context, [from, to]);
    const at = beyond(scene, sector.line, 0, 16);
    context.fillStyle = tokens['--text-muted'];
    context.fillText(`S${sector.number}`, at.x, at.y);
  }
  const line = across(scene, race.track.start_line);
  context.strokeStyle = tokens['--accent'];
  context.lineWidth = 4;
  stroke(context, [line.from, line.to]);
  // The number of a corner, in a box as on a control panel.
  for (const { number, at } of corners(scene)) {
    context.lineWidth = 1;
    context.strokeStyle = tokens['--line-strong'];
    context.strokeRect(Math.round(at.x) - 9.5, Math.round(at.y) - 9.5, 19, 19);
    context.fillStyle = tokens['--text-muted'];
    context.fillText(`${number}`, at.x, at.y + 1);
  }
}

function colours(scene: Scene, item: Placed): [string, string] {
  const { tokens, view } = scene;
  if (item.who.car === view.selected || item.who.car === view.pair?.[1]) {
    return [tokens['--select'], tokens['--on-select']];
  }
  if (item.code === 'attack' || item.who.car === view.pair?.[0]) {
    return [tokens['--attack'], tokens['--on-attack']];
  }
  return [tokens['--model-1'], tokens['--on-model']];
}

const plates = new Tags(30, 34, 24, 12);
/** Marks stay on their car as long as there is room, and leave it by one side or the other. */
const marks = new Tags(23, 21, 21, 0, [0, 1, -1, 2, -2, 3, -3]);
const smallMarks = new Tags(19, 17, 17, 0, [0, 1, -1, 2, -2, 3, -3]);
const isSmall = ({ size }: Scene) => size.width < 480;

/** From close up: the cars at their real size, each with its plate beside it. */
function close(scene: Scene): void {
  const { context, tokens } = scene;
  const items = byImportance(scene);
  for (const item of items) {
    context.fillStyle = colours(scene, item)[0];
    context.fill(body(scene, item));
  }
  context.font = fontOf(tokens, 16, '--font-figure', 700);
  const first = (item: Placed) => (matters(scene, item) ? 0 : 1);
  for (const { car, x, y } of plates.place({ ...scene, cars: items }, first, scene.camera.turn)) {
    const [fill, ink] = colours(scene, car);
    context.fillStyle = fill;
    context.fillRect(x - 16, y - 11, 32, 22);
    context.fillStyle = ink;
    context.fillText(`${car.who.number}`, x, y + 1);
  }
}

function cars(scene: Scene): void {
  const { context, tokens, camera } = scene;
  context.textAlign = 'center';
  context.textBaseline = 'middle';
  if (camera.scale >= REAL_SCALE) {
    close(scene);
    return;
  }
  const first = (item: Placed) => (matters(scene, item) ? -1 : item.who.car);
  const boxes = corners(scene).map(({ at }) => ({ ...at, w: 10, h: 10 }));
  const small = isSmall(scene);
  const places = (small ? smallMarks : marks).place(scene, first, 0, boxes);
  context.strokeStyle = tokens['--text'];
  context.lineWidth = 1.5;
  for (const { car, x, y } of places) {
    if (x !== car.at.x || y !== car.at.y) stroke(context, [car.at, { x, y }]);
  }
  for (const { car: item, x, y } of places.reverse()) {
    const [fill, ink] = colours(scene, item);
    const main = matters(scene, item);
    context.save();
    context.translate(x, y);
    mark(context, item.who.model, (small ? 0.8 : 1) * (main ? MARK * 1.35 : MARK));
    context.fillStyle = fill;
    context.fill();
    context.lineWidth = 2;
    context.strokeStyle = tokens['--surface'];
    context.stroke();
    context.fillStyle = ink;
    context.font = fontOf(tokens, main ? 15 : small ? 11 : 12, '--font-figure', 700);
    context.fillText(`${item.who.number}`, 0, 1);
    context.restore();
  }
}

export const painter: Painter = {
  insets: ({ width }) => {
    // On a phone, the button lies under the track, not on it.
    const [side, bottom] = width < 480 ? [46, 74] : [52, 44];
    return { top: 48, right: side, bottom, left: side };
  },
  closest: 9,
  track,
  cars,
};
