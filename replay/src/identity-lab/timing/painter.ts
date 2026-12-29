import { type Painter, type Placed, type Scene, Tags } from '../kit/plotter';
import { across, body, matters, REAL_SCALE, stroke } from '../kit/shapes';
import { fontOf } from '../kit/tokens';
import { widthAt } from '../kit/trajectories';

/** Metres between two graduations: the circuit is a scale that closes on itself. */
const STEP_M = 50;
const plates = new Tags(17, 24, 15, 3);
const closePlates = new Tags(32, 32, 24, 12);

/** Point beside the axis, at a distance in pixels whatever the scale. */
const beside = (scene: Scene, place: number, px: number) =>
  scene.along(place, px / scene.camera.scale);

function track(scene: Scene): void {
  const { context, race, tokens, camera } = scene;
  const near = camera.scale >= REAL_SCALE;
  scene.metres();
  if (near) {
    context.fillStyle = tokens['--surface-raised'];
    context.fill(scene.road);
    context.lineWidth = 1 / camera.scale;
    context.strokeStyle = tokens['--road-edge'];
    context.stroke(scene.edges);
  } else {
    context.lineWidth = 1.25 / camera.scale;
    context.strokeStyle = tokens['--road'];
    context.stroke(scene.axis);
  }
  scene.pixels();
  context.strokeStyle = tokens['--line-strong'];
  const step = near ? 10 : STEP_M;
  for (let place = 0; place < race.track.length_m - 0.5 * step; place += step) {
    const main = Math.round(place / step) % 5 === 0;
    context.lineWidth = main ? 1.25 : 0.75;
    const length = main ? 10 : 5;
    // From close up, along the right edge of the road. From far away, across the line.
    const edge = near ? widthAt(race, place).right * camera.scale - 4 : length / 2;
    stroke(context, [beside(scene, place, edge), beside(scene, place, edge - length)]);
  }
  context.textAlign = 'center';
  context.textBaseline = 'middle';
  context.fillStyle = tokens['--text-muted'];
  context.font = fontOf(tokens, 12, '--font-text', 440);
  if (!near) {
    for (const sector of race.track.sectors.slice(1)) {
      const at = beside(scene, sector.start_m, -22);
      context.fillText(`S${sector.number}`, at.x, at.y);
      context.lineWidth = 1.5;
      stroke(context, [beside(scene, sector.start_m, -13), beside(scene, sector.start_m, 13)]);
    }
  }
  const { from, to } = across(scene, race.track.start_line);
  context.strokeStyle = tokens['--accent'];
  context.lineWidth = 2;
  stroke(context, near ? [from, to] : [beside(scene, 0, -18), beside(scene, 0, 18)]);
}

const isAttacker = ({ view }: Scene, { who }: Placed) => who.car === view.pair?.[0];

function cars(scene: Scene): void {
  const { context, tokens, camera } = scene;
  const near = camera.scale >= REAL_SCALE;
  context.textAlign = 'center';
  context.textBaseline = 'middle';
  for (const item of scene.cars) {
    const colour = isAttacker(scene, item) ? tokens['--attack'] : tokens['--text'];
    context.fillStyle = colour;
    context.strokeStyle = colour;
    if (near) {
      const shape = body(scene, item);
      if (matters(scene, item)) context.fill(shape);
      else {
        context.lineWidth = 1.25;
        context.stroke(shape);
      }
      continue;
    }
    // A stroke across the line, like one more graduation that moves.
    const main = matters(scene, item);
    const reach = main ? 11 : 7;
    const [nx, ny] = [-Math.sin(item.pose.heading), -Math.cos(item.pose.heading)];
    context.lineWidth = main ? 4 : 2.5;
    stroke(context, [
      { x: item.at.x - nx * reach, y: item.at.y - ny * reach },
      { x: item.at.x + nx * reach, y: item.at.y + ny * reach },
    ]);
  }
  const first = (item: Placed) =>
    matters(scene, item) ? -1 : item.who.car === scene.view.selected ? -2 : item.who.car;
  const tags = near ? closePlates : plates;
  for (const { car, x, y, far } of tags.place(scene.cars, first, camera.turn)) {
    const main = matters(scene, car);
    if (far) {
      context.strokeStyle = tokens['--line-strong'];
      context.lineWidth = 0.75;
      stroke(context, [car.at, { x: x + 0.3 * (car.at.x - x), y: y + 0.3 * (car.at.y - y) }]);
    }
    const [w, h] = near ? [32, 24] : [24, 18];
    const second = main && scene.view.pair && !isAttacker(scene, car);
    context.fillStyle = isAttacker(scene, car)
      ? tokens['--attack']
      : main && !second
        ? tokens['--select']
        : tokens['--surface'];
    if (main) context.fillRect(x - w / 2, y - h / 2, w, h);
    if (second) {
      context.strokeStyle = tokens['--text'];
      context.lineWidth = 1.5;
      context.strokeRect(x - w / 2, y - h / 2, w, h);
    }
    context.fillStyle = main && !second ? tokens['--on-select'] : tokens['--text'];
    context.font = fontOf(tokens, near ? 17 : 13, '--font-text', 700);
    context.fillText(`${car.who.number}`, x, y + 1);
  }
}

export const painter: Painter = {
  // At the bottom, the room of the button too: it must not hide the number of a car.
  insets: () => ({ top: 30, right: 34, bottom: 62, left: 34 }),
  closest: 9,
  track,
  cars,
};
