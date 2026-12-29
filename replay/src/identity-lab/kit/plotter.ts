/**
 * The map, without its look.
 *
 * It places the cars with the functions of the viewer, on the records of the engine, then hands the
 * scene to the painter of a direction. A painter chooses lines, shapes and colours. It receives the
 * places already computed and cannot move a car.
 */

import type { Race } from '../../data/race';
import { type Bounds, boundsOf, type Camera, type Size, toScreen } from '../../rendering/camera';
import type { Point } from '../../rendering/frame';
import { type Pose, poseAt } from '../../rendering/pose';
import { type Entrant, entrant } from '../facts';
import type { Tokens } from './tokens';

export interface Insets {
  top: number;
  right: number;
  bottom: number;
  left: number;
}

export interface Placed {
  who: Entrant;
  pose: Pose;
  at: Point;
  /** State recorded by the engine. */
  code: string;
}

/** What is asked of the map: the whole track, or some cars from close up. */
export interface View {
  selected: number | null;
  /** Attacker and target of the attempt that is shown. */
  pair: readonly [number, number] | null;
  follow: readonly number[] | null;
  /**
   * Heading that points to the right when cars are followed, in radians. It is fixed for an attempt:
   * a map that turned with the cars would show a movement that does not exist.
   */
  turn: number;
}

/** Camera of the viewer, whose axes may be turned. `x` and `y` are along the turned axes. */
export interface TurnedCamera extends Camera {
  turn: number;
}

export interface Scene {
  context: CanvasRenderingContext2D;
  race: Race;
  size: Size;
  camera: TurnedCamera;
  tokens: Tokens;
  view: View;
  time: number;
  cars: readonly Placed[];
  /** What the direction lays on the map: a button, a legend. No number goes under it. */
  covers: readonly Box[];
  /** Outline of the road and lines of the track, in metres. */
  road: Path2D;
  edges: Path2D;
  axis: Path2D;
  /** Draw in metres of the track, Y upwards, or in pixels of the screen. */
  metres: () => void;
  pixels: () => void;
  screen: (x: number, y: number) => Point;
  /** Point at a distance along the axis and at a distance to its left, on the screen. */
  along: (progress: number, lateral: number) => Point;
}

export interface Painter {
  insets: (size: Size) => Insets;
  /** Largest scale when some cars are followed, in pixels per metre. */
  closest: number;
  track: (scene: Scene) => void;
  cars: (scene: Scene) => void;
}

/** Radius around a car that reacts to the pointer, in pixels: a target of 44 pixels. */
const REACH_PX = 22;

export function fitIn(bounds: Bounds, size: Size, insets: Insets): Camera {
  const width = Math.max(40, size.width - insets.left - insets.right);
  const height = Math.max(40, size.height - insets.top - insets.bottom);
  const scale = Math.min(
    width / Math.max(1, bounds.maxX - bounds.minX),
    height / Math.max(1, bounds.maxY - bounds.minY),
  );
  // The centre of the free area, not the one of the canvas.
  const [dx, dy] = [(insets.left - insets.right) / 2, (insets.top - insets.bottom) / 2];
  return {
    x: (bounds.minX + bounds.maxX) / 2 - dx / scale,
    y: (bounds.minY + bounds.maxY) / 2 + dy / scale,
    scale,
  };
}

const turned = (x: number, y: number, turn: number): [number, number] => {
  const [cos, sin] = [Math.cos(turn), Math.sin(turn)];
  return [x * cos + y * sin, y * cos - x * sin];
};

const loop = (path: Path2D, x: readonly number[], y: readonly number[]) => {
  for (let k = 0; k <= x.length; k++) {
    const i = k % x.length;
    if (k) path.lineTo(x[i], y[i]);
    else path.moveTo(x[i], y[i]);
  }
};

export class Plotter {
  private readonly bounds: Bounds;
  private readonly road = new Path2D();
  private readonly edges = new Path2D();
  private readonly axis = new Path2D();
  private readonly entrants: Entrant[];
  private size: Size = { width: 0, height: 0 };
  private covers: readonly Box[] = [];
  private ratio = 1;
  private view: View = { selected: null, pair: null, follow: null, turn: 0 };
  private camera: TurnedCamera = { x: 0, y: 0, scale: 1, turn: 0 };
  private cars: Placed[] = [];
  private trackIsOld = true;
  private image = 0;
  private time = 0;

  constructor(
    private readonly race: Race,
    private readonly painter: Painter,
    private tokens: Tokens,
    private readonly trackCanvas: HTMLCanvasElement,
    private readonly carCanvas: HTMLCanvasElement,
  ) {
    const { left, right, axis } = race.track;
    this.bounds = boundsOf(left, right);
    loop(this.road, left.x_m, left.y_m);
    // Back along the other edge: a band, even where the track would cross itself.
    for (let k = right.x_m.length; k >= 0; k--) {
      const i = k % right.x_m.length;
      this.road.lineTo(right.x_m[i], right.y_m[i]);
    }
    this.road.closePath();
    loop(this.edges, left.x_m, left.y_m);
    loop(this.edges, right.x_m, right.y_m);
    loop(this.axis, axis.x_m, axis.y_m);
    this.entrants = race.starters.map((_, car) => entrant(race, car));
  }

