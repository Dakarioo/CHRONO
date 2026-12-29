/**
 * Drawing of the track and of the cars on two canvases, one above the other.
 *
 * React knows nothing of what happens here at each image. The track is only drawn again when the
 * camera moves; the cars, at each change of time.
 */

import { rowAt } from '../data/positions';
import type { Race } from '../data/race';
import { type Bounds, boundsOf, type Camera, fitAll, type Size, toScreen, zoomAt } from './camera';
import type { Point } from './frame';
import { type Pose, poseAt } from './pose';
import { COLOURS, modelColours } from './theme';

export interface Layers {
  axis: boolean;
  sectors: boolean;
  corners: boolean;
  grid: boolean;
}

export interface View {
  selected: number | null;
  compared: number | null;
  /** Cars of the attempt being watched again: the attacker, then its target. */
  pair: readonly [number, number] | null;
  follow: boolean;
  layers: Layers;
}

/** Length of a car on the screen, in pixels, from which it is drawn at its real size. */
const REAL_SIZE_PX = 24;
const MARKER_PX = 9;
/** Half-width of the area around a car that reacts to the pointer. */
const REACH_PX = 16;
const FOLLOW_SCALE = 8;
const FONT = '600 11px system-ui, "Segoe UI", sans-serif';

interface Shown {
  car: number;
  pose: Pose;
  state: string;
  at: Point;
}

export class MapRenderer {
  camera: Camera;
  private view: View = {
    selected: null,
    compared: null,
    pair: null,
    follow: false,
    layers: { axis: false, sectors: true, corners: true, grid: true },
  };
  private size: Size = { width: 0, height: 0 };
  private ratio = 1;
  private readonly bounds: Bounds;
  private readonly road: Path2D;
  private readonly edges: Path2D;
  private readonly axis: Path2D;
  private readonly colours: Map<string, string>;
  private shown: Shown[] = [];
  private time = 0;
  private trackIsOld = true;
  private image = 0;
  /** Whether the whole track must stay in the view when the window changes. */
  private whole = true;
  /** Duration of the last drawings, in milliseconds, for the measurements. */
  readonly costs: number[] = [];

  constructor(
    private readonly race: Race,
    private readonly trackCanvas: HTMLCanvasElement,
    private readonly carCanvas: HTMLCanvasElement,
  ) {
    const { left, right, axis } = race.track;
    this.bounds = boundsOf(left, right);
    this.camera = fitAll(this.bounds, { width: 800, height: 600 });
    this.colours = modelColours(race.manifest.cars.map((car) => car.vehicle.id));
    const loop = (path: Path2D, x: number[], y: number[], backwards = false) => {
      const count = x.length;
      for (let k = 0; k <= count; k++) {
        const i = (backwards ? count - k : k) % count;
        if (k === 0) path.moveTo(x[i], y[i]);
        else path.lineTo(x[i], y[i]);
      }
    };
    // Along the left edge, then back along the right one: a band, even where the track crosses
    // itself.
    this.road = new Path2D();
    loop(this.road, left.x_m, left.y_m);
    const count = right.x_m.length;
    for (let k = 0; k <= count; k++) {
      const i = (count - k) % count;
      this.road.lineTo(right.x_m[i], right.y_m[i]);
    }
    this.road.closePath();
    this.edges = new Path2D();
    loop(this.edges, left.x_m, left.y_m);
    loop(this.edges, right.x_m, right.y_m);
    this.axis = new Path2D();
    loop(this.axis, axis.x_m, axis.y_m);
  }

  resize(width: number, height: number, ratio: number): void {
    this.size = { width, height };
    this.ratio = ratio;
    for (const canvas of [this.trackCanvas, this.carCanvas]) {
      canvas.width = Math.round(width * ratio);
      canvas.height = Math.round(height * ratio);
    }
    if (this.whole) this.camera = fitAll(this.bounds, this.size);
    // A canvas that changes size is empty. Drawing now, not at the next image, avoids a flicker.
    cancelAnimationFrame(this.image);
    this.trackIsOld = true;
    this.draw(this.time);
  }