  resize(width: number, height: number, ratio: number, covers: readonly Box[] = []): void {
    this.size = { width, height };
    this.covers = covers;
    this.ratio = ratio;
    for (const canvas of [this.trackCanvas, this.carCanvas]) {
      canvas.width = Math.round(width * ratio);
      canvas.height = Math.round(height * ratio);
    }
    this.trackIsOld = true;
    this.draw(this.time);
  }

  setView(view: View): void {
    this.view = view;
    this.refresh();
  }

  /** The fonts have just arrived: the texts of the map must be drawn again. */
  setTokens(tokens: Tokens): void {
    this.tokens = tokens;
    this.refresh();
  }

  refresh(): void {
    this.trackIsOld = true;
    cancelAnimationFrame(this.image);
    this.image = requestAnimationFrame(() => this.draw(this.time));
  }

  destroy(): void {
    cancelAnimationFrame(this.image);
  }

  carAt(px: number, py: number): number | null {
    let best: number | null = null;
    let least = REACH_PX;
    for (const { who, at } of this.cars) {
      const distance = Math.hypot(at.x - px, at.y - py);
      if (distance <= least) {
        least = distance;
        best = who.car;
      }
    }
    return best;
  }

  draw(time: number): void {
    this.time = time;
    if (!this.size.width || !this.size.height) return;
    this.place(time);
    const camera = this.aim();
    if (
      camera.x !== this.camera.x ||
      camera.y !== this.camera.y ||
      camera.scale !== this.camera.scale ||
      camera.turn !== this.camera.turn
    ) {
      this.camera = camera;
      this.trackIsOld = true;
    }
    for (const item of this.cars) {
      item.at = this.screen(item.pose.x, item.pose.y);
    }
    if (this.trackIsOld) this.paint(this.trackCanvas, this.painter.track);
    this.trackIsOld = false;
    this.paint(this.carCanvas, this.painter.cars);
    // Lets the tests compare the image with the records, whatever the direction.
    const { dataset } = this.carCanvas;
    dataset.time = String(time);
    dataset.cars = String(this.cars.length);
    const { x, y, scale, turn } = this.camera;
    dataset.camera = [x, y, scale, turn].join(' ');
  }

  /** The function of the viewer, after the turn of the axes. */
  private readonly screen = (x: number, y: number): Point => {
    const [u, v] = turned(x, y, this.camera.turn);
    return toScreen(this.camera, this.size, u, v);
  };

  private place(time: number): void {
    const { positions, starters, frame, manifest } = this.race;
    const slice = positions.peek(time);
    this.cars = [];
    if (!slice) return;
    for (let car = 0; car < starters.length; car++) {
      const pose = poseAt(frame, slice, car, time);
      if (!pose) continue;
      const code = manifest.states[slice.state(pose.row)];
      this.cars.push({ who: this.entrants[car], pose, at: { x: 0, y: 0 }, code });
    }
  }

  private aim(): TurnedCamera {
    const insets = this.painter.insets(this.size);
    const whole = { ...fitIn(this.bounds, this.size, insets), turn: 0 };
    const { follow, turn } = this.view;
    const seen = follow ? this.cars.filter((item) => follow.includes(item.who.car)) : [];
    // A car that is not on the track cannot be followed: the whole track is shown instead.
    if (!seen.length) return whole;
    const places = seen.map((item) => turned(item.pose.x, item.pose.y, turn));
    const box = boundsOf({ x_m: places.map(([u]) => u), y_m: places.map(([, v]) => v) });
    // Around an attempt the road goes across the view: its width and its edges are enough.
    const [halfX, halfY] = [24, this.view.pair ? 9 : 24].map((least, k) =>
      Math.max(least, (0.18 * (k ? this.size.height : this.size.width)) / this.painter.closest),
    );
    const near = {
      minX: box.minX - halfX,
      maxX: box.maxX + halfX,
      minY: box.minY - halfY,
      maxY: box.maxY + halfY,
    };
    // The road goes out of the view on both sides: half of the room for the texts is enough.
    const slim = { ...insets, top: insets.top / 2, bottom: insets.bottom / 2 };
    const fitted = fitIn(near, this.size, this.view.pair ? slim : insets);
    // Two cars far apart: each still needs, at its edge of the view, the room of its number.
    const apart = fitIn(box, this.size, insets);
    const scale = Math.max(whole.scale, Math.min(this.painter.closest, fitted.scale, apart.scale));
    const [dx, dy] = [(insets.left - insets.right) / 2, (insets.top - insets.bottom) / 2];
    return {
      x: (near.minX + near.maxX) / 2 - dx / scale,
      y: (near.minY + near.maxY) / 2 + dy / scale,
      scale,
      turn,
    };
  }

  private paint(canvas: HTMLCanvasElement, painter: (scene: Scene) => void): void {
    const context = canvas.getContext('2d');
    if (!context) return;
    context.setTransform(1, 0, 0, 1, 0, 0);
    context.clearRect(0, 0, canvas.width, canvas.height);
    const { race, size, camera, ratio } = this;
    const pixels = () => context.setTransform(ratio, 0, 0, ratio, 0, 0);
    const metres = () => {
      const unit = camera.scale * ratio;
      const [cos, sin] = [unit * Math.cos(camera.turn), unit * Math.sin(camera.turn)];
      context.setTransform(
        cos,
        sin,
        sin,
        -cos,
        (size.width / 2 - camera.x * camera.scale) * ratio,
        (size.height / 2 + camera.y * camera.scale) * ratio,
      );
    };
    const { screen } = this;
    pixels();
    painter({
      context,
      race,
      size,
      camera,
      tokens: this.tokens,
      view: this.view,
      time: this.time,
      cars: this.cars,
      covers: this.covers,
      road: this.road,
      edges: this.edges,
      axis: this.axis,
      metres,
      pixels,
      screen,
      along: (progress, lateral) => {
        const { x, y } = race.frame.point(progress, lateral);
        return screen(x, y);
      },
    });
  }
}

// Texts beside the cars ---------------------------------------------------------------------------

export interface Tag {
  car: Placed;
  /** Centre of the text. */
  x: number;
  y: number;
  /** Whether the text had to leave its car: a line must then join them. */
  far: boolean;
}

/** Area that no text may cover: its centre, half of its width and half of its height. */
export interface Box {
  x: number;
  y: number;
  w: number;
  h: number;
}

/** Angles from the side of the road at which a number may stand, when both sides are full. */
const LEANS = [0.6, -0.6, 1.2, -1.2];

/**
 * Places for the numbers beside the cars: inside the drawing, without one hiding another.
 *
 * The number moves away from its car when there is no room, never the car. The last place of each
 * number is tried first, so that it does not jump from one side to the other at each image.
 */
export class Tags {
  private readonly last = new Map<number, number>();
  /** Places to try: reaches to the left of the car, and angle from there. */
  private readonly spots: readonly (readonly [number, number])[];

  constructor(
    private readonly reach: number,
    private readonly width: number,
    private readonly height: number,
    /** Radius of the mark of a car, that no text may cover. */
    private readonly mark = 4,
    /**
     * Places beside the road, in reaches to the left of the car. With a first place of 0, the
     * number is the mark of the car: it leaves its place only when another number is already there.
     */
    private readonly steps: readonly number[] = [1, -1, 1.8, -1.8, 2.7, -2.7, 3.6, -3.6],
  ) {
    const leaning = steps.filter(Boolean).flatMap((step) => LEANS.map((lean) => [step, lean]));
    this.spots = [...steps.map((step) => [step, 0]), ...leaning] as [number, number][];
  }

  place(
    { cars, size, covers }: Pick<Scene, 'cars' | 'size' | 'covers'>,
    first: (car: Placed) => number,
    turn = 0,
    blocked: readonly Box[] = [],
  ): Tag[] {
    const taken: Box[] = [...blocked, ...covers];
    if (this.steps[0] !== 0) {
      taken.push(...cars.map(({ at }) => ({ ...at, w: this.mark, h: this.mark })));
    }
    const { width, height, reach } = this;
    const over = (spot: Point) => (box: Box) =>
      Math.abs(box.x - spot.x) <= box.w + width / 2 &&
      Math.abs(box.y - spot.y) <= box.h + height / 2;
    const within = ({ x, y }: Point, w: number, h: number) =>
      x >= w && y >= h && x <= size.width - w && y <= size.height - h;
    const tags: Tag[] = [];
    for (const car of [...cars].sort((a, b) => first(a) - first(b))) {
      const { at, pose, who } = car;
      const side = pose.heading - turn;
      const spots = this.spots.map(([step, lean]) => ({
        // To the left of the car on the track. Y goes down on a screen.
        x: at.x - Math.sin(side + lean) * step * reach,
        y: at.y - Math.cos(side + lean) * step * reach,
      }));
      // A car out of the view keeps its number beside it, out of the view too.
      const seen = within(at, 0, 0);
      const inside = (spot: Point) => !seen || within(spot, width / 2, height / 2);
      const free = (spot: Point) => inside(spot) && !taken.some(over(spot));
      const before = this.last.get(who.car) ?? 0;
      // Back beside the car as soon as there is room for it.
      let chosen = spots.findIndex((spot, k) => k <= before && free(spot));
      if (chosen < 0) chosen = spots.findIndex(free);
      if (chosen < 0) {
        // No room at all: the place that hides the least.
        const hidden = spots.map((spot) =>
          inside(spot) ? taken.filter(over(spot)).length : Number.POSITIVE_INFINITY,
        );
        chosen = hidden.indexOf(Math.min(...hidden));
      }
      this.last.set(who.car, chosen);
      const spot = spots[chosen];
      taken.push({ ...spot, w: width / 2, h: height / 2 });
      const [step, lean] = this.spots[chosen];
      tags.push({ car, ...spot, far: Math.abs(step) > 1 || lean !== 0 });
    }
    return tags;
  }
}