  setView(view: View): void {
    const started = view.follow && !this.view.follow;
    const other = view.selected !== this.view.selected || view.pair !== this.view.pair;
    this.view = view;
    if (view.follow && (started || other) && this.camera.scale < FOLLOW_SCALE) {
      this.camera = { ...this.camera, scale: FOLLOW_SCALE };
      this.whole = false;
    }
    this.refresh();
  }

  /** Draw again at the next image: the camera, the selection or the size has changed. */
  refresh(): void {
    this.trackIsOld = true;
    cancelAnimationFrame(this.image);
    this.image = requestAnimationFrame(() => this.draw(this.time));
  }

  destroy(): void {
    cancelAnimationFrame(this.image);
  }

  // Camera ----------------------------------------------------------------------------------------

  showAll(): void {
    this.whole = true;
    this.camera = fitAll(this.bounds, this.size);
    this.refresh();
  }

  zoom(factor: number, px = this.size.width / 2, py = this.size.height / 2): void {
    // While a car is followed, it stays in the centre.
    const [x, y] = this.view.follow ? [this.size.width / 2, this.size.height / 2] : [px, py];
    const smallest = 0.5 * fitAll(this.bounds, this.size).scale;
    this.camera = zoomAt(this.camera, this.size, x, y, factor, smallest);
    this.whole = false;
    this.refresh();
  }

  pan(dx: number, dy: number): void {
    const { x, y, scale } = this.camera;
    this.camera = { x: x - dx / scale, y: y + dy / scale, scale };
    this.whole = false;
    this.refresh();
  }

  /** Bring a car to the centre, once. */
  centre(car: number): boolean {
    const pose = this.shown.find((item) => item.car === car)?.pose ?? this.last(car);
    if (!pose) return false;
    const scale = Math.max(this.camera.scale, FOLLOW_SCALE);
    this.camera = { x: pose.x, y: pose.y, scale };
    this.whole = false;
    this.refresh();
    return true;
  }

  /** Car under the pointer: the closest one, within reach. */
  carAt(px: number, py: number): number | null {
    let best: number | null = null;
    let least = Math.max(REACH_PX, 2.5 * this.camera.scale);
    for (const { car, at } of this.shown) {
      const distance = Math.hypot(at.x - px, at.y - py);
      if (distance <= least) {
        least = distance;
        best = car;
      }
    }
    return best;
  }

  // Drawing ---------------------------------------------------------------------------------------

  draw(time: number): void {
    this.time = time;
    if (!this.size.width) return;
    const started = performance.now();
    this.place(time);
    if (this.view.follow) this.track();
    if (this.trackIsOld) this.drawTrack();
    this.trackIsOld = false;
    this.drawCars();
    this.costs.push(performance.now() - started);
    if (this.costs.length > 600) this.costs.shift();
    // Lets the tests compare the image with the exported positions.
    const { dataset } = this.carCanvas;
    dataset.camera = [this.camera.x, this.camera.y, this.camera.scale].join(' ');
    dataset.time = String(time);
    dataset.cars = String(this.shown.length);
  }

  private place(time: number): void {
    const { positions, starters, frame, manifest } = this.race;
    const slice = positions.peek(time);
    this.shown = [];
    if (!slice) return;
    for (let car = 0; car < starters.length; car++) {
      const pose = poseAt(frame, slice, car, time);
      if (pose) {
        const state = manifest.states[slice.state(pose.row)];
        this.shown.push({ car, pose, state, at: { x: 0, y: 0 } });
      }
    }
  }

  /** Last recorded pose of a car that has left the track, if its slice is in memory. */
  private last(car: number): Pose | null {
    const end = this.race.starters[car].last_s ?? 0;
    const { positions } = this.race;
    const slice = positions.peek(end);
    if (!slice) {
      positions.load(positions.indexAt(end)).then(
        () => this.refresh(),
        () => undefined, // The playback reports the failures of the slices that it needs.
      );
      return null;
    }
    const row = rowAt(slice, car, end + 1e-4);
    if (row < 0) return null;
    const heading = slice.heading(row);
    return { x: slice.x(row), y: slice.y(row), heading, row, interpolated: false };
  }

  /** Move the camera with the cars that it follows. */
  private track(): void {
    const { selected, pair } = this.view;
    const wanted: readonly number[] = pair ?? (selected === null ? [] : [selected]);
    const poses = this.shown.filter((item) => wanted.includes(item.car)).map((item) => item.pose);
    if (!poses.length) return;
    const mean = (values: number[]) => values.reduce((a, b) => a + b, 0) / values.length;
    const [x, y] = [mean(poses.map((pose) => pose.x)), mean(poses.map((pose) => pose.y))];
    let { scale } = this.camera;
    if (poses.length === 2) {
      // Both cars stay in the view, whatever the distance between them.
      const gap = Math.hypot(poses[0].x - poses[1].x, poses[0].y - poses[1].y);
      const room = 0.6 * Math.min(this.size.width, this.size.height);
      scale = Math.min(scale, room / Math.max(gap, 1));
    }
    if (x !== this.camera.x || y !== this.camera.y || scale !== this.camera.scale) {
      this.camera = { x, y, scale };
      this.trackIsOld = true;
    }
  }

  private context(canvas: HTMLCanvasElement): CanvasRenderingContext2D | null {
    const context = canvas.getContext('2d');
    context?.setTransform(1, 0, 0, 1, 0, 0);
    context?.clearRect(0, 0, canvas.width, canvas.height);
    return context;
  }

  /** Pixels as the unit, or metres of the track, Y upwards. */
  private pixels(context: CanvasRenderingContext2D): void {
    context.setTransform(this.ratio, 0, 0, this.ratio, 0, 0);
  }

  private metres(context: CanvasRenderingContext2D): void {
    const { x, y, scale } = this.camera;
    const unit = scale * this.ratio;
    context.setTransform(
      unit,
      0,
      0,
      -unit,
      (this.size.width / 2 - x * scale) * this.ratio,
      (this.size.height / 2 + y * scale) * this.ratio,
    );
  }

  private drawTrack(): void {
    const context = this.context(this.trackCanvas);
    if (!context) return;
    const { track } = this.race;
    const { layers } = this.view;
    const px = 1 / this.camera.scale;
    this.metres(context);
    context.lineJoin = 'round';
    context.fillStyle = COLOURS.asphalt;
    context.fill(this.road);
    context.strokeStyle = COLOURS.edge;
    context.lineWidth = 1.25 * px;
    context.stroke(this.edges);
    if (layers.axis) {
      context.strokeStyle = COLOURS.axis;
      context.lineWidth = px;
      context.setLineDash([6 * px, 5 * px]);
      context.stroke(this.axis);
      context.setLineDash([]);
    }
    if (layers.grid && this.camera.scale > 1.2) this.drawGrid(context, px);
    const across = (line: number[][], colour: string, width: number) => {
      context.strokeStyle = colour;
      context.lineWidth = width * px;
      context.beginPath();
      context.moveTo(line[0][0], line[0][1]);
      context.lineTo(line[1][0], line[1][1]);
      context.stroke();
    };
    if (layers.sectors) {
      for (const sector of track.sectors.slice(1)) across(sector.line, COLOURS.sector, 2);
    }
    across(track.start_line, COLOURS.selected, 4);
    this.pixels(context);
    context.font = FONT;
    context.textAlign = 'center';
    context.textBaseline = 'middle';
    this.label(context, 'Départ', track.start_line, 1, COLOURS.text);
    if (layers.sectors) {
      for (const sector of track.sectors.slice(1)) {
        this.label(context, `S${sector.number}`, sector.line, 1, COLOURS.muted);
      }
    }
    if (layers.corners) {
      for (const corner of track.corners) {
        // On the outside of the corner: the inside has less room.
        const side = corner.direction === 'left' ? 1 : 0;
        const named = this.camera.scale > 1.2 && !/^(T|Virage )?\d+$/.test(corner.name);
        const text = named ? `${corner.number} ${corner.name}` : String(corner.number);
        this.label(context, text, corner.apex, side, COLOURS.muted);
      }
    }
    this.drawScale(context);
  }

  /** Text next to the end `side` of a line across the track (0: left edge, 1: right edge). */
  private label(
    context: CanvasRenderingContext2D,
    text: string,
    line: number[][],
    side: 0 | 1,
    colour: string,
  ): void {
    const [from, to] = [line[1 - side], line[side]].map(([x, y]) =>
      toScreen(this.camera, this.size, x, y),
    );
    const length = Math.hypot(to.x - from.x, to.y - from.y) || 1;
    const [dx, dy] = [(to.x - from.x) / length, (to.y - from.y) / length];
    const away = 12 + 0.5 * context.measureText(text).width * Math.abs(dx);
    context.fillStyle = colour;
    context.fillText(text, to.x + dx * away, to.y + dy * away);
  }

  private drawGrid(context: CanvasRenderingContext2D, px: number): void {
    context.strokeStyle = COLOURS.muted;
    context.lineWidth = px;
    for (const slot of this.race.track.grid) {
      const rank = this.race.ranks.get(slot.car);
      if (rank === undefined) continue;
      const { length_m, width_m } = this.race.starters[rank].vehicle;
      context.save();
      context.translate(slot.x_m, slot.y_m);
      context.rotate(slot.heading_rad);
      const [front, side] = [0.5 * length_m + 0.3, 0.5 * width_m + 0.2];
      context.beginPath();
      context.moveTo(front - 1.2, side);
      context.lineTo(front, side);
      context.lineTo(front, -side);
      context.lineTo(front - 1.2, -side);
      context.stroke();
      context.restore();
    }
  }

  private drawScale(context: CanvasRenderingContext2D): void {
    const { scale } = this.camera;
    const steps = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000];
    const metres = steps.find((step) => step * scale >= 60) ?? 1000;
    const [x, y] = [16, this.size.height - 16];
    context.strokeStyle = COLOURS.muted;
    context.fillStyle = COLOURS.muted;
    context.lineWidth = 1.5;
    context.beginPath();
    context.moveTo(x, y - 5);
    context.lineTo(x, y);
    context.lineTo(x + metres * scale, y);
    context.lineTo(x + metres * scale, y - 5);
    context.stroke();
    context.textAlign = 'left';
    context.fillText(`${metres} m`, x + 5, y - 9);
  }

  private drawCars(): void {
    const context = this.context(this.carCanvas);
    if (!context) return;
    const { selected, compared, pair } = this.view;
    this.pixels(context);
    context.font = FONT;
    context.textAlign = 'center';
    context.textBaseline = 'middle';
    this.drawRetired(context);
    for (const item of this.shown) {
      item.at = toScreen(this.camera, this.size, item.pose.x, item.pose.y);
    }
    const slice = this.race.positions.peek(this.time);
    const rank = (item: Shown) => {
      if (item.car === selected) return -2;
      if (item.car === compared || pair?.includes(item.car)) return -1;
      return slice ? slice.position(item.pose.row) : 0;
    };
    // The first cars are drawn last, above the others, and the selected one above them all.
    for (const item of [...this.shown].sort((a, b) => rank(b) - rank(a))) {
      this.drawCar(context, item);
    }
  }

  private drawCar(context: CanvasRenderingContext2D, { car, pose, state, at }: Shown): void {
    const { number, vehicle } = this.race.starters[car];
    const { selected, compared, pair } = this.view;
    const colour = this.colours.get(vehicle.id) ?? COLOURS.muted;
    const length = vehicle.length_m * this.camera.scale;
    const width = vehicle.width_m * this.camera.scale;
    const real = length >= REAL_SIZE_PX;
    const attacks = state === 'attack' || pair?.[0] === car;
    let mark: string | null =
      car === selected ? COLOURS.selected : car === compared ? COLOURS.compared : null;
    // While an attempt is watched again, its two cars are the ones to look at.
    if (pair) mark = car === pair[0] ? COLOURS.attack : car === pair[1] ? COLOURS.selected : null;
    context.save();
    context.translate(at.x, at.y);
    // Angles go the other way on a screen, where Y goes down.
    context.rotate(-pose.heading);
    if (real) {
      const nose = 0.5 * length;
      context.beginPath();
      context.moveTo(-nose, -0.5 * width);
      context.lineTo(nose - 0.35 * width, -0.5 * width);
      context.lineTo(nose, -0.22 * width);
      context.lineTo(nose, 0.22 * width);
      context.lineTo(nose - 0.35 * width, 0.5 * width);
      context.lineTo(-nose, 0.5 * width);
      context.closePath();
      context.fillStyle = colour;
      context.fill();
      context.lineWidth = mark || attacks ? 2.5 : 1;
      context.strokeStyle = mark ?? (attacks ? COLOURS.attack : COLOURS.ink);
      context.stroke();
      context.fillStyle = COLOURS.ink;
      context.fillRect(0.12 * length, -0.36 * width, 0.14 * length, 0.72 * width);
    } else {
      context.beginPath();
      context.moveTo(MARKER_PX + 6, 0);
      context.lineTo(MARKER_PX - 1, -5);
      context.lineTo(MARKER_PX - 1, 5);
      context.closePath();
      context.fillStyle = attacks ? COLOURS.attack : (mark ?? colour);
      context.fill();
    }
    context.restore();
    const text = String(number);
    if (real) {
      const y = at.y - 0.5 * Math.max(width, length) - 14;
      const half = 0.5 * context.measureText(text).width + 6;
      context.beginPath();
      context.roundRect(at.x - half, y - 9, 2 * half, 18, 4);
      context.fillStyle = COLOURS.surface;
      context.fill();
      context.lineWidth = 1.5;
      context.strokeStyle = attacks ? COLOURS.attack : (mark ?? colour);
      context.stroke();
      context.fillStyle = COLOURS.text;
      context.fillText(text, at.x, y + 0.5);
      return;
    }
    context.beginPath();
    context.arc(at.x, at.y, MARKER_PX, 0, 2 * Math.PI);
    context.fillStyle = colour;
    context.fill();
    context.lineWidth = 2;
    context.strokeStyle = mark ?? (attacks ? COLOURS.attack : COLOURS.surface);
    context.stroke();
    context.fillStyle = COLOURS.ink;
    context.fillText(text, at.x, at.y + 0.5);
  }

  /**
   * Cross where a car retired. The engine takes it off the track at once: this is its last recorded
   * place, not a car that would still be there.
   */
  private drawRetired(context: CanvasRenderingContext2D): void {
    for (const event of this.race.events) {
      if (event.time_s > this.time) break;
      if (event.type !== 'retirement') continue;
      const car = this.race.ranks.get(event.cars[0]);
      const pose = car === undefined ? null : this.last(car);
      if (car === undefined || !pose) continue;
      const at = toScreen(this.camera, this.size, pose.x, pose.y);
      context.strokeStyle = COLOURS.gone;
      context.lineWidth = 2.5;
      context.beginPath();
      context.moveTo(at.x - 5, at.y - 5);
      context.lineTo(at.x + 5, at.y + 5);
      context.moveTo(at.x + 5, at.y - 5);
      context.lineTo(at.x - 5, at.y + 5);
      context.stroke();
      context.fillStyle = COLOURS.muted;
      context.fillText(String(this.race.starters[car].number), at.x, at.y - 14);
    }
  }
}
